use flate2::{Compression, write::GzEncoder};
use serde_json::{Value, json};
use std::{fs, path::Path, process::Command};

fn report(sql: &str) -> Value {
    run_archive(sql, true)
}

fn run_archive(sql: &str, has_cellular: bool) -> Value {
    let target = Path::new(env!("CARGO_MANIFEST_DIR")).join("target");
    fs::create_dir_all(&target).unwrap();
    let root = tempfile::tempdir_in(target).unwrap();
    let db = root.path().join("source.db");
    let connection = rusqlite::Connection::open(&db).unwrap();
    // Keep a known source populated so a missing screen table still produces a report.
    connection
        .execute_batch(
            "CREATE TABLE BasebandMetrics_QuickSwitch_1_2(timestamp,state);
             INSERT INTO BasebandMetrics_QuickSwitch_1_2 VALUES(20,1);",
        )
        .unwrap();
    connection.execute_batch(sql).unwrap();
    drop(connection);

    let input = root.path().join("synthetic.tar.gz");
    let output = root.path().join("result.html");
    let mut tar = tar::Builder::new(GzEncoder::new(
        fs::File::create(&input).unwrap(),
        Compression::fast(),
    ));
    let contents = fs::read(&db).unwrap();
    let mut header = tar::Header::new_gnu();
    header.set_mode(0o600);
    header.set_size(contents.len() as u64);
    tar.append_data(
        &mut header,
        "diagnostic/logs/powerlogs/powerlog_synthetic.PLSQL",
        contents.as_slice(),
    )
    .unwrap();
    tar.into_inner().unwrap().finish().unwrap();

    let process = Command::new(env!("CARGO_BIN_EXE_iphone-cellular-analyzer"))
        .args([&input, &output])
        .output()
        .unwrap();
    if !has_cellular {
        assert!(!process.status.success());
        assert!(!output.exists());
        return Value::Null;
    }
    assert!(process.status.success(), "synthetic report failed");
    let html = fs::read_to_string(output).unwrap();
    assert!(!html.contains("synthetic_private_value"));
    let (_, body) = html.split_once("id=\"report\">").unwrap();
    serde_json::from_str(body.split_once("</script>").unwrap().0).unwrap()
}

fn source<'a>(raw: &'a Value, id: &str) -> &'a Value {
    let mut matching = raw["quality"]["sources"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|row| row["id"] == id);
    let first = matching.next().unwrap();
    assert!(matching.next().is_none());
    first
}

fn counts(row: &Value) -> Value {
    json!([
        row["seen"],
        row["accepted"],
        row["rejected"],
        row["skipped"]
    ])
}

#[test]
fn screen_activity_reuses_piecewise_powerlog_clock_and_strict_boolean_state() {
    let raw = report(
        "CREATE TABLE PLStorageOperator_EventForward_TimeOffset(timestamp,system);
         INSERT INTO PLStorageOperator_EventForward_TimeOffset VALUES(10,1.25),(20,2.5);
         CREATE TABLE PLDisplayAgent_EventPoint_Display(timestamp,Active);
         INSERT INTO PLDisplayAgent_EventPoint_Display VALUES
             (9.5,0),(10,1),(11,1),(20,0),(21,2),(22,NULL),
             (23,'synthetic_private_value'),('synthetic_private_value',0);",
    );
    assert_eq!(
        raw["screen"],
        json!([
            [9500, false, "近似"],
            [11250, true, "已校时"],
            [12250, true, "已校时"],
            [22500, false, "已校时"]
        ])
    );
    let screen = source(&raw, "powerlog_screen");
    assert_eq!(screen["status"], "partial");
    assert_eq!(counts(screen), json!([8, 4, 4, 0]));
    for (field, id) in [
        ("reporting", "unified_reporting"),
        ("extraSignal", "unified_extra_signal"),
        ("failures", "unified_failures"),
        ("signal", "unified_qmi"),
    ] {
        assert_eq!(raw[field], json!([]));
        let row = source(&raw, id);
        assert_eq!(row["status"], "missing");
        assert_eq!(counts(row), json!([null, null, null, null]));
    }
}

#[test]
fn screen_alone_does_not_produce_a_cellular_report() {
    run_archive(
        "DROP TABLE BasebandMetrics_QuickSwitch_1_2;
         CREATE TABLE PLDisplayAgent_EventPoint_Display(timestamp,Active);
         INSERT INTO PLDisplayAgent_EventPoint_Display VALUES(21,1);",
        false,
    );
}

#[test]
fn screen_activity_distinguishes_missing_empty_and_unsupported_schema() {
    for (sql, status, expected) in [
        (
            "CREATE TABLE other(timestamp);",
            "missing",
            json!([null, null, null, null]),
        ),
        (
            "CREATE TABLE PLDisplayAgent_EventPoint_Display(timestamp);",
            "unsupported",
            json!([null, null, null, null]),
        ),
        (
            "CREATE TABLE PLDisplayAgent_EventPoint_Display(timestamp,Active);",
            "empty",
            json!([0, 0, 0, 0]),
        ),
    ] {
        let raw = report(sql);
        assert_eq!(raw["screen"], json!([]));
        let row = source(&raw, "powerlog_screen");
        assert_eq!(row["status"], status);
        assert_eq!(counts(row), expected);
    }
}
