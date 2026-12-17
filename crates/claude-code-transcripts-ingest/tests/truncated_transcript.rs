use std::fs;
use std::process::Command;

use duckdb::Connection;
use tempfile::TempDir;

const CUT_FILE_LINE: &str =
    r#"{"type":"last-prompt","lastPrompt":"cut session","sessionId":"cut"}"#;

#[test]
fn ingest_keeps_valid_entries_when_the_last_line_is_cut() {
    assert_valid_entries_are_kept(CUT_FILE_LINE.strip_suffix('}').unwrap().as_bytes());
}

#[test]
fn ingest_keeps_valid_entries_when_the_cut_is_inside_a_character() {
    let mut cut = br#"{"type":"last-prompt","lastPrompt":"caf"#.to_vec();
    cut.push("é".as_bytes()[0]);
    assert_valid_entries_are_kept(&cut);
}

fn assert_valid_entries_are_kept(cut: &[u8]) {
    let tmp = TempDir::new().expect("tempdir");
    let input = tmp.path().join("in");
    let db_path = tmp.path().join("out.duckdb");
    fs::create_dir(&input).unwrap();

    let clean_file = input.join("clean.jsonl");
    let cut_file = input.join("cut.jsonl");
    let clean_line = r#"{"type":"last-prompt","lastPrompt":"clean session","sessionId":"clean"}"#;
    fs::write(&clean_file, format!("{clean_line}\n")).unwrap();
    fs::write(&cut_file, [CUT_FILE_LINE.as_bytes(), b"\n", cut].concat()).unwrap();

    let output = Command::new(env!("CARGO_BIN_EXE_cct"))
        .args(["ingest", "--no-progress", "--jobs", "1", "--input-dir"])
        .arg(&input)
        .arg("--output")
        .arg(&db_path)
        .env("CCT_NO_UPDATE_CHECK", "1")
        .output()
        .expect("run cct ingest");
    let stderr = String::from_utf8(output.stderr).unwrap();

    assert!(output.status.success(), "{}\n{stderr}", output.status);
    let skips: Vec<_> = stderr
        .lines()
        .filter(|line| line.contains(" skipped: not json: "))
        .collect();
    assert_eq!(skips.len(), 1, "{stderr}");
    assert!(skips[0].starts_with(&format!("  {}:2 skipped: not json: ", cut_file.display())));
    assert!(stderr
        .lines()
        .any(|line| line == "Skipped:      1 line that is not JSON"));

    let conn = Connection::open(&db_path).expect("open db");
    let rows: Vec<(String, String)> = conn
        .prepare(
            "SELECT file_path, last_prompt FROM entries JOIN last_prompt_entries USING (entry_id) \
             ORDER BY file_path",
        )
        .unwrap()
        .query_map([], |row| Ok((row.get(0)?, row.get(1)?)))
        .unwrap()
        .map(|row| row.unwrap())
        .collect();
    assert_eq!(
        rows,
        [
            (
                clean_file.to_string_lossy().into_owned(),
                "clean session".into()
            ),
            (
                cut_file.to_string_lossy().into_owned(),
                "cut session".into()
            ),
        ]
    );
}
