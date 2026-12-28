use flate2::{Compression, write::GzEncoder};
use serde_json::{Value, json};
use std::{fs, path::Path, process::Command};

const FIRST: &str = "logs/powerlogs/powerlog_fixture_first.PLSQL";
const SECOND: &str = "logs/powerlogs/powerlog_fixture_second.PLSQL";
const THIRD: &str = "logs/powerlogs/powerlog_fixture_third.PLSQL";
const FOURTH: &str = "logs/powerlogs/powerlog_fixture_fourth.PLSQL";
const QUICK: &str = "CREATE TABLE BasebandMetrics_QuickSwitch_1_2(timestamp,state);";
const CLOCK: &str = "CREATE TABLE PLStorageOperator_EventForward_TimeOffset(timestamp,system);";

struct Fixture(tempfile::TempDir);

impl Fixture {
    fn new() -> Self {
        let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("target");
        Self(
            tempfile::Builder::new()
                .prefix("power_multi_")
                .tempdir_in(dir)
                .unwrap(),
        )
    }

    fn database(&self, name: &str, sql: &str) -> Vec<u8> {
        let path = self.0.path().join(name);
        let db = rusqlite::Connection::open(&path).unwrap();
        db.execute_batch(sql).unwrap();
        drop(db);
        fs::read(path).unwrap()
    }

    fn run(&self, entries: &[(&str, &[u8])]) -> (std::process::Output, std::path::PathBuf) {
        let input = self.0.path().join("fixture.tar.gz");
        let output = self.0.path().join("report.html");
        let mut archive = tar::Builder::new(GzEncoder::new(
            fs::File::create(&input).unwrap(),
            Compression::fast(),
        ));
        for (name, contents) in entries {
            let mut head = tar::Header::new_gnu();
            head.set_size(contents.len() as u64);
            head.set_mode(0o600);
            archive
                .append_data(&mut head, format!("diagnostic/{name}"), *contents)
                .unwrap();
        }
        archive.into_inner().unwrap().finish().unwrap();
        let process = Command::new(env!("CARGO_BIN_EXE_iphone-cellular-analyzer"))
            .args([&input, &output])
            .env("TMP", self.0.path())
            .env("TEMP", self.0.path())
            .env("TMPDIR", self.0.path())
            .output()
            .unwrap();
        (process, output)
    }

    fn report(&self, entries: &[(&str, &[u8])]) -> Value {
        let (result, output) = self.run(entries);
        assert!(
            result.status.success(),
            "{}",
            String::from_utf8_lossy(&result.stderr)
        );
        let html = fs::read_to_string(output).unwrap();
        for private in [
            "powerlog_fixture_",
            "fixture.tar.gz",
            "private_proc",
            "private_bundle",
        ] {
            assert!(!html.contains(private), "报告包含 {private}");
        }
        // The report's extraction directory should already have been removed.
        assert!(
            fs::read_dir(self.0.path())
                .unwrap()
                .all(|entry| !entry.unwrap().path().is_dir())
        );
        serde_json::from_str(
            html.split_once("id=\"report\">")
                .unwrap()
                .1
                .split_once("</script>")
                .unwrap()
                .0,
        )
        .unwrap()
    }
}

fn source<'a>(raw: &'a Value, id: &str) -> &'a Value {
    raw["quality"]["sources"]
        .as_array()
        .unwrap()
        .iter()
        .find(|row| row["id"] == id)
        .unwrap()
}

fn counts(row: &Value, expected: Value) {
    assert_eq!(
        json!([
            row["seen"],
            row["accepted"],
            row["rejected"],
            row["skipped"]
        ]),
        expected,
        "{row}"
    );
}

#[test]
fn byte_copies_and_partial_overlaps_keep_maximum_with_independent_clocks() {
    let root = Fixture::new();
    let first = root.database(
        "a.db",
        &format!(
            "{QUICK}{CLOCK}
        INSERT INTO PLStorageOperator_EventForward_TimeOffset VALUES(0,2),(20,4);
        INSERT INTO BasebandMetrics_QuickSwitch_1_2 VALUES(10,1),(10,1),(11.0001,1),(22,1);
        CREATE TABLE PLDisplayAgent_EventPoint_Display(timestamp,Active);
        INSERT INTO PLDisplayAgent_EventPoint_Display VALUES(22,1);
        CREATE TABLE PLConfigAgent_EventNone_Config(timestamp,Baseband,BasebandFirmware);
        INSERT INTO PLConfigAgent_EventNone_Config VALUES(22,20,'fixture-new');"
        ),
    );
    let second = root.database(
        "b.db",
        &format!(
            "{QUICK}{CLOCK}
        INSERT INTO PLStorageOperator_EventForward_TimeOffset VALUES(0,1);
        INSERT INTO BasebandMetrics_QuickSwitch_1_2 VALUES(11,1),(11,1),(11,1),(12.0002,1),(24,0);
        CREATE TABLE PLDisplayAgent_EventPoint_Display(timestamp,Active);
        INSERT INTO PLDisplayAgent_EventPoint_Display VALUES(25,1),(27,0);
        CREATE TABLE PLConfigAgent_EventNone_Config(timestamp,Baseband,BasebandFirmware);
        INSERT INTO PLConfigAgent_EventNone_Config VALUES(24,10,'fixture-old');"
        ),
    );
    let unknown = root.database(
        "c.db",
        &format!(
            "{QUICK}
        INSERT INTO BasebandMetrics_QuickSwitch_1_2 VALUES(12,1),(50,0);"
        ),
    );
    let raw = root.report(&[
        (FIRST, &first),
        (FIRST, &second),
        (THIRD, &first),
        (FOURTH, &unknown),
    ]);
    counts(source(&raw, "powerlog"), json!([4, 3, 0, 1]));
    assert!(
        source(&raw, "powerlog_file_3")["note"]
            .as_str()
            .unwrap()
            .contains("数据库 1")
    );
    counts(source(&raw, "powerlog_quick_switch"), json!([11, 9, 0, 2]));
    counts(source(&raw, "powerlog_time_offset"), json!([3, 3, 0, 0]));
    assert_eq!(source(&raw, "powerlog_time_offset")["status"], "partial");
    assert_eq!(
        raw["quick"],
        json!([
            [12000, 1, "已校时"],
            [12000, 1, "已校时"],
            [12000, 1, "已校时"],
            [12000, 1, "近似"],
            [13000, 1, "已校时"],
            [13000, 1, "已校时"],
            [25000, 0, "已校时"],
            [26000, 1, "已校时"],
            [50000, 0, "近似"]
        ])
    );
    assert_eq!(
        raw["screen"],
        json!([[26000, true, "已校时"], [28000, false, "已校时"]])
    );
    assert_eq!(raw["info"]["基带代码"], 20);
    assert_eq!(raw["info"]["基带固件"], "fixture-new");
}

#[test]
fn failed_and_empty_early_files_do_not_hide_later_rows_or_query_failures() {
    let root = Fixture::new();
    let no_tables = root.database("none.db", "PRAGMA user_version=7;");
    let bad_view = root.database(
        "view.db",
        "CREATE VIEW BasebandMetrics_QuickSwitch_1_2 AS
        SELECT 15 timestamp, 0 state UNION ALL SELECT abs(-9223372036854775808),0;",
    );
    let good = root.database(
        "good.db",
        &format!(
            "{QUICK}
        INSERT INTO BasebandMetrics_QuickSwitch_1_2 VALUES(20,1);"
        ),
    );
    let raw = root.report(&[
        (FIRST, b"corrupt SQLite"),
        (SECOND, b""),
        (THIRD, &no_tables),
        (FOURTH, &bad_view),
        ("logs/powerlogs/powerlog_fixture_later.PLSQL", &good),
    ]);
    counts(source(&raw, "powerlog"), json!([5, 2, 1, 2]));
    counts(source(&raw, "powerlog_file_1"), json!([1, 0, 1, 0]));
    counts(source(&raw, "powerlog_file_2"), json!([1, 0, 0, 1]));
    counts(source(&raw, "powerlog_file_3"), json!([1, 0, 0, 1]));
    let quick = source(&raw, "powerlog_quick_switch");
    assert_eq!(quick["status"], "partial");
    assert!(quick["note"].as_str().unwrap().contains("查询中断"));
    counts(quick, json!([2, 2, 0, 0]));
    assert_eq!(
        raw["quick"],
        json!([[15000, 0, "近似"], [20000, 1, "近似"]])
    );
}

#[test]
fn known_apps_and_processes_keep_package_labels_without_merging_different_bundles() {
    let root = Fixture::new();
    let table = "CREATE TABLE PLProcessNetworkAgent_EventInterval_UsageDiff(timestamp,timestampEnd,ProcessName,BundleName,CellIn,CellOut);";
    let a = root.database("a.db", &format!("{table}
        INSERT INTO PLProcessNetworkAgent_EventInterval_UsageDiff VALUES
        (10,11,'private_proc_a','private_bundle_a',7,8),(10,11,NULL,NULL,7,8),(11,12,'private_proc_a','private_bundle_a',0,0);"));
    let b = root.database("b.db", &format!("{table}
        INSERT INTO PLProcessNetworkAgent_EventInterval_UsageDiff VALUES
        (10,11,'private_proc_b','private_bundle_b',7,8),(10,11,'private_proc_a','private_bundle_a',7,8),
        (10,11,NULL,NULL,7,8),(12,13,'private_proc_a','private_bundle_a',4,5),
        (13,14,'private_proc_a','private_bundle_b',4,5);"));
    let raw = root.report(&[(FIRST, &a), (SECOND, &b)]);
    let process = source(&raw, "powerlog_process_usage");
    counts(process, json!([8, 6, 0, 2]));
    assert_eq!(process["duplicates"], 1);
    assert_eq!(
        raw["process"],
        json!([
            [10000, 11000, "P001", "A001", 7, 8, "近似"],
            [10000, 11000, null, null, 7, 8, "近似"],
            [10000, 11000, "P002", "A002", 7, 8, "近似"],
            [10000, 11000, null, null, 7, 8, "近似"],
            [12000, 13000, "P001", "A001", 4, 5, "近似"],
            [13000, 14000, "P003", "A002", 4, 5, "近似"]
        ])
    );
}

#[test]
fn unknown_bundle_processes_stay_local_and_single_database_keeps_legacy_labels() {
    let root = Fixture::new();
    let table = "CREATE TABLE PLProcessNetworkAgent_EventInterval_UsageDiff(timestamp,timestampEnd,ProcessName,BundleName,CellIn,CellOut);";
    let a = root.database("a.db", &format!("{table}
        INSERT INTO PLProcessNetworkAgent_EventInterval_UsageDiff VALUES
        (10,11,'private_proc_a',NULL,7,8),(11,12,'private_proc_a','',7,8),
        (12,13,'private_proc_a','private_bundle_a',7,8),(13,14,'private_proc_a','private_bundle_b',7,8);"));
    let b = root.database(
        "b.db",
        &format!(
            "{table}
        INSERT INTO PLProcessNetworkAgent_EventInterval_UsageDiff VALUES
        (10,11,'private_proc_a',NULL,7,8),(14,15,'private_proc_a',' ',7,8),
        (15,16,NULL,'private_bundle_a',7,8);"
        ),
    );
    let raw = root.report(&[(FIRST, &a), (SECOND, &b)]);
    counts(source(&raw, "powerlog_process_usage"), json!([7, 7, 0, 0]));
    assert_eq!(
        raw["process"],
        json!([
            [10000, 11000, "P001", null, 7, 8, "近似"],
            [10000, 11000, "P004", null, 7, 8, "近似"],
            [11000, 12000, "P001", null, 7, 8, "近似"],
            [12000, 13000, "P002", "A001", 7, 8, "近似"],
            [13000, 14000, "P003", "A002", 7, 8, "近似"],
            [14000, 15000, "P004", null, 7, 8, "近似"],
            [15000, 16000, null, "A001", 7, 8, "近似"]
        ])
    );

    let single = Fixture::new().report(&[(FIRST, &a)]);
    assert_eq!(
        single["process"],
        json!([
            [10000, 11000, "P001", null, 7, 8, "近似"],
            [11000, 12000, "P001", null, 7, 8, "近似"],
            [12000, 13000, "P001", "A001", 7, 8, "近似"],
            [13000, 14000, "P001", "A002", 7, 8, "近似"]
        ])
    );
}

#[test]
fn aggregate_quality_uses_one_scope_and_summarizes_file_issues() {
    let root = Fixture::new();
    let empty = root.database("empty.db", QUICK);
    let unsupported = root.database(
        "unsupported.db",
        "CREATE TABLE BasebandMetrics_QuickSwitch_1_2(timestamp);",
    );
    let invalid = root.database(
        "invalid.db",
        &format!(
            "{QUICK}
        INSERT INTO BasebandMetrics_QuickSwitch_1_2 VALUES('invalid',0);"
        ),
    );
    let good = root.database(
        "good.db",
        &format!(
            "{QUICK}
        INSERT INTO BasebandMetrics_QuickSwitch_1_2 VALUES(10,1);"
        ),
    );
    let raw = root.report(&[
        (FIRST, &empty),
        (SECOND, &unsupported),
        (THIRD, &invalid),
        (FOURTH, &good),
    ]);
    let quick = source(&raw, "powerlog_quick_switch");
    assert_eq!(quick["status"], "partial");
    counts(quick, json!([2, 1, 1, 0]));
    let note = quick["note"].as_str().unwrap();
    assert_eq!(note.matches("统计表的输入行").count(), 1);
    assert!(!note.contains("底表无记录"));
    assert!(note.contains("1 库数据表结构不受支持"));
    assert!(note.contains("1 库解析失败或覆盖不完整"));
    let empty = source(&raw, "powerlog_file_1")["sources"]
        .as_array()
        .unwrap();
    let quick = empty
        .iter()
        .find(|row| row["id"] == "powerlog_quick_switch")
        .unwrap();
    assert!(quick["note"].as_str().unwrap().contains("底表无记录"));
}

#[test]
fn grouped_and_cumulative_conflicts_are_never_added_or_combined() {
    let root = Fixture::new();
    let schema = "CREATE TABLE PLAppTimeService_Aggregate_CellularCondition(timestamp,signalbars,CellUsageTime);
        CREATE TABLE PLAccountingOperator_EventNone_Nodes(ID,Name);
        CREATE TABLE PLAccountingOperator_Aggregate_RootNodeEnergy(timestamp,timeInterval,RootNodeID,NodeID,Energy);
        CREATE TABLE PLNetworkAgent_EventBackward_CumulativeNetworkUsage(timestamp,interface,DownBytes,UpBytes);";
    let a = root.database("a.db", &format!("{schema}
        INSERT INTO PLAppTimeService_Aggregate_CellularCondition VALUES(10,2,5),(10,2,6),(20,2,8);
        INSERT INTO PLAccountingOperator_EventNone_Nodes VALUES(1,'BB');
        INSERT INTO PLAccountingOperator_Aggregate_RootNodeEnergy VALUES(10,3600,1,1,4),(10,3600,1,1,5);
        INSERT INTO PLNetworkAgent_EventBackward_CumulativeNetworkUsage VALUES(10,'pdp_ip0',20,10),(10,'pdp_ip0',20,10);"));
    let b = root.database("b.db", &format!("{schema}
        INSERT INTO PLAppTimeService_Aggregate_CellularCondition VALUES(10,2,11),(10,2,0),(20,2,10),(20,3,9);
        INSERT INTO PLAccountingOperator_EventNone_Nodes VALUES(2,'BB');
        INSERT INTO PLAccountingOperator_Aggregate_RootNodeEnergy VALUES(10,3600,2,5,9),(10,3600,2,5,10),(10,86400,2,2,9);
        INSERT INTO PLNetworkAgent_EventBackward_CumulativeNetworkUsage VALUES(10,'pdp_ip0',20,10),(10,'pdp_ip0',30,11),
          (20,'pdp_ip0',4,3),(30,'pdp_ip0',15,12),(10,'pdp_ip1',25,70);"));
    let raw = root.report(&[(FIRST, &a), (SECOND, &b)]);
    assert_eq!(
        raw["cond"],
        json!([
            [10000, 2, 2, 11, "近似"],
            [20000, 2, 1, 8, "近似"],
            [20000, 3, 1, 9, "近似"]
        ])
    );
    assert_eq!(
        raw["energy"],
        json!([
            [10000, 3600, "BB", 2, 1, 9, 0.009, "近似"],
            [10000, 86400, "BB", 1, 1, 9, 0.009, "近似"]
        ])
    );
    assert_eq!(
        raw["usage"],
        json!([
            [10000, "pdp_ip0", 20, 10, "近似", 1],
            [10000, "pdp_ip0", 20, 10, "近似", 1],
            [10000, "pdp_ip1", 25, 70, "近似", 2],
            [20000, "pdp_ip0", 4, 3, "近似", 2],
            [30000, "pdp_ip0", 15, 12, "近似", 2]
        ])
    );
    let cond = source(&raw, "powerlog_cellular_condition");
    counts(cond, json!([5, 3, 0, 2]));
    assert_eq!(cond["duplicates"], 1);
    assert_eq!(cond["conflicts"], 1);
    let usage = source(&raw, "powerlog_usage");
    counts(usage, json!([7, 5, 0, 2]));
    assert_eq!(usage["duplicates"], 1);
    assert_eq!(usage["conflicts"], 1);
}

fn event_hex(mut value: u64) -> String {
    let mut hex = String::new();
    while value >= 128 {
        hex.push_str(&format!("{:02x}", (value & 127) | 128));
        value >>= 7;
    }
    hex + &format!("{value:02x}080801100218032004")
}

#[test]
fn awd_dedup_is_before_decoding_and_catalog_and_requires_matching_type_and_stamp() {
    let root = Fixture::new();
    let schema =
        "CREATE TABLE PLBBAgent_EventBackward_BBMavEventMetrics(metricId,metricData,bbtimestamp);";
    let hex = event_hex((816697 << 3) | 2);
    let upper = hex.to_uppercase();
    let columns = (0..50)
        .map(|i| format!("mid_{i},data_{i}"))
        .collect::<Vec<_>>()
        .join(",");
    let a = root.database(
        "a.db",
        &format!(
            "{schema}
        INSERT INTO PLBBAgent_EventBackward_BBMavEventMetrics VALUES
        (816697,'{hex}',10),(816697,'{hex}',10),(816697,'{hex}',NULL),(816697,'bad',10);"
        ),
    );
    let b = root.database("b.db", &format!("{schema}
        INSERT INTO PLBBAgent_EventBackward_BBMavEventMetrics VALUES
        (816697,'{upper}',10),(816697,'{hex}',11),(816697,'{hex}',NULL),(816697,'bad',10);
        CREATE TABLE PLBBAgent_EventBackward_BBMavPeriodicMetrics({columns},bbtimestamp);
        INSERT INTO PLBBAgent_EventBackward_BBMavPeriodicMetrics(mid_0,data_0,bbtimestamp) VALUES(816697,'{hex}',10);"));
    let raw = root.report(&[(FIRST, &a), (SECOND, &b)]);
    counts(source(&raw, "awd_event"), json!([8, 5, 2, 1]));
    counts(source(&raw, "awd_periodic"), json!([50, 1, 0, 49]));
    counts(source(&raw, "awd_radio"), json!([9, 6, 2, 1]));
    assert_eq!(raw["state"].as_array().unwrap().len(), 6);
    assert_eq!(raw["all"][0][1], "周期");
    assert_eq!(raw["all"][0][2], 1);
    assert_eq!(raw["all"][1][1], "事件");
    assert_eq!(raw["all"][1][2], 5);
}

#[test]
fn only_matching_safe_paths_are_extracted_and_single_file_rows_stay_compatible() {
    let root = Fixture::new();
    let db = root.database("single.db", "CREATE TABLE PLNetworkAgent_EventBackward_CumulativeNetworkUsage(timestamp,interface,DownBytes,UpBytes);
        INSERT INTO PLNetworkAgent_EventBackward_CumulativeNetworkUsage VALUES(10,'pdp_ip0',4,5);");
    let raw = root.report(&[
        (FIRST, &db),
        (
            "logs/powerlogs/powerlog_fixture_first.PLSQL-wal",
            b"sidecar",
        ),
        ("logs/powerlogs/other.PLSQL", b"unrelated"),
        ("logs/powerlogs/._powerlog_fixture_first.PLSQL", b"metadata"),
    ]);
    counts(source(&raw, "powerlog"), json!([1, 1, 0, 0]));
    assert_eq!(raw["usage"], json!([[10000, "pdp_ip0", 4, 5, "近似"]]));
    let (result, output) = Fixture::new().run(&[
        (FIRST, &db),
        ("logs/powerlogs/powerlog_invalid%.PLSQL", b"invalid"),
    ]);
    assert!(!result.status.success());
    assert!(String::from_utf8_lossy(&result.stderr).contains("异常归档路径"));
    assert!(!output.exists());
}
