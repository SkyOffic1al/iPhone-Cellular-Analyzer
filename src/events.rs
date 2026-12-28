use crate::{
    push,
    quality::{Counts, Outcome},
};
use macos_unifiedlogs::log_entry::LogEntry;
use regex::Regex;
use serde_json::{Value, json};
use std::{collections::HashMap, sync::OnceLock};
#[path = "failures.rs"]
mod failures;

macro_rules! re {
    ($pattern:literal) => {{
        static RE: OnceLock<Regex> = OnceLock::new();
        RE.get_or_init(|| Regex::new($pattern).unwrap())
    }};
}
#[derive(Default)]
pub struct Events {
    pub connections: Counts,
    pub failure_counts: Counts,
    processes: HashMap<String, usize>,
    cells: HashMap<String, usize>,
    rats: HashMap<String, String>,
    uplinks: Vec<String>,
}
fn seconds(text: &str) -> Option<i64> {
    let v = (text.parse::<f64>().ok()? * 1000.).round();
    (v < 4294967295.).then_some(v as i64)
}
fn event(d: &mut Value, t: i64, name: &str, rat: &str, detail: String, src: &str) {
    push(d, "event", json!([t, name, rat, detail, src]))
}

pub(crate) fn subscription_suffix(suffix: &str) -> Option<u32> {
    // This is the entire suffix after a recognized prefix, not the last dot segment.
    if !suffix.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    suffix.parse().ok()
}

fn signal_subscription(category: &str) -> Option<u32> {
    let fields = re!(r"\Asig\.(?:(?:nr|qmi|mav[0-9]+)\.)?([0-9]+)\z").captures(category)?;
    fields[1].parse().ok()
}

impl Events {
    fn connection(&mut self, d: &mut Value, t: i64, p: &str, m: &str) -> Outcome {
        let Some((_, x)) = m.split_once("Connected Path:") else {
            return Outcome::Rejected;
        };
        // Only a cellular interface explicitly marked as in use is in scope.
        if !x.contains("uses cell") || !x.contains("interface: pdp_ip") {
            return Outcome::Skipped;
        }
        let Some(mode) = re!(r"interface: pdp_ip\d+\[(\w+)\]").captures(x) else {
            return Outcome::Rejected;
        };
        let Some(nums)=re!(r"bytes in/out: (\d+)/(\d+), packets in/out: (\d+)/(\d+), rtt: ([\d.]+)s, retransmitted bytes: (\d+), out-of-order bytes: (\d+)").captures(x)else{return Outcome::Rejected};
        let Some(rtt) = seconds(&nums[5]) else {
            return Outcome::Rejected;
        };
        let mut stages = HashMap::new();
        let mut kind = "";
        for c in re!(r"(DNS|TCP|UDP|QUIC|TLS 1\.3)(?: @[\d.]+s)? took ([\d.]+)s").captures_iter(x) {
            let proto = c.get(1).unwrap().as_str();
            if kind.is_empty() && matches!(proto, "TCP" | "UDP" | "QUIC") {
                kind = proto
            }
            let value = if proto == "DNS" {
                c[2].parse::<f64>().ok().map(|x| (x * 1000.).round() as i64)
            } else {
                seconds(&c[2])
            };
            stages.insert(proto, value);
        }
        let duration = re!(r"Duration: ([\d.]+)s")
            .captures(x)
            .and_then(|c| seconds(&c[1]));
        let quality = re!(r"LQM: (\w+)").captures(x).map(|c| c[1].to_owned());
        let mut row = vec![
            json!(t),
            json!(&mode[1]),
            json!(kind),
            json!(quality),
            json!(rtt),
            json!(stages.get("DNS")),
            json!(stages.get(kind)),
            json!(stages.get("TLS 1.3")),
            json!(duration),
        ];
        for i in [1, 2, 3, 4, 6, 7] {
            let Ok(value) = nums[i].parse::<u64>() else {
                return Outcome::Rejected;
            };
            row.push(json!(value));
        }
        let ecn = re!(r"ecn packets sent/acked/marked/lost: (\d+)/(\d+)/(\d+)/(\d+)").captures(x);
        for i in 1..=4 {
            row.push(json!(ecn.as_ref().and_then(|c| c[i].parse::<u64>().ok())))
        }
        let up = re!(r"estimated upload: (\d+)Bps")
            .captures(x)
            .and_then(|c| c[1].parse::<u64>().ok());
        let down = re!(r"estimated download: (\d+)Bps")
            .captures(x)
            .and_then(|c| c[1].parse::<u64>().ok());
        let next = self.processes.len() + 1;
        let id = self.processes.entry(p.to_owned()).or_insert(next);
        row.extend([
            json!(up),
            json!(down),
            json!(format!("A{id:03}")),
            json!(up.map(|v| v as f64 * 8e-6)),
            json!(down.map(|v| v as f64 * 8e-6)),
        ]);
        push(d, "flow", Value::Array(row));
        Outcome::Accepted
    }
    pub fn consume(&mut self, d: &mut Value, e: &LogEntry<'_, '_>, t: i64) {
        let k = e.category.unwrap_or("");
        let p = e.process.unwrap_or("").rsplit('/').next().unwrap_or("");
        if !matches!(
            k,
            "connection" | "resolver" | "netepochs" | "flow-scrutiny" | "rnf" | "usabilityMonitor"
        ) && !matches!(p, "CommCenter" | "apsd" | "WirelessRadioManagerd")
            && !e.raw_message().contains("pendingPowerLogReport")
        {
            return;
        }
        let msg = e.message();
        let m = msg.as_str();
        if let Some(result) = failures::consume(d, t, e.subsystem, k, e.raw_message(), m) {
            self.failure_counts.add(result);
        }
        if k == "rnf"
            && let Some(c) = re!(r"Baseband Chipset = (mav\d+)").captures(m)
        {
            d["info"]["平台"] = json!(&c[1])
        }
        if k=="usabilityMonitor" && let Some(c)=re!(r"slotID=CTSubscriptionSlot(One|Two), \[userDataPreferred=([01]), userDefaultVoice=([01])").captures(m){let id=if &c[1]=="One"{1}else{2};if &c[2]=="1"{d["info"]["dataSim"]=json!(id)}if &c[3]=="1"{d["info"]["voiceSim"]=json!(id)}}
        if k == "connection" || k == "resolver" {
            if k == "connection"
                && (m.contains("Connected Path:") || e.raw_message().contains("Connected Path:"))
            {
                let result = self.connection(d, t, p, m);
                self.connections.add(result);
            }
            if !m.contains("pdp_ip") {
                return;
            }
            let mut mask = 0;
            if k == "resolver" && m.contains("-byte query") && m.contains("Sent ") {
                mask |= 1
            }
            if k == "resolver" && m.contains("Received acceptable") {
                mask |= 2;
                if m.contains("Response Code: No Error") {
                    mask |= 4
                } else if m.contains("Response Code: NX Domain") {
                    mask |= 8
                } else if m.contains("Response Code: Not Implemented") {
                    mask |= 16
                }
            }
            if k == "connection" && m.contains("unsatisfied") {
                mask |= if m.contains("is prohibited by parameters") {
                    32
                } else {
                    64
                }
            }
            if m.contains("Operation timed out") {
                mask |= 128
            }
            if mask > 0 {
                push(d, "dnsraw", json!([t, mask]))
            }
            return;
        }
        if p == "apsd" && m.contains("tcp_info[pdp_ip") {
            let mut v = vec![json!(t)];
            let fields = re!(r"(\w+)=(\d+)")
                .captures_iter(m)
                .map(|c| (c[1].to_owned(), c[2].parse::<u64>().ok()))
                .collect::<HashMap<_, _>>();
            for field in "srtt rtt rttvar bw cwnd snd_wnd rto unacked tx rx retx".split_whitespace()
            {
                v.push(json!(fields.get(field)))
            }
            push(d, "ap", Value::Array(v));
            return;
        }
        if k == "Public" && p == "WirelessRadioManagerd" && m.starts_with("handleNetworkConfig:") {
            if m.contains("index(0)") {
                self.uplinks.clear()
            }
            if m.contains(":uplink)") {
                self.uplinks
                    .push(m.split("centerFreq").nth(1).unwrap_or("").to_owned())
            }
            if let Some(c) = re!(r"total valid entries\s*=\s*(\d+)").captures(m) {
                let repeat = if self.uplinks.len() < 2 {
                    "—"
                } else if self.uplinks.windows(2).all(|v| v[0] == v[1]) {
                    "相同"
                } else {
                    "不同"
                };
                push(
                    d,
                    "batches",
                    json!([t, c[1].parse::<i32>().ok(), self.uplinks.len(), repeat]),
                );
                self.uplinks.clear()
            }
            return;
        }
        if k == "netepochs" {
            if m.starts_with("Fetching L2 metrics for type: 5") && m.contains("pdp_ip") {
                let mut row = vec![json!(t)];
                let fields = re!(r"(\w+) = (\d+);")
                    .captures_iter(m)
                    .map(|c| (c[1].to_owned(), c[2].parse::<u64>().ok()))
                    .collect::<HashMap<_, _>>();
                for field in "LinkQualityMetric rxBytes txBytes rxPackets txPackets threshold CellConfigInactiveTime".split_whitespace(){row.push(json!(fields.get(field)))}
                push(d, "l2", Value::Array(row))
            }
            if m.starts_with("eLQM: Updated cell states")
                && let Some(c) = re!(r"LQM = (\d+), RRC = (\d+), INTF = (\d+)").captures(m)
            {
                event(
                    d,
                    t,
                    "蜂窝状态",
                    "",
                    format!("LQM={}, RRC={}, INTF={}", &c[1], &c[2], &c[3]),
                    "symptomsd netepochs eLQM",
                )
            }
            if m.contains("interface-type 5")
                && let Some(c) =
                    re!(r"Realtime LQM changed: new-lqm (\d+) old-lqm (\d+)").captures(m)
            {
                event(
                    d,
                    t,
                    "链路评分变化",
                    "",
                    format!("{} → {}", &c[2], &c[1]),
                    "symptomsd netepochs iftype 5",
                )
            }
            if m.starts_with("eLQM: RegistrationDataStatus notification:")
                && m.contains("TypeInternet")
            {
                let val = |s: &str| {
                    m.split_once(s)
                        .and_then(|x| x.1.split(';').next())
                        .unwrap_or("—")
                };
                let rat = val("RadioAccessTechnology = kCTRegistrationRadioAccessTechnology");
                let detail = format!(
                    "指示={}, 活跃={}, 附着={}, 挂起={}",
                    val("DataIndicator = kCTRegistrationDataIndicator"),
                    val("DataActive = "),
                    val("DataAttached = "),
                    val("DataContextSuspended = ")
                );
                if !detail.contains(['<', '>']) && rat.len() < 12 {
                    event(
                        d,
                        t,
                        "互联网数据状态",
                        rat,
                        detail,
                        "symptomsd netepochs Internet",
                    )
                }
            }
            return;
        }
        if m.contains("pendingPowerLogReport") && m.contains("HighThroughputStartReason") {
            let v = |field: &str| {
                m.split_once(field)?
                    .1
                    .trim_start_matches([' ', '=', ':', '\"'])
                    .split(|c: char| !c.is_ascii_digit() && c != '.')
                    .next()?
                    .parse::<f64>()
                    .ok()
            };
            let reason = v("HighThroughputStartReason").map(|v| v as i64);
            let label = match reason {
                Some(1) => "LargeTransfer",
                Some(4) => "HighIntefaceUse",
                _ => "未知",
            };
            let duration = v("HighThroughputDuration").or_else(|| v("Duration"));
            push(
                d,
                "advice",
                json!([
                    t,
                    if m.contains("intermediate") {
                        "intermediate"
                    } else {
                        "final"
                    },
                    reason,
                    label,
                    duration,
                    v("HighThroughputLinkRxTputAfterStart"),
                    v("HighThroughputLinkTxTputAfterStart")
                ]),
            );
            return;
        }
        if p != "CommCenter" {
            return;
        }
        if k.starts_with("cb.client.")
            && let Some(c) = re!(r"com\.apple\.([\w]+_[a-z]{2}) : ([\d.]+)").captures(m)
        {
            d["info"]["bundle"] = json!(format!("{} {}", &c[1], &c[2]))
        }
        let qmi_driver_suffix = k.strip_prefix("DATA.QMIDriver.");
        if (k == "DATA.QMIDriver" || qmi_driver_suffix.is_some())
            && let Some(c) = re!(r"service option mask: .*?\((0x[\da-fA-F]+)\), data bearer info: (\w+)/([\w,]*) \((\d+)\)/(true|false)").captures(m)
        {
            let sim = qmi_driver_suffix.and_then(subscription_suffix);
            push(d, "so", json!([t, sim, &c[1], c[4].parse::<u64>().ok(), &c[2], &c[3], &c[5], e.time / 1e6]));
        }
        let signal_category = k == "sig" || k.starts_with("sig.");
        if signal_category
            && let Some(c) = re!(r"Handling RAT changed from kRat(\w+) to kRat(\w+)").captures(m)
            && c[1] != c[2]
        {
            push(
                d,
                "changes",
                json!([t, &c[1], &c[2], signal_subscription(k)]),
            );
            event(d, t, "制式切换", &c[2], format!("{} → {}", &c[1], &c[2]), k)
        }
        if signal_category
            && let Some(c) = re!(r"[Bb]ars changed! old bars (\d+), new bars (\d+)").captures(m)
        {
            event(
                d,
                t,
                "信号等级变化",
                if k == "sig.nr" || k.starts_with("sig.nr.") {
                    "NR"
                } else {
                    "LTE"
                },
                format!("{} → {}", &c[1], &c[2]),
                k,
            )
        }
        if k.starts_with("5wi.sd.")
            && let Some(c) = re!(r"RFBand: Type = (FDD|TDD), DataMode: k(\w+)").captures(m)
        {
            event(d, t, "双工模式", &c[2], c[1].to_string(), k)
        }
        if k.starts_with("5wi.ctr.")&&let Some(c)=re!(r"ImsRegistrationState: STATE SNAPSHOT\[kCurrent\]\s+- Registered: k(\w+), Services: ([\w+]+), dataMode: k(\w+)").captures(m){event(d,t,"IMS 注册快照",&c[3],format!("{} {}",&c[1],&c[2]),k)}
        if k.starts_with("call.")
            && let Some(c) = re!(r"voice is registered on (VoNR|VoLTE)").captures(m)
        {
            event(d, t, "语音注册", &c[1][2..], c[1].to_string(), k)
        }
        let model_suffix = k.strip_prefix("cm.mdl.");
        if k == "cm.mdl" || model_suffix.is_some() {
            // An unscoped category can carry consecutive messages for different SIMs.
            if model_suffix.and_then(subscription_suffix).is_some()
                && let Some(c) = re!(
                r"^kCTRegistrationRadioAccessTechnology: kCTRegistrationRadioAccessTechnology(\w+)"
                ).captures(m)
            {
                self.rats.insert(k.to_owned(), c[1].to_owned());
            }
            if let Some(c) = re!(r"^kCTRegistrationGsmCellId: (\d+)").captures(m) {
                let next = self.cells.len() + 1;
                let alias = self.cells.entry(format!("{k}:{}", &c[1])).or_insert(next);
                event(
                    d,
                    t,
                    "小区注册快照",
                    self.rats.get(k).map_or("", |s| s.as_str()),
                    format!("C{alias:02}"),
                    k,
                )
            }
        }
    }
}

#[cfg(test)]
fn consume_commcenter_test(events: &mut Events, data: &mut Value, category: &str, message: &str) {
    use macos_unifiedlogs::log_entry::{EventType, ItemsData, LogType};
    let entry = LogEntry {
        subsystem: None,
        category: Some(category),
        thread_id: 0,
        pid: 0,
        euid: 0,
        persona_id: None,
        library: None,
        library_uuid: Default::default(),
        activity_id: 0,
        parent_activity_id: None,
        time: 100_125_000.,
        event_type: EventType::Simpledump,
        log_type: LogType::Default,
        process: Some("/usr/sbin/CommCenter"),
        process_uuid: Default::default(),
        format_string: Some(message),
        boot_uuid: Default::default(),
        timezone_name: "UTC",
        evidence: Default::default(),
        message_flags: Vec::new(),
        items: ItemsData::Simpledump {
            subsystem: "",
            message,
        },
        signpost_id: 0,
        signpost_name: 0,
        resolved_message: Default::default(),
        format_string_error: None,
        format_string_error_text: Default::default(),
    };
    events.consume(data, &entry, 100);
}

#[test]
fn signal_notices_keep_unscoped_rows_without_treating_the_last_component_as_a_sim() {
    let mut events = Events::default();
    let mut data = json!({});
    for (i, (category, sim)) in [
        ("sig.1", Some(1)),
        ("sig.nr.2", Some(2)),
        ("sig.mav150.4", Some(4)),
        ("sig.qmi.0", Some(0)),
        ("sig", None),
        ("sig.nr", None),
        ("sig.nr.2.1", None),
        ("sig.mav150.4.2", None),
        ("sig.mav.4", None),
        ("sig.unknown.2", None),
        ("sig.+2", None),
        ("sig.4294967296", None),
        ("sig.2\n", None),
    ]
    .into_iter()
    .enumerate()
    {
        consume_commcenter_test(
            &mut events,
            &mut data,
            category,
            "Handling RAT changed from kRatLTE to kRatNR",
        );
        assert_eq!(data["changes"][i], json!([100, "LTE", "NR", sim]));
        assert_eq!(
            data["event"][i],
            json!([100, "制式切换", "NR", "LTE → NR", category])
        );
    }
}

#[test]
fn service_options_keep_payload_even_when_subscriptions_are_unresolved() {
    let mut events = Events::default();
    let mut data = json!({});
    for (i, (category, sim)) in [
        ("DATA.QMIDriver.1", Some(1)),
        ("DATA.QMIDriver.2", Some(2)),
        ("DATA.QMIDriver", None),
        ("DATA.QMIDriver.2.1", None),
        ("DATA.QMIDriver.unknown.2", None),
        ("DATA.QMIDriver.+2", None),
    ]
    .into_iter()
    .enumerate()
    {
        consume_commcenter_test(
            &mut events,
            &mut data,
            category,
            "service option mask: test (0x10), data bearer info: kNR/TDD,SA (38)/true",
        );
        assert_eq!(
            data["so"][i],
            json!([100, sim, "0x10", 38, "kNR", "TDD,SA", "true", 100.125])
        );
    }
}

#[test]
fn cell_registration_rat_context_is_scoped_to_a_verified_subscription() {
    let mut events = Events::default();
    let mut data = json!({});
    for (category, rat) in [
        ("cm.mdl.1", "LTE"),
        ("cm.mdl.2", "NR"),
        ("cm.mdl.2.1", "LTE"),
    ] {
        let message = format!(
            "kCTRegistrationRadioAccessTechnology: kCTRegistrationRadioAccessTechnology{rat}"
        );
        consume_commcenter_test(&mut events, &mut data, category, &message);
    }
    for (i, (category, rat)) in [("cm.mdl.2", "NR"), ("cm.mdl.2.1", ""), ("cm.mdl.1", "LTE")]
        .into_iter()
        .enumerate()
    {
        consume_commcenter_test(
            &mut events,
            &mut data,
            category,
            "kCTRegistrationGsmCellId: 12345",
        );
        assert_eq!(
            data["event"][i],
            json!([100, "小区注册快照", rat, format!("C{:02}", i + 1), category])
        );
    }
}

#[test]
fn connection_messages_distinguish_excluded_paths_and_malformed_cellular_metrics() {
    let mut events = Events::default();
    let mut data = json!({});
    let sample = "Connected Path: interface: pdp_ip0[LTE], uses cell, bytes in/out: 1/2, packets in/out: 3/4, rtt: 0.02s, retransmitted bytes: 5, out-of-order bytes: 6";
    for message in [
        sample,
        &sample.replace("0.02s", "0..02s"),
        "Connected Path: interface: en0[Wi-Fi]",
        "Connected Path: <private>",
        "Connected Path: interface: pdp_ip0[LTE], uses cell, bytes in/out: <private>",
    ] {
        let outcome = events.connection(&mut data, 100, "private_process", message);
        events.connections.add(outcome);
    }
    let stats = &events.connections;
    assert_eq!(
        (stats.seen(), stats.accepted, stats.rejected, stats.skipped),
        (5, 1, 2, 2)
    );
    assert_eq!(data["flow"].as_array().unwrap().len(), 1);
    assert!(!data.to_string().contains("private_process"));
}
