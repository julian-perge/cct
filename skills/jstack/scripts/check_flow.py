#!/usr/bin/env python3
"""Model-free validation for the /jstack planning and review flow."""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
SCHEMAS = ROOT / "skills" / "jstack" / "schemas"
RISK_SIGNALS = (
    ("changed_lines", 1, 300, "more than 300 changed lines"),
    ("changed_files", 1, 8, "more than 8 files changed"),
    (
        "path",
        2,
        ("**/migrations/**", "*.sql", "**/schema.rs", ".github/workflows/**", "Cargo.toml", "Cargo.lock", "build.rs"),
        "sensitive paths",
    ),
    (
        "path",
        2,
        ("**/auth*", "**/*secret*", "**/*token*", "**/*credential*", "**/pricing.rs"),
        "authentication or commercial-secret paths",
    ),
    (
        "addition",
        2,
        ("unsafe", "Command::new", "std::process", "eval(", "shell=True", "curl | sh"),
        "sensitive added code",
    ),
    ("deleted_or_renamed", 1, None, "deleted or renamed files"),
    ("path", 2, ("parse.rs", "schema.rs"), "parser/schema paths"),
)
FORBIDDEN_CHECK_WORDS = ("cop" + "ilot", "fu" + "sion", "model router")
VAGUE_CHECK_WORDS = re.compile(r"\b(?:better|clean|polished|nice)\b", re.IGNORECASE)


class ValidationError(Exception):
    pass


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValidationError(f"{path}: {exc}") from exc


def validate_schema(value: Any, schema: dict[str, Any], where: str = "$") -> list[str]:
    errors: list[str] = []
    expected = schema.get("type")
    type_ok = {
        "object": lambda item: isinstance(item, dict),
        "array": lambda item: isinstance(item, list),
        "string": lambda item: isinstance(item, str),
        "integer": lambda item: isinstance(item, int) and not isinstance(item, bool),
        "boolean": lambda item: isinstance(item, bool),
    }
    if expected and (expected not in type_ok or not type_ok[expected](value)):
        return [f"{where}: expected {expected}"]

    if "const" in schema and value != schema["const"]:
        errors.append(f"{where}: expected constant {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{where}: {value!r} is not one of {schema['enum']!r}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{where}: string is shorter than minLength")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{where}: string is longer than maxLength")
        if "pattern" in schema and re.fullmatch(schema["pattern"], value) is None:
            errors.append(f"{where}: does not match {schema['pattern']!r}")
        if schema.get("format") == "date-time":
            try:
                parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    raise ValueError("timezone missing")
            except ValueError:
                errors.append(f"{where}: invalid date-time")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{where}: array has fewer than minItems")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{where}: array has more than maxItems")
        if "items" in schema:
            for index, item in enumerate(value):
                errors.extend(validate_schema(item, schema["items"], f"{where}[{index}]"))
    if isinstance(value, int) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{where}: integer is below minimum")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{where}: integer is above maximum")
    if isinstance(value, dict):
        required = schema.get("required", [])
        errors.extend(f"{where}: missing required property {name!r}" for name in required if name not in value)
        properties = schema.get("properties", {})
        for name, item in value.items():
            if name in properties:
                errors.extend(validate_schema(item, properties[name], f"{where}.{name}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{where}: unexpected property {name!r}")
    return errors


def require_valid(document: Any, schema_name: str) -> None:
    errors = validate_schema(document, load_json(SCHEMAS / schema_name))
    if errors:
        raise ValidationError("\n".join(errors))


def require_current_head(document: Any) -> None:
    head = git_output(["rev-parse", "HEAD"]).strip()
    if document["head_sha"] != head and not head.startswith(document["head_sha"]):
        raise ValidationError(f"head_sha {document['head_sha']} does not match HEAD {head}")


def validate_contract(document: Any) -> None:
    require_valid(document, "contract.schema.json")
    requirements = {item["id"]: item for item in document["requirements"]}
    covered = {
        requirement_id
        for item in document["done_means"]
        for requirement_id in item.get("covers", [])
    }
    missing = sorted(set(requirements) - covered)
    if missing:
        raise ValidationError(f"requirements not covered by done_means: {', '.join(missing)}")

    gates = document["gates"]
    if not any(gate["kind"] == "approval_contract" and gate["id"] == "G0" for gate in gates):
        raise ValidationError("gates must contain approval_contract gate G0")
    gated_requirements = {
        requirement["class"]
        for requirement in requirements.values()
        if requirement["class"] not in {"code", "docs"}
    }
    gate_kinds = {gate["kind"] for gate in gates}
    missing_gates = sorted(gated_requirements - gate_kinds)
    if missing_gates:
        raise ValidationError(f"requirements missing matching gates: {', '.join(missing_gates)}")
    g0 = next(gate for gate in gates if gate["kind"] == "approval_contract" and gate["id"] == "G0")
    approved = document["approval"]["state"] == "approved"
    if approved and g0["state"] != "approved":
        raise ValidationError("approved approval state requires G0 state approved")
    if not approved and g0["state"] == "approved":
        raise ValidationError("G0 cannot be approved while approval.state is pending")
    for done in document["done_means"]:
        check = done["check"]
        lowered = check.lower()
        if any(word in lowered for word in FORBIDDEN_CHECK_WORDS):
            raise ValidationError(f"{done['id']}.check contains a prohibited model name or router")
        if done["kind"] == "command" and VAGUE_CHECK_WORDS.search(check):
            raise ValidationError(f"{done['id']}.check contains vague wording")


def validate_review(document: Any, contract_path: Path | None, no_git: bool) -> None:
    require_valid(document, "review-report.schema.json")
    severe = [finding for finding in document["findings"] if finding["severity"] in {"critical", "required"}]
    for finding in severe:
        if not finding.get("fix", "").strip():
            raise ValidationError(f"{finding['id']}: critical and required findings need a fix")
    if document["verdict"] == "approve" and severe:
        raise ValidationError("approve verdict is invalid with a critical or required finding")
    if document["verdict"] == "request_changes" and not severe:
        raise ValidationError("request_changes verdict requires a critical or required finding")
    if contract_path is not None:
        contract = load_json(contract_path)
        done_ids = {item["id"] for item in contract["done_means"]}
        unknown = sorted(
            item["done_id"] for item in document["contract_coverage"] if item["done_id"] not in done_ids
        )
        if unknown:
            raise ValidationError(f"contract coverage has unknown done_id: {', '.join(unknown)}")
    if not no_git:
        require_current_head(document)


def validate_crosscheck(document: Any, no_git: bool) -> None:
    require_valid(document, "crosscheck-report.schema.json")
    if not no_git:
        require_current_head(document)


def git_output(arguments: list[str]) -> str:
    try:
        completed = subprocess.run(
            ["git", *arguments],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = exc.stderr.strip() if isinstance(exc, subprocess.CalledProcessError) else str(exc)
        raise ValidationError(f"git {' '.join(arguments)} failed: {detail}") from exc
    return completed.stdout


def path_matches(path: str, patterns: tuple[str, ...]) -> bool:
    name = Path(path).name
    return any(fnmatch.fnmatchcase(path, pattern) or fnmatch.fnmatchcase(name, pattern) for pattern in patterns)


def risk(range_spec: str) -> dict[str, Any]:
    numstat = git_output(["diff", "--numstat", range_spec])
    changed_lines = 0
    paths: list[str] = []
    for line in numstat.splitlines():
        fields = line.split("\t", 2)
        if len(fields) != 3:
            continue
        added, deleted, path = fields
        changed_lines += (0 if added == "-" else int(added)) + (0 if deleted == "-" else int(deleted))
        paths.append(path.split(" => ")[-1].rstrip("}"))

    name_status = git_output(["diff", "--name-status", "-M", range_spec])
    deleted_or_renamed = any(
        line and line[0] in {"D", "R"} for line in name_status.splitlines()
    )
    diff_text = git_output(["diff", "--unified=0", range_spec])
    additions = "\n".join(
        line for line in diff_text.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    )

    score = 0
    reasons: list[str] = []
    for kind, points, signal, reason in RISK_SIGNALS:
        triggered = (
            (kind == "changed_lines" and changed_lines > signal)
            or (kind == "changed_files" and len(paths) > signal)
            or (kind == "path" and any(path_matches(path, signal) for path in paths))
            or (kind == "addition" and any(token in additions for token in signal))
            or (kind == "deleted_or_renamed" and deleted_or_renamed)
        )
        if triggered:
            score += points
            reasons.append(reason)
    return {"score": score, "risky": score >= 3, "reasons": reasons}


def read_frontmatter(path: Path) -> dict[str, str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if len(lines) < 3 or lines[0] != "---":
        raise ValidationError(f"{path}: missing YAML frontmatter")
    try:
        end = lines.index("---", 1)
    except ValueError as exc:
        raise ValidationError(f"{path}: unterminated YAML frontmatter") from exc
    result: dict[str, str] = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            raise ValidationError(f"{path}: invalid frontmatter line {line!r}")
        key, value = line.split(":", 1)
        result[key.strip()] = value.strip()
    return result


def validate_frontmatter(paths: list[Path]) -> None:
    for path in paths:
        try:
            matter = read_frontmatter(path)
        except OSError as exc:
            raise ValidationError(f"{path}: {exc}") from exc
        if path.name == "SKILL.md":
            if matter.get("disable-model-invocation") != "true":
                raise ValidationError(f"{path}: disable-model-invocation must be true")
            for key in ("name", "description"):
                if not matter.get(key):
                    raise ValidationError(f"{path}: missing {key}")
        else:
            for key in ("name", "description", "model", "tools"):
                if not matter.get(key):
                    raise ValidationError(f"{path}: missing {key}")
            tools = re.split(r"[\s,]+", matter["tools"])
            if any(tool.lower() in {"task", "agent"} for tool in tools):
                raise ValidationError(f"{path}: reviewer cannot have Task or Agent tools")


CODEX_ARGV = [
    "timeout",
    "600",
    "codex",
    "exec",
    "--ephemeral",
    "-s",
    "read-only",
    "--output-schema",
    "skills/jstack/schemas/crosscheck-report.schema.json",
    "-o",
    "$RUN/crosscheck.json",
    "Review the diff $BASE..$HEAD in this repo for correctness and security bugs only. Read-only. Report only findings you can point to by file and line. Output JSON matching the schema.",
]


def validate_codex_argv() -> str:
    argv = CODEX_ARGV
    if "read-only" not in argv or "--ephemeral" not in argv or "--output-schema" not in argv:
        raise ValidationError("codex argv lost a required read-only safeguard")
    if any("bypass" in item.lower() for item in argv):
        raise ValidationError("codex argv may not bypass approvals or the sandbox")
    return shlex.join(argv)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    contract = sub.add_parser("contract")
    contract.add_argument("file", type=Path)
    review = sub.add_parser("review")
    review.add_argument("file", type=Path)
    review.add_argument("--contract", type=Path)
    review.add_argument("--no-git", action="store_true")
    crosscheck = sub.add_parser("crosscheck")
    crosscheck.add_argument("file", type=Path)
    crosscheck.add_argument("--no-git", action="store_true")
    risk_parser = sub.add_parser("risk")
    risk_parser.add_argument("range")
    frontmatter = sub.add_parser("frontmatter")
    frontmatter.add_argument("paths", nargs="+", type=Path)
    sub.add_parser("codex-argv")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        if args.command == "contract":
            validate_contract(load_json(args.file))
        elif args.command == "review":
            validate_review(load_json(args.file), args.contract, args.no_git)
        elif args.command == "crosscheck":
            validate_crosscheck(load_json(args.file), args.no_git)
        elif args.command == "risk":
            print(json.dumps(risk(args.range), sort_keys=True))
        elif args.command == "frontmatter":
            validate_frontmatter(args.paths)
        elif args.command == "codex-argv":
            print(validate_codex_argv())
    except ValidationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
