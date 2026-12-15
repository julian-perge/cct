use std::fs;
use std::path::PathBuf;

use claude_code_transcripts_ingest::cli::IngestArgs;
use claude_code_transcripts_ingest::run::run_ingest;
use duckdb::Connection;
use tempfile::TempDir;

fn fixture_path() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/last_prompt_formats.jsonl")
}

#[test]
fn cut_last_line_is_skipped_and_counted() {
    let tmp = TempDir::new().expect("tempdir");
    let in_dir = tmp.path().join("in");
    let db_path = tmp.path().join("out.duckdb");
    fs::create_dir(&in_dir).unwrap();
    let mut content = fs::read_to_string(fixture_path()).unwrap();
    let last = content.trim_end().lines().last().unwrap().to_string();
    content.push_str(&last[..last.len() / 2]);
    fs::write(in_dir.join("session.jsonl"), content).unwrap();

    let summary = run_ingest(IngestArgs {
        input_dir: in_dir,
        jobs: 1,
        output: db_path.clone(),
        pricing: None,
        no_progress: true,
    })
    .expect("ingest succeeds");

    assert_eq!(summary.skipped_lines, 1);
    let conn = Connection::open(&db_path).expect("open db");
    let count: i64 = conn
        .query_row("SELECT COUNT(*) FROM last_prompt_entries", [], |r| r.get(0))
        .unwrap();
    assert_eq!(count, 4);
}
