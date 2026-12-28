use flate2::{Compression, write::GzEncoder};
use serde_json::Value;
use std::{
    fs,
    io::Write,
    path::Path,
    process::{Command, Stdio},
};

fn archive(root: &Path) -> std::path::PathBuf {
    let db = root.join("synthetic.db");
    let c = rusqlite::Connection::open(&db).unwrap();
    c.execute_batch("CREATE TABLE PLStorageOperator_EventForward_TimeOffset(timestamp REAL,system REAL);
 INSERT INTO PLStorageOperator_EventForward_TimeOffset VALUES(100,-1.5),(106,-1);
 CREATE TABLE PLProcessNetworkAgent_EventInterval_UsageDiff(timestamp REAL,timestampEnd REAL,ProcessName TEXT,BundleName TEXT,CellIn INTEGER,CellOut INTEGER);
 INSERT INTO PLProcessNetworkAgent_EventInterval_UsageDiff VALUES(105,108,'secretprocess','secretapp',123,456);
 CREATE TABLE PLBBAgent_EventForward_TelephonyRegistration(timestamp REAL,operator TEXT,subsId INTEGER,serviceOpt INTEGER,dataInd TEXT,status TEXT);
 INSERT INTO PLBBAgent_EventForward_TelephonyRegistration VALUES(101,'</script><script>test()',4,1,'LTE','RegisteredHome');
 CREATE TABLE PLBBAgent_EventBackward_BBMavEventMetrics(metricId INTEGER,metricData TEXT,bbtimestamp INTEGER);
 INSERT INTO PLBBAgent_EventBackward_BBMavEventMetrics VALUES(1,'0a0208010a020802',1);").unwrap();
    drop(c);
    let file = root.join("测试 package.tar.gz");
    let mut tar = tar::Builder::new(GzEncoder::new(
        fs::File::create(&file).unwrap(),
        Compression::fast(),
    ));
    let prefix = "sysdiagnose_2025.01.01_00-00-00-0330_iPhone-OS_iPhone_XX";
    tar.append_path_with_name(&db, format!("{prefix}/logs/powerlogs/powerlog_test.PLSQL"))
        .unwrap();
    let ips = root.join("sfa");
    fs::File::create(&ips).unwrap().write_all(br#"{}
 {"events":[{"connectedInterfaceType":"INTERFACE_TYPE_WIFI","eventTime":999,"transportProtocol":"NW_TRANSPORT_PROTOCOL_TCP","currentRTT":999},
 {"connectedInterfaceType":"INTERFACE_TYPE_CELLULAR","eventTime":1000,"transportProtocol":"NW_TRANSPORT_PROTOCOL_TCP","currentRTT":19}]}"#).unwrap();
    tar.append_path_with_name(
        &ips,
        format!("{prefix}/crashes_and_spins/SFA-networking.ips"),
    )
    .unwrap();
    tar.into_inner().unwrap().finish().unwrap();
    file
}
fn run(input: &Path, out: &Path) -> bool {
    Command::new(env!("CARGO_BIN_EXE_iphone-cellular-analyzer"))
        .arg(input)
        .arg(out)
        .output()
        .unwrap()
        .status
        .success()
}

fn assert_terminal_summary(output: &[u8]) {
    let stdout = std::str::from_utf8(output).unwrap();
    let completion: Vec<_> = stdout
        .lines()
        .filter(|line| line.contains("共分析出"))
        .collect();
    assert_eq!(completion, ["共分析出 3 条数据"]);
    for old_stat in ["信号测量", "服务快照", "吞吐区间", "峰值", "Mbps"] {
        assert!(!stdout.contains(old_stat));
    }
    assert!(!stdout.contains('\x1b'));
}

#[test]
fn reads_only_requested_fields_and_preserves_files() {
    let dir = tempfile::tempdir().unwrap();
    let input = archive(dir.path());
    let out = dir.path().join("report.html");
    let bytes = fs::read(&input).unwrap();
    let result = Command::new(env!("CARGO_BIN_EXE_iphone-cellular-analyzer"))
        .arg(&input)
        .arg(&out)
        .output()
        .unwrap();
    assert!(result.status.success());
    assert_terminal_summary(&result.stdout);
    assert_eq!(bytes, fs::read(&input).unwrap());
    let html = fs::read_to_string(&out).unwrap();
    for s in [
        "secretprocess",
        "secretapp",
        "</script><script>test()",
        "__APP__",
        "__BRAND_LOGO__",
        "__DATA__",
        "__STYLE__",
    ] {
        assert!(!html.contains(s))
    }
    assert!(html.contains(include_str!("../docs/assets/logo.svg")));
    assert!(html.contains("<title>iPhone 蜂窝分析</title>"));
    let data: Value = serde_json::from_str(
        html.split_once("id=\"report\">")
            .unwrap()
            .1
            .split_once("</script>")
            .unwrap()
            .0,
    )
    .unwrap();
    assert_eq!(data["info"]["时区偏移分钟"], -210);
    assert_eq!(data["process"][0][0], 103500);
    assert_eq!(data["process"][0][1], 107000);
    assert_eq!(data["sfar"].as_array().unwrap().len(), 1);
    assert_eq!(data["sfar"][0][1], 19);
    assert_eq!(data["all"].as_array().unwrap().len(), 1);
    assert_eq!(data["all"][0][2], 2);
    assert!(!run(&input, &out));
    assert_eq!(fs::read_to_string(&out).unwrap(), html);
    let mut bad = bytes;
    let n = bad.len();
    bad[n - 8] ^= 1;
    fs::write(&input, bad).unwrap();
    let broken = dir.path().join("bad.html");
    assert!(!run(&input, &broken));
    assert!(!broken.exists());
}

#[test]
fn one_argument_uses_the_executable_directory_without_prompting() {
    let dir = tempfile::tempdir().unwrap();
    let input = archive(dir.path());
    let bin_dir = dir.path().join("程序目录");
    fs::create_dir(&bin_dir).unwrap();
    let source_exe = Path::new(env!("CARGO_BIN_EXE_iphone-cellular-analyzer"));
    let exe = bin_dir.join(source_exe.file_name().unwrap());
    fs::copy(source_exe, &exe).unwrap();
    let result = Command::new(exe)
        .arg(&input)
        .current_dir(dir.path())
        .stdin(Stdio::null())
        .output()
        .unwrap();
    assert!(
        result.status.success(),
        "{}",
        String::from_utf8_lossy(&result.stderr)
    );
    assert!(!String::from_utf8_lossy(&result.stdout).contains("输入 sysdiagnose"));
    assert_terminal_summary(&result.stdout);
    let reports: Vec<_> = fs::read_dir(&bin_dir)
        .unwrap()
        .map(|entry| entry.unwrap().path())
        .filter(|path| path.extension().is_some_and(|ext| ext == "html"))
        .collect();
    assert_eq!(reports.len(), 1);
    assert!(
        fs::read_to_string(&reports[0])
            .unwrap()
            .contains("id=\"report\"")
    );
}

#[test]
fn redirected_input_uses_plain_text_prompts_and_exits_after_saving() {
    let dir = tempfile::tempdir().unwrap();
    let input = archive(dir.path());
    let report = dir.path().join("输出 报告.html");
    let mut child = Command::new(env!("CARGO_BIN_EXE_iphone-cellular-analyzer"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    write!(
        child.stdin.take().unwrap(),
        "& '{}'\n\"{}\"\n",
        input.display().to_string().replace('\'', "''"),
        report.display()
    )
    .unwrap();
    let result = child.wait_with_output().unwrap();
    assert!(
        result.status.success(),
        "{}",
        String::from_utf8_lossy(&result.stderr)
    );
    assert!(report.is_file());
    assert_terminal_summary(&result.stdout);
    let stdout = String::from_utf8(result.stdout).unwrap();
    assert!(stdout.starts_with("iPhone 蜂窝分析"));
    assert!(stdout.contains("输入 sysdiagnose") && stdout.contains("[6/6]"));
    assert!(!stdout.contains('\x1b') && !stdout.contains("按 O 回车"));
}

#[test]
fn research_notes_stay_out_of_reports() {
    for asset in [
        include_str!("../web/template.html"),
        include_str!("../web/app.js"),
        include_str!("../web/model.js"),
        include_str!("../web/quality.js"),
        include_str!("../web/timeline.js"),
        include_str!("../web/distribution.js"),
        include_str!("../web/insights.js"),
        include_str!("../web/failure-review.js"),
        include_str!("../web/schema.json"),
        include_str!("../web/style.css"),
        include_str!("../web/timeline.css"),
        include_str!("../web/distribution.css"),
        include_str!("../web/insights.css"),
        include_str!("../web/failure-review.css"),
        include_str!("../src/logs.rs"),
        include_str!("../src/failures.rs"),
        include_str!("../src/power.rs"),
    ] {
        for label in [
            "推定",
            "推断",
            "猜测",
            "候选",
            "置信度",
            "单位证据",
            "交叉验证",
        ] {
            assert!(!asset.contains(label), "开发标记进入用户报告：{label}");
        }
    }
}

#[test]
fn template_has_no_sample_rows() {
    let schema: Value = serde_json::from_str(include_str!("../web/schema.json")).unwrap();
    assert_eq!(schema.as_object().unwrap().len(), 49);
    for table in schema.as_object().unwrap().values() {
        assert!(table[3].as_array().unwrap().is_empty());
        for i in table[4].as_array().unwrap() {
            assert!(i.as_u64().unwrap() < table[1].as_array().unwrap().len() as u64)
        }
    }
}
