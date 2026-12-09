from __future__ import annotations

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock


TESTS = Path(__file__).resolve().parent
FIXTURES = TESTS / "fixtures"
SKILL = TESTS.parent
ROOT = SKILL.parents[1]
SCRIPT = SKILL / "scripts" / "check_flow.py"

spec = importlib.util.spec_from_file_location("check_flow", SCRIPT)
assert spec and spec.loader
check_flow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_flow)


class FixtureTests(unittest.TestCase):
    def assert_rejected(self, command: str, fixture: str, *extra: Path | str) -> None:
        with self.assertRaises(check_flow.ValidationError):
            if command == "contract":
                check_flow.validate_contract(check_flow.load_json(FIXTURES / fixture))
            elif command == "review":
                check_flow.validate_review(
                    check_flow.load_json(FIXTURES / fixture),
                    FIXTURES / "contract.good.json",
                    True,
                )
            elif command == "crosscheck":
                check_flow.validate_crosscheck(check_flow.load_json(FIXTURES / fixture), True)

    def test_contract_good(self) -> None:
        check_flow.validate_contract(check_flow.load_json(FIXTURES / "contract.good.json"))

    def test_contract_bad_fixtures(self) -> None:
        for fixture in (
            "contract.bad-unknown-key.json",
            "contract.bad-max-questions.json",
            "contract.bad-uncovered-requirement.json",
            "contract.bad-paid-model-gate.json",
            "contract.bad-approval-pending.json",
            "contract.bad-prohibited-check.json",
            "contract.bad-vague-check.json",
        ):
            with self.subTest(fixture=fixture):
                self.assert_rejected("contract", fixture)

    def test_review_good_and_bad_fixtures(self) -> None:
        check_flow.validate_review(
            check_flow.load_json(FIXTURES / "review.good.json"),
            FIXTURES / "contract.good.json",
            True,
        )
        for fixture in (
            "review.bad-critical-approved.json",
            "review.bad-required-approved.json",
            "review.bad-only-nits.json",
            "review.bad-critical-no-fix.json",
            "review.bad-unknown-done.json",
        ):
            with self.subTest(fixture=fixture):
                self.assert_rejected("review", fixture)

    def test_review_bad_sha(self) -> None:
        with self.assertRaises(check_flow.ValidationError):
            check_flow.validate_review(
                check_flow.load_json(FIXTURES / "review.bad-sha.json"),
                FIXTURES / "contract.good.json",
                False,
            )

    def test_crosscheck_good_and_bad_fixtures(self) -> None:
        check_flow.validate_crosscheck(
            check_flow.load_json(FIXTURES / "crosscheck.good.json"),
            True,
        )
        for fixture in (
            "crosscheck.bad-performance.json",
            "crosscheck.bad-too-many.json",
        ):
            with self.subTest(fixture=fixture):
                self.assert_rejected("crosscheck", fixture)


class ScratchRepoTestCase(unittest.TestCase):
    scratch = TESTS / ".git-scratch"

    def setUp(self) -> None:
        shutil.rmtree(self.scratch, ignore_errors=True)
        self.scratch.mkdir()
        original_root = check_flow.ROOT
        self.addCleanup(setattr, check_flow, "ROOT", original_root)
        self.addCleanup(shutil.rmtree, self.scratch, True)
        check_flow.ROOT = self.scratch
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        (self.scratch / "src").mkdir()
        (self.scratch / "src" / "lib.rs").write_text("pub fn answer() -> i32 { 41 }\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args: str) -> str:
        completed = subprocess.run(
            ["git", *args],
            cwd=self.scratch,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
        return completed.stdout


class RiskTests(ScratchRepoTestCase):
    def apply_fixture(self, name: str) -> None:
        completed = subprocess.run(
            ["git", "apply", str(FIXTURES / name)],
            cwd=self.scratch,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if completed.returncode:
            self.fail(completed.stderr)
        self.git("add", "-A")

    def test_plain_diff_is_not_risky(self) -> None:
        self.apply_fixture("plain.diff")
        result = check_flow.risk(self.base)
        self.assertLess(result["score"], 3)
        self.assertFalse(result["risky"])

    def test_risky_diff_reaches_threshold(self) -> None:
        self.apply_fixture("risky.diff")
        result = check_flow.risk(self.base)
        self.assertGreaterEqual(result["score"], 3)
        self.assertTrue(result["risky"])


class CrosscheckHeadTests(ScratchRepoTestCase):
    def crosscheck(self, report: dict[str, object]) -> tuple[int, str]:
        path = self.scratch / "crosscheck.json"
        path.write_text(json.dumps(report), encoding="utf-8")
        stderr = io.StringIO()
        with mock.patch.object(sys, "argv", ["check_flow.py", "crosscheck", str(path)]):
            with contextlib.redirect_stderr(stderr):
                code = check_flow.main()
        return code, stderr.getvalue()

    def test_stale_head_sha_is_rejected(self) -> None:
        report = {"version": 1, "head_sha": self.base[:7], "findings": []}
        self.assertEqual(self.crosscheck(report), (0, ""))
        self.git("commit", "-q", "--allow-empty", "-m", "fix round")
        code, stderr = self.crosscheck(report)
        self.assertEqual(code, 1)
        self.assertIn(f"head_sha {self.base[:7]} does not match HEAD", stderr)


class BoundaryTests(unittest.TestCase):
    def test_frontmatter(self) -> None:
        check_flow.validate_frontmatter(
            [SKILL / "SKILL.md", ROOT / ".claude" / "agents" / "jstack-reviewer.md"]
        )

    def test_codex_command_has_safeguards(self) -> None:
        command = check_flow.validate_codex_argv()
        self.assertIn("-s read-only", command)
        self.assertIn("--ephemeral", command)
        self.assertIn("--output-schema", command)
        self.assertNotIn("bypass", command.lower())

    def test_no_unlicensed_model_call_names(self) -> None:
        paths = [
            SKILL / "SKILL.md",
            SKILL / "phase0.md",
            SKILL / "review.md",
            SKILL / "scripts" / "check_flow.py",
            ROOT / ".claude" / "agents" / "jstack-reviewer.md",
        ]
        forbidden = ("cop" + "ilot", "fu" + "sion")
        for path in paths:
            text = path.read_text(encoding="utf-8").lower()
            for word in forbidden:
                occurrences = re.finditer(word, text)
                for occurrence in occurrences:
                    line = text.count("\n", 0, occurrence.start()) + 1
                    sentence = text[max(0, text.rfind("\n", 0, occurrence.start()) + 1):text.find("\n", occurrence.start())]
                    self.assertTrue(
                        "never" in sentence or "does not" in sentence or "not call" in sentence,
                        f"{path}:{line}: forbidden reference must be a prohibition",
                    )


if __name__ == "__main__":
    unittest.main()
