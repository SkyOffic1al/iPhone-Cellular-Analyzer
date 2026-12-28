use flate2::{Compression, write::GzEncoder};
use serde_json::{Value, json};
use std::{fs, path::Path, process::Command};

const DB: &str = "logs/powerlogs/powerlog_private_name.PLSQL";
const IPS: &str = "crashes_and_spins/SFA-networking-private_name.ips";
const TRACE: &str = "system_logs.logarchive/Persist/private_name.tracev3";

fn sandbox() -> tempfile::TempDir {
    let target = Path::new(env!("CARGO_MANIFEST_DIR")).join("target");
    fs::create_dir_all(&target).unwrap();
    tempfile::tempdir_in(target).unwrap()
}

fn archive(root: &Path, entries: &[(&str, &[u8])]) -> std::path::PathBuf {
    let file = root.join("private_input.tar.gz");
    let mut tar = tar::Builder::new(GzEncoder::new(
        fs::File::create(&file).unwrap(),
        Compression::fast(),
    ));
    for (name, bytes) in entries {
        let mut header = tar::Header::new_gnu();
        header.set_mode(0o600);
        header.set_size(bytes.len() as u64);
        tar.append_data(&mut header, format!("diagnostic/{name}"), *bytes)
            .unwrap();
    }
    tar.into_inner().unwrap().finish().unwrap();
    file
}

fn database(root: &Path, sql: &str) -> Vec<u8> {
    let path = root.join("data.db");
    let connection = rusqlite::Connection::open(&path).unwrap();
    connection.execute_batch(sql).unwrap();
    drop(connection);
    fs::read(path).unwrap()
}

fn run(input: &Path, output: &Path) -> std::process::Output {
    Command::new(env!("CARGO_BIN_EXE_iphone-cellular-analyzer"))
        .arg(input)
        .arg(output)
        .output()
        .unwrap()
}

fn read_report(out: &Path) -> Value {
    let html = fs::read_to_string(out).unwrap();
    for private in [
        "private_name",
        "private_input",
        "sensitive_value",
        "192.0.2.31",
    ] {
        assert!(!html.contains(private), "报告包含 {private}");
    }
    let (_, body) = html.split_once("id=\"report\">").unwrap();
    let raw: Value = serde_json::from_str(body.split_once("</script>").unwrap().0).unwrap();
    let quality = &raw["quality"];
    assert_eq!(quality["version"], 1);
    let mut ids = std::collections::HashSet::new();
    for row in quality["sources"].as_array().unwrap() {
        assert!(ids.insert(row["id"].as_str().unwrap()));
        for key in ["name", "unit", "note"] {
            assert!(!row[key].as_str().unwrap().is_empty());
        }
        assert!(matches!(
            row["status"].as_str().unwrap(),
            "ok" | "empty" | "missing" | "partial" | "error" | "unsupported"
        ));
        let stats = ["seen", "accepted", "rejected", "skipped"].map(|key| {
            let value = row.get(key).unwrap();
            assert!(value.is_null() || value.is_u64());
            value.as_u64()
        });
        if let [Some(seen), Some(ok), Some(bad), Some(skipped)] = stats {
            assert_eq!(seen, ok + bad + skipped, "{}", row["id"]);
        }
    }
    raw
}

fn source<'a>(raw: &'a Value, id: &str) -> &'a Value {
    raw["quality"]["sources"]
        .as_array()
        .unwrap()
        .iter()
        .find(|row| row["id"] == id)
        .unwrap_or_else(|| panic!("缺少质量源 {id}"))
}

fn counts(row: &Value, status: &str, values: Value) {
    assert_eq!(row["status"], status, "{row}");
    assert_eq!(
        json!([
            row["seen"],
            row["accepted"],
            row["rejected"],
            row["skipped"]
        ]),
        values,
        "{row}"
    );
}

#[test]
fn sfa_transport_counts_require_cellular_tcp_and_keep_unknowns_blank() {
    let root = sandbox();
    let ips = br#"{"events":[
      {"eventTime":101,"connectedInterfaceType":"INTERFACE_TYPE_WIFI","transportProtocol":"NW_TRANSPORT_PROTOCOL_TCP","bytesIn":800},
      {"eventTime":102,"connectedInterfaceType":"INTERFACE_TYPE_CELLULAR","transportProtocol":"NW_TRANSPORT_PROTOCOL_UDP","bytesIn":700},
      {"eventTime":103,"connectedInterfaceType":"INTERFACE_TYPE_CELLULAR","transportProtocol":"NW_TRANSPORT_PROTOCOL_TCP","synRetransmissionCount":2,"dataStallCount":0,"bytesIn":42,"bytesOut":12,"bytesOutOfOrder":-1,"currentRTT":"sensitive_value","bytesRetransmitted":"sensitive_value","ecnCapablePacketsMarked":1}
    ]}"#;
    let input = archive(root.path(), &[(IPS, ips)]);
    let output = root.path().join("tcp.html");
    assert!(run(&input, &output).status.success());
    let raw = read_report(&output);
    assert_eq!(
        raw["sfar"],
        json!([[
            103, null, null, null, null, null, null, 2, 0, 42, 12, null, null, null, null, 1, null
        ]])
    );
    counts(source(&raw, "sfa_events"), "ok", json!([3, 1, 0, 2]));
}

#[test]
fn database_tables_distinguish_absence_schema_empty_and_rejected_rows() {
    let root = sandbox();
    let sql = "
        CREATE TABLE PLStorageOperator_EventForward_TimeOffset(timestamp,system);
        INSERT INTO PLStorageOperator_EventForward_TimeOffset VALUES(0,1),('sensitive_value',0);
        CREATE TABLE PLBBAgent_EventForward_TelephonyRegistration(timestamp,subsId,serviceOpt,dataInd,status);
        INSERT INTO PLBBAgent_EventForward_TelephonyRegistration VALUES(2,1,1,'LTE','RegisteredHome'),('sensitive_value',1,1,'LTE','RegisteredHome');
        CREATE TABLE PLBBAgent_EventForward_SDM(timestamp,subsId);
        CREATE TABLE BasebandMetrics_QuickSwitch_1_2(timestamp,state);
        CREATE TABLE PLPushAgent_EventPoint_ReceivedPush(timestamp,DidWake,Size,ConnectionType);
        INSERT INTO PLPushAgent_EventPoint_ReceivedPush VALUES(3,0,9,'wifi');
        CREATE TABLE PLBBAgent_EventBackward_BBMavEventMetrics(metricId,metricData,bbtimestamp);
        INSERT INTO PLBBAgent_EventBackward_BBMavEventMetrics VALUES(1,'0a0208010a020802',1),(816697,'sensitive_value',2);
        CREATE TABLE PLBBAgent_EventBackward_BBMavPeriodicMetrics(mid_0,data_0,bbtimestamp);";
    let db = database(root.path(), sql);
    let input = archive(root.path(), &[(DB, &db)]);
    let output = root.path().join("report.html");
    let process = run(&input, &output);
    assert!(
        process.status.success(),
        "{}",
        String::from_utf8_lossy(&process.stderr)
    );
    let raw = read_report(&output);
    assert_eq!(raw["reg"].as_array().unwrap().len(), 1);
    assert_eq!(raw["all"][0][2], 2); // Two envelopes in one input slot.
    counts(source(&raw, "powerlog"), "ok", json!([1, 1, 0, 0]));
    counts(
        source(&raw, "powerlog_time_offset"),
        "partial",
        json!([2, 1, 1, 0]),
    );
    counts(
        source(&raw, "powerlog_registration"),
        "partial",
        json!([2, 1, 1, 0]),
    );
    counts(
        source(&raw, "powerlog_sdm"),
        "unsupported",
        json!([null, null, null, null]),
    );
    counts(
        source(&raw, "powerlog_cellular_active"),
        "missing",
        json!([null, null, null, null]),
    );
    counts(
        source(&raw, "powerlog_quick_switch"),
        "empty",
        json!([0, 0, 0, 0]),
    );
    counts(source(&raw, "powerlog_push"), "empty", json!([1, 0, 0, 1]));
    assert!(
        source(&raw, "powerlog_push")["note"]
            .as_str()
            .unwrap()
            .contains("排除")
    );
    counts(source(&raw, "awd_event"), "partial", json!([2, 1, 1, 0]));
    counts(
        source(&raw, "awd_periodic"),
        "unsupported",
        json!([null, null, null, null]),
    );
    counts(source(&raw, "awd_radio"), "partial", json!([1, 0, 1, 0]));
    counts(
        source(&raw, "unified_qmi"),
        "missing",
        json!([null, null, null, null]),
    );
}

#[test]
fn damaged_sources_degrade_alongside_valid_sfa_events_and_interfaces() {
    let root = sandbox();
    let ips = br#"{}
      {"events":[
       {"eventTime":1,"connectedInterfaceType":"INTERFACE_TYPE_CELLULAR","transportProtocol":"NW_TRANSPORT_PROTOCOL_TCP","currentRTT":4,"l2Report_cellularRsrp":-95},
       {"eventTime":2,"connectedInterfaceType":"INTERFACE_TYPE_WIFI","transportProtocol":"NW_TRANSPORT_PROTOCOL_TCP"},
       {"eventTime":"sensitive_value","connectedInterfaceType":"INTERFACE_TYPE_CELLULAR","transportProtocol":"NW_TRANSPORT_PROTOCOL_TCP"}
      ]}
      {"sensitive_value":"#;
    let input = archive(
        root.path(),
        &[
            (DB, b"sensitive_value"),
            (TRACE, b"sensitive_value"),
            (IPS, ips),
            (
                "logs/Networking/ifconfig.txt",
                b"pdp_ip0: flags=0<> mtu 1500\n   inet 192.0.2.31\npdp_ip1: sensitive_value\n",
            ),
            ("logs/Networking/netstat.txt", b""),
        ],
    );
    let output = root.path().join("report.html");
    let process = run(&input, &output);
    assert!(
        process.status.success(),
        "{}",
        String::from_utf8_lossy(&process.stderr)
    );
    let raw = read_report(&output);
    counts(source(&raw, "powerlog"), "error", json!([1, 0, 1, 0]));
    counts(source(&raw, "unified_logs"), "error", json!([1, 0, 1, 0]));
    counts(
        source(&raw, "unified_connection"),
        "error",
        json!([null, null, null, null]),
    );
    counts(source(&raw, "sfa_files"), "partial", json!([1, 0, 1, 0]));
    counts(source(&raw, "sfa_events"), "partial", json!([3, 1, 1, 1]));
    counts(source(&raw, "ifconfig"), "partial", json!([2, 1, 1, 0]));
    counts(source(&raw, "netstat"), "empty", json!([0, 0, 0, 0]));
    counts(
        source(&raw, "skywalk"),
        "missing",
        json!([null, null, null, null]),
    );
    assert_eq!(raw["sfar"].as_array().unwrap().len(), 1);
    assert_eq!(raw["sfa"].as_array().unwrap().len(), 1);
    assert!(String::from_utf8_lossy(&process.stdout).contains("共分析出 2 条数据"));
}

#[test]
fn no_recognizable_records_still_fails_without_emitting_a_report() {
    let root = sandbox();
    let input = archive(
        root.path(),
        &[(DB, b""), (TRACE, b""), (IPS, br#"{"events":[]}"#)],
    );
    let output = root.path().join("report.html");
    let process = run(&input, &output);
    assert!(!process.status.success());
    let error = String::from_utf8_lossy(&process.stderr);
    assert!(error.contains("没有可识别的蜂窝记录"));
    assert!(!error.contains("private"));
    assert!(!output.exists());
}

#[test]
fn metadata_and_catalog_only_are_not_measurements() {
    let root = sandbox();
    let db = database(
        root.path(),
        "CREATE TABLE PLBBAgent_EventBackward_BBMavEventMetrics(metricId,metricData,bbtimestamp);
      INSERT INTO PLBBAgent_EventBackward_BBMavEventMetrics VALUES(1,'0a020801',1);
      CREATE TABLE BasebandMetrics_QuickSwitch_1_2(timestamp,state);
      INSERT INTO BasebandMetrics_QuickSwitch_1_2 VALUES(1e30,1);",
    );
    let input = archive(root.path(), &[(DB, &db)]);
    let output = root.path().join("report.html");
    assert!(!run(&input, &output).status.success());
    assert!(!output.exists());
}

#[test]
fn extra_databases_and_non_target_messages_are_accounted_for() {
    let root = sandbox();
    let db = database(
        root.path(),
        "CREATE TABLE BasebandMetrics_QuickSwitch_1_2(timestamp,state);
      INSERT INTO BasebandMetrics_QuickSwitch_1_2 VALUES(1,0);",
    );
    let input = archive(root.path(), &[(DB, &db), ("logs/powerlogs/powerlog_second.PLSQL", &db),
       (IPS, br#"{"events":[{"eventType":"networkingHealthSummary"},{"eventTime":1e30,"l2Report_cellularRsrp":-75}]}"#),
       ("logs/Networking/ifconfig.txt", b"pdp_ip0: flags=0<> mtu 1500\n domain:Cellular type:Internet test\n"),
       ("logs/Networking/skywalk.txt",b"tcp4 test pdp_ip0 no-rtt\n")]);
    let output = root.path().join("report.html");
    assert!(run(&input, &output).status.success());
    let raw = read_report(&output);
    assert_eq!(raw["quick"].as_array().unwrap().len(), 1);
    counts(source(&raw, "powerlog"), "partial", json!([2, 1, 0, 1]));
    counts(source(&raw, "sfa_events"), "error", json!([2, 0, 1, 1]));
    counts(source(&raw, "skywalk"), "empty", json!([1, 0, 0, 1]));
}
