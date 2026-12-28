use crate::{
    push,
    quality::{Counts, Outcome, Quality, Source, Status},
};
use regex::Regex;
use serde_json::{Value, json};
use std::{collections::HashSet, fs, io::ErrorKind, path::Path};

const SFA_FILES: Source = Source::new("sfa_files", "SFA 快照文件", "个文件");
const SFA_EVENTS: Source = Source::new("sfa_events", "SFA 网络事件", "个事件");
const IFCONFIG: Source = Source::new("ifconfig", "蜂窝接口配置", "个接口段");
const NETSTAT: Source = Source::new("netstat", "协议栈与队列快照", "个条目");
const SKYWALK: Source = Source::new("skywalk", "Skywalk 快照", "行");

enum SfaFile {
    Valid,
    Blank,
    UnknownSchema,
    Malformed,
}

fn sfa(bytes: &[u8], d: &mut Value, stats: &mut Counts) -> SfaFile {
    let mut have_document = false;
    let mut have_events = false;
    for doc in serde_json::Deserializer::from_slice(bytes).into_iter::<Value>() {
        let Ok(doc) = doc else {
            return SfaFile::Malformed;
        };
        have_document = true;
        let Some(events) = doc["events"].as_array() else {
            continue;
        };
        have_events = true;
        for e in events {
            let cell = e["connectedInterfaceType"] == "INTERFACE_TYPE_CELLULAR";
            let rtt = cell && e["transportProtocol"] == "NW_TRANSPORT_PROTOCOL_TCP";
            let rtt_fields = [
                "currentRTT",
                "smoothedRTT",
                "bestRTT",
                "rTTvariance",
                "flowConnectMilliseconds",
                "protocolEstablishmentReports_0_handshakeRTTMilliseconds",
            ];
            let counters = [
                "synRetransmissionCount",
                "dataStallCount",
                "bytesIn",
                "bytesOut",
                "bytesRetransmitted",
                "bytesOutOfOrder",
                "ecnCapablePacketsSent",
                "ecnCapablePacketsAcked",
                "ecnCapablePacketsMarked",
                "ecnCapablePacketsLost",
            ];
            let has_tcp = rtt
                && (rtt_fields.iter().any(|key| e[*key].is_number())
                    || counters.iter().any(|key| e[*key].is_u64()));
            let f = |key: &str| &e[format!("l2Report_cellular{key}")];
            let l2 = f("Rsrp").is_number();
            let time = e["eventTime"].as_f64().filter(|v| v.abs() < 8.63e15);
            let outcome = if !e.is_object() {
                Outcome::Rejected
            } else if has_tcp || l2 {
                if time.is_some() {
                    Outcome::Accepted
                } else {
                    Outcome::Rejected
                }
            } else if rtt {
                Outcome::Rejected
            } else if cell || !f("Rsrp").is_null() {
                // A cellular non-TCP event is outside the RTT scope; it only
                // qualifies for L2 when there is a reported cellular RSRP.
                if e["transportProtocol"].is_string() && f("Rsrp").is_null() {
                    Outcome::Skipped
                } else {
                    Outcome::Rejected
                }
            } else if e["connectedInterfaceType"].is_string() || e["eventType"].is_string() {
                Outcome::Skipped
            } else {
                Outcome::Rejected
            };
            stats.add(outcome);
            let Some(t) = time.map(|x| x as i64) else {
                continue;
            };
            if has_tcp {
                let mut row = vec![json!(t)];
                row.extend(rtt_fields.map(|key| match &e[key] {
                    Value::Number(n) => Value::Number(n.clone()),
                    _ => Value::Null,
                }));
                row.extend(counters.map(|key| json!(e[key].as_u64())));
                push(d, "sfar", Value::Array(row));
            }
            if !l2 {
                continue;
            }
            let band = f("BandInfo").as_u64().map(|x| {
                format!(
                    "{}{x}",
                    match f("Band").as_str() {
                        Some("NW_L2_BAND_SUB6" | "NW_L2_BAND_MMWAVE") => "n",
                        _ => "",
                    }
                )
            });
            let mut row = vec![json!(t), json!(if cell { "是" } else { "否" }), json!(band)];
            for k in [
                "Rsrp",
                "Snr",
                "Bars",
                "Lqm",
                "Score",
                "KnownGood",
                "SliceActive",
                "Bandwidth",
                "RxByteCount",
                "TxByteCount",
                "RxPacketCount",
                "TxPacketCount",
                "Uarfcn",
            ] {
                row.push(f(k).clone())
            }
            push(d, "sfa", Value::Array(row));
            for i in 0..32 {
                let q = |key: &str| &e[format!("l2Report_queueStats_{i}_{key}")];
                if q("interfaceType") != "INTERFACE_TYPE_CELLULAR" {
                    continue;
                }
                let Some(slot) = q("slot").as_str().filter(|v| {
                    v.starts_with("NW_FQ_")
                        && v.bytes().all(|x| x.is_ascii_uppercase() || x == b'_')
                }) else {
                    continue;
                };
                let v = [q("minQueueDelay"), q("avgQueueDelay"), q("maxQueueDelay")];
                let ms = v.map(|x| x.as_f64().map(|n| n / 1e6));
                push(
                    d,
                    "sfaq",
                    json!([t, slot, v[0], v[1], v[2], ms[0], ms[1], ms[2]]),
                );
            }
        }
    }
    if have_events {
        SfaFile::Valid
    } else if have_document {
        SfaFile::UnknownSchema
    } else {
        SfaFile::Blank
    }
}

fn read_sfa(dir: &Path, d: &mut Value, quality: &mut Quality) -> std::io::Result<()> {
    let mut files = Counts::default();
    let mut events = Counts::default();
    let mut unreadable = 0;
    let mut malformed = 0;
    let mut schema = 0;
    for file in fs::read_dir(dir)? {
        let path = file?.path();
        if path.extension().is_some_and(|x| x == "ips") {
            match fs::read(path).map(|bytes| sfa(&bytes, d, &mut events)) {
                Ok(SfaFile::Valid) => files.add(Outcome::Accepted),
                Ok(SfaFile::Blank) => files.add(Outcome::Skipped),
                Ok(SfaFile::UnknownSchema) => {
                    schema += 1;
                    files.add(Outcome::Rejected);
                }
                Ok(SfaFile::Malformed) => {
                    malformed += 1;
                    files.add(Outcome::Rejected);
                }
                Err(_) => {
                    unreadable += 1;
                    files.add(Outcome::Rejected);
                }
            }
        }
    }
    if files.seen() == 0 {
        quality.availability(SFA_FILES, Status::Missing, "未找到 SFA 网络快照文件");
        quality.availability(SFA_EVENTS, Status::Missing, "缺少 SFA 文件，无法检查事件");
        return Ok(());
    }
    let note = format!(
        "统计 SFA 快照文件；空白 {}，不可读 {unreadable}，JSON 损坏 {malformed}，缺事件数组 {schema}",
        files.skipped
    );
    let status = match (files.accepted, files.rejected) {
        (0, 0) => Status::Empty,
        (0, n) if n == schema => Status::Unsupported,
        (0, _) if events.seen() > 0 => Status::Partial,
        (0, _) => Status::Error,
        (_, 0) => Status::Ok,
        _ => Status::Partial,
    };
    quality.observed(SFA_FILES, status, &files, &note);
    let scope = "每个事件计一次；须有时间及蜂窝 TCP 读数或蜂窝无线指标，其他类型和汇总事件排除";
    if files.rejected == 0 {
        quality.measured(SFA_EVENTS, &events, scope, "没有事件记录");
    } else if files.accepted > 0 || events.seen() > 0 {
        quality.observed(
            SFA_EVENTS,
            Status::Partial,
            &events,
            &format!("{scope}；仅统计已读取的事件数组"),
        );
    } else {
        quality.availability(SFA_EVENTS, status, "没有可读取的事件数组，事件数未知");
    }
    Ok(())
}

#[derive(Default)]
struct Snapshot {
    text: String,
    issue: Option<(Status, &'static str)>,
}

impl Snapshot {
    fn read(path: &Path) -> Self {
        match fs::read(path) {
            Ok(bytes) => {
                let issue = std::str::from_utf8(&bytes)
                    .is_err()
                    .then_some((Status::Partial, "含无效文本编码，仅统计可识别内容"));
                Self {
                    text: String::from_utf8_lossy(&bytes).into_owned(),
                    issue,
                }
            }
            Err(error) => Self {
                text: String::new(),
                issue: Some(if error.kind() == ErrorKind::NotFound {
                    (Status::Missing, "未找到快照文件")
                } else {
                    (Status::Error, "快照文件无法读取")
                }),
            },
        }
    }

    fn finish(
        &self,
        quality: &mut Quality,
        source: Source,
        counts: &Counts,
        scope: &str,
        gated: bool,
    ) {
        if !gated && counts.seen() > 0 {
            let note = if self.issue.is_some() {
                "快照含无效文本编码，且接口配置不可用，无法确定应处理的蜂窝接口"
            } else {
                "接口配置不可用，无法确定应处理的蜂窝接口"
            };
            quality.push(
                source,
                Status::Unsupported,
                [Some(counts.seen()), None, None, None],
                note,
            );
            return;
        }
        if let Some((status, note)) = self.issue {
            if counts.seen() == 0 {
                quality.availability(
                    source,
                    if matches!(status, Status::Partial) {
                        Status::Error
                    } else {
                        status
                    },
                    note,
                );
            } else {
                quality.observed(source, status, counts, &format!("{scope}；{note}"));
            }
        } else if self.text.trim().is_empty() {
            quality.observed(source, Status::Empty, counts, "快照文件为空白");
        } else {
            quality.measured(source, counts, scope, "无匹配条目");
        }
    }
}

pub fn read(dir: &Path, d: &mut Value, quality: &mut Quality) -> anyhow::Result<()> {
    read_sfa(dir, d, quality)?;
    let mut interfaces = HashSet::new();
    let ifconfig = Snapshot::read(&dir.join("ifconfig.txt"));
    let header = Regex::new(r"(?m)^([\w]+): flags=.*?mtu (\d+)")?;
    let candidate = Regex::new(r"(?m)^pdp_ip\d*:")?;
    let marks = header.captures_iter(&ifconfig.text).collect::<Vec<_>>();
    let mut ifstats = Counts::default();
    for line in ifconfig.text.lines() {
        if candidate.is_match(line) && !header.is_match(line) {
            ifstats.add(Outcome::Rejected);
        }
    }
    for (i, m) in marks.iter().enumerate() {
        let name = &m[1];
        if !name.starts_with("pdp_ip") || !name[6..].bytes().all(|x| x.is_ascii_digit()) {
            continue;
        }
        let body = &ifconfig.text[m.get(0).unwrap().end()
            ..marks
                .get(i + 1)
                .map_or(ifconfig.text.len(), |c| c.get(0).unwrap().start())];
        let body = candidate
            .find(body)
            .map_or(body, |next| &body[..next.start()]);
        let roles = ["Internet", "IMS", "MMS", "VVM"]
            .into_iter()
            .filter(|r| body.contains(&format!("domain:Cellular type:{r} ")))
            .collect::<Vec<_>>();
        let ip = [("inet ", "IPv4"), ("inet6 ", "IPv6")]
            .into_iter()
            .filter_map(|(k, v)| body.contains(k).then_some(v))
            .collect::<Vec<_>>();
        if roles.contains(&"Internet") {
            d["info"]["internet"] = json!(name)
        }
        if roles.contains(&"Internet") || roles.contains(&"IMS") {
            interfaces.insert(name.to_string());
        }
        if !roles.is_empty() || !ip.is_empty() {
            ifstats.add(Outcome::Accepted);
            push(
                &mut d["info"],
                "interfaces",
                json!([name, roles.join(" / "), &m[2], ip.join(" / ")]),
            )
        } else {
            ifstats.add(Outcome::Skipped);
        }
    }
    if ifconfig.issue.is_none()
        && !ifconfig.text.trim().is_empty()
        && marks.is_empty()
        && ifstats.seen() == 0
    {
        quality.availability(
            IFCONFIG,
            Status::Unsupported,
            "快照可读，但未识别接口段格式",
        );
    } else {
        ifconfig.finish(
            quality,
            IFCONFIG,
            &ifstats,
            "统计识别出的蜂窝接口段；无角色和 IP 类型时排除",
            true,
        );
    }
    let gated = !interfaces.is_empty()
        || (ifconfig.issue.is_none() && ifstats.rejected == 0 && !marks.is_empty());
    let net = Snapshot::read(&dir.join("netstat.txt"));
    let sky = Snapshot::read(&dir.join("skywalk.txt"));
    let mut netstats = Counts::default();
    let mut skystats = Counts::default();
    let metric = Regex::new(r"^\s+([\d.]+) (.+)")?;
    let section = Regex::new(r"^(tcp|udp|ip6|icmp6|link heuristics) on (pdp_ip\d+):?$")?;
    let queue = Regex::new(
        r"(?s)pri:\s+(\w+).*?qset idx:\s*(\d+).*?dequeued pkts:\s*(\d+)\s+bytes:\s*(\d+).*?target qdelay:\s*([\d.]+).*?stalls:\s*(\d+).*?failed:\s*(\d+).*?drop overflow:\s*(\d+).*?early:\s*(\d+).*?memfail:\s*(\d+).*?duprexmt:\s*(\d+).*?congestion drops:\s*(\d+).*?CE marked:\s*(\d+).*?L4S pkts:\s*(\d+)",
    )?;
    let mut name = "";
    let mut proto = "";
    for line in net.text.lines() {
        if let Some(c) = section.captures(line) {
            proto = c.get(1).unwrap().as_str();
            name = c.get(2).unwrap().as_str();
            continue;
        }
        if !line.starts_with([' ', '\t']) && !line.is_empty() {
            name = ""
        }
        if !name.is_empty() && line.trim_start().starts_with(|c: char| c.is_ascii_digit()) {
            if !interfaces.contains(name) {
                netstats.add(Outcome::Skipped);
            } else if let Some(c) = metric.captures(line) {
                netstats.add(Outcome::Accepted);
                push(d, "stack", json!([name, proto, c[2].trim(), &c[1]]));
            } else {
                netstats.add(Outcome::Rejected);
            }
        }
    }
    for part in net.text.split("\n\n") {
        let iface = part.lines().next().unwrap_or("").trim_end_matches(':');
        if !iface
            .strip_prefix("pdp_ip")
            .is_some_and(|n| !n.is_empty() && n.bytes().all(|b| b.is_ascii_digit()))
            && !interfaces.contains(iface)
        {
            continue;
        }
        for block in part.split("================") {
            if !block.contains("pri:") {
                continue;
            }
            if !interfaces.contains(iface) {
                netstats.add(Outcome::Skipped);
            } else if let Some(c) = queue.captures(block) {
                netstats.add(Outcome::Accepted);
                let mut row = vec![json!(iface), json!(&c[2]), json!(&c[1])];
                for i in 3..=14 {
                    row.push(json!(c[i].parse::<f64>().ok()))
                }
                push(d, "queue", Value::Array(row));
            } else {
                netstats.add(Outcome::Rejected);
            }
        }
    }
    let tcp =
        Regex::new(r"^\s*(tcp[46])\s+.*?\s+(pdp_ip\d+)\s+.*?\s+([\d.]+) ms\s+([\d.]+) ms\s+")?;
    let value = Regex::new(r"^\s+(\w+)\s*:\s*(\d+)\s*$")?;
    let mut group = 0;
    name = "";
    for line in sky.text.lines() {
        let first = line.split_whitespace().next().unwrap_or("");
        if matches!(first, "tcp4" | "tcp6") && line.contains("pdp_ip") {
            if let Some(c) = tcp.captures(line) {
                if interfaces.contains(&c[2]) {
                    skystats.add(Outcome::Accepted);
                    push(d, "tcp", json!([&c[1], &c[3], &c[4]]));
                } else {
                    skystats.add(Outcome::Skipped);
                }
            } else if !line.contains(" ms") {
                skystats.add(Outcome::Skipped);
            } else {
                skystats.add(Outcome::Rejected);
            }
        }
        if line.starts_with("# skywalkctl ") {
            group = if line.contains("flow-switch") {
                1
            } else if line.contains("interface") {
                2
            } else {
                0
            };
            name = "";
            continue;
        }
        if line.starts_with('#') {
            name = "";
            continue;
        }
        if line.starts_with("pdp_ip") {
            name = line.trim();
            continue;
        }
        if !line.starts_with([' ', '\t']) && !line.is_empty() && !line.contains('-') {
            name = ""
        }
        if group > 0 && !name.is_empty() && line.starts_with([' ', '\t']) && line.contains(':') {
            if !interfaces.contains(name) {
                skystats.add(Outcome::Skipped);
            } else if let Some(c) = value.captures(line) {
                skystats.add(Outcome::Accepted);
                push(
                    d,
                    "stack",
                    json!([name, format!("Skywalk {group}"), &c[1], &c[2]]),
                );
            } else {
                skystats.add(Outcome::Rejected);
            }
        }
    }
    net.finish(
        quality,
        NETSTAT,
        &netstats,
        "统计蜂窝协议指标行及队列区块；排除非 Internet／IMS 接口",
        gated,
    );
    sky.finish(
        quality,
        SKYWALK,
        &skystats,
        "统计蜂窝 TCP 和计数器行；排除非 Internet／IMS 接口及未报告毫秒时延的 TCP 行",
        gated,
    );
    Ok(())
}
