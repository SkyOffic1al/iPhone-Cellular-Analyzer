use crate::{
    events::subscription_suffix,
    quality::{Counts, Outcome, Quality, Source, Status},
};
use base64::{Engine, engine::general_purpose::STANDARD};
use macos_unifiedlogs::{
    HashMap,
    cache::{StringCatalog, StringStorage},
    chunk::ChunksReader,
    chunks::ChunkTag,
    chunks_reader::RawChunksReader,
    filesystem::LogarchiveProvider,
    header::RawHeaderChunk,
    log_entry::LogEntry,
    timesync::{RawTimesyncBoot, TimestampResolver, parse_timesync_file},
    tracev3::{OversizeCache, visit_tracev3},
    traits::{FileProvider, SourceFile},
};
use regex::Regex;
use serde_json::{Value, json};
use std::{cmp::Ordering, path::Path, rc::Rc};

#[path = "radio_history.rs"]
mod radio_history;

const LOGS: Source = Source::new("unified_logs", "统一日志", "个文件");
const TIMESYNC: Source = Source::new("unified_timesync", "统一日志校时", "个文件");
const QMI: Source = Source::new("unified_qmi", "QMI 信号", "条消息");
const REPORTING: Source = Source::new("unified_reporting", "信号上报开关", "条消息");
const EXTRA_SIGNAL: Source = Source::new("unified_extra_signal", "未标订阅 NR 补充点", "条消息");
const SPEED: Source = Source::new("unified_throughput", "接口采样吞吐", "条消息");
const CONNECTION: Source = Source::new("unified_connection", "蜂窝连接", "条消息");
const FAILURES: Source = Source::new("unified_failures", "蜂窝路径与连接异常通知", "条消息");
const SNAP: Source = Source::new("unified_cell_snapshot", "服务小区快照", "条消息");
const PCC: Source = Source::new("unified_pcc", "主载波配置", "条消息");
const UP: Source = Source::new("unified_bandwidth_evaluation", "带宽估算", "条消息");
const SETTING: Source = Source::new("unified_bandwidth_setting", "带宽设置", "条消息");

enum Coverage {
    Unavailable(Status, &'static str),
    Observed { incomplete: bool },
}

fn timesync(provider: &LogarchiveProvider, quality: &mut Quality) -> (TimestampResolver, bool) {
    let mut counts = Counts::default();
    let mut merged = HashMap::default();
    for source in provider.timesync_files() {
        let Ok(bytes) = source.read() else {
            counts.add(Outcome::Rejected);
            continue;
        };
        let Ok((_, parsed)) = parse_timesync_file(&bytes) else {
            counts.add(Outcome::Rejected);
            continue;
        };
        counts.add(if parsed.values().any(|boot| !boot.records.is_empty()) {
            Outcome::Accepted
        } else {
            Outcome::Skipped
        });
        for (uuid, mut boot) in parsed {
            match merged.entry(uuid) {
                std::collections::hash_map::Entry::Occupied(mut entry) => {
                    let existing: &mut RawTimesyncBoot = entry.get_mut();
                    existing.records.append(&mut boot.records);
                }
                std::collections::hash_map::Entry::Vacant(entry) => {
                    entry.insert(boot);
                }
            }
        }
    }
    if counts.seen() == 0 {
        quality.availability(
            TIMESYNC,
            Status::Missing,
            "未找到校时文件；日志时间可能未解析",
        );
    } else {
        quality.measured(
            TIMESYNC,
            &counts,
            "统计校时文件；无时间同步记录而排除，校时覆盖范围因日志而异",
            "无校时文件",
        );
    }
    (TimestampResolver::new(merged), counts.accepted > 0)
}

fn visit(
    path: &Path,
    present: bool,
    quality: &mut Quality,
    mut callback: impl FnMut(&LogEntry<'_, '_>),
) -> Coverage {
    if !present {
        let note = "未找到统一日志归档";
        quality.availability(LOGS, Status::Missing, note);
        quality.availability(TIMESYNC, Status::Missing, note);
        return Coverage::Unavailable(Status::Missing, note);
    }

    // File traversal adapted from macos-unifiedlogs 0.8.0 (Apache-2.0).
    // Copyright 2022 Mandiant, Inc. All Rights Reserved.
    // See ../licenses/macos-unifiedlogs-0.8.0.txt. This version reports read and
    // framing failures at the source-file boundary instead of skipping them.
    let provider = LogarchiveProvider::new(path);
    let cache = OversizeCache::with_provider(&provider);
    let (resolver, have_clock) = timesync(&provider, quality);
    let storage = StringStorage::new(&provider);
    let strings = StringCatalog::new(&storage);
    let mut files = Counts::default();
    let mut unreadable = 0;
    let mut bad_frame = 0;
    let mut blank = 0;
    let mut no_entries = 0;
    let mut header_only = 0;
    let mut messages = 0u64;
    while let Some(source) = cache.next_file() {
        let Ok(data) = source.read() else {
            unreadable += 1;
            files.add(Outcome::Rejected);
            continue;
        };
        if data.is_empty() {
            blank += 1;
            files.add(Outcome::Skipped);
            continue;
        }
        // Check the outer framing without a second decompression pass. The
        // dependency doesn't expose errors for individual internal messages.
        let has_contents = trace_framing(&data);
        let before = messages;
        let _ = visit_tracev3(
            &data,
            &resolver,
            &strings,
            &cache,
            Rc::new(source.source_path().into()),
            |entry| {
                messages += 1;
                callback(entry);
            },
        );
        if has_contents.is_none()
            || (has_contents == Some(true)
                && before == messages
                && ChunksReader::new(&data).visit(|_| ()).is_err())
        {
            bad_frame += 1;
            files.add(Outcome::Rejected);
        } else if before == messages {
            if has_contents == Some(false) {
                header_only += 1;
                files.add(Outcome::Skipped);
            } else {
                no_entries += 1;
            }
        } else {
            files.add(Outcome::Accepted);
        }
    }
    let seen = files.seen() + no_entries;
    if seen == 0 {
        let note = "统一日志归档存在，但未找到支持的 tracev3 文件";
        quality.availability(LOGS, Status::Missing, note);
        return Coverage::Unavailable(Status::Missing, note);
    }
    let scope = format!(
        "统计 tracev3 文件；不可读 {unreadable}，结构异常 {bad_frame}，空文件或仅有文件头 {}，无解码消息且原因未知 {no_entries}；文件内未解码消息数未知",
        blank + header_only,
    );
    let incomplete = files.rejected > 0 || no_entries > 0;
    let status = match (messages, incomplete, have_clock) {
        (0, true, _) if files.rejected > 0 => Status::Error,
        (0, true, _) => Status::Unsupported,
        (0, false, _) => Status::Empty,
        (_, true, _) | (_, _, false) => Status::Partial,
        _ => Status::Ok,
    };
    if no_entries > 0 {
        quality.push(
            LOGS,
            status,
            [Some(seen), Some(files.accepted), None, None],
            &scope,
        );
    } else {
        quality.observed(LOGS, status, &files, &scope);
    }
    if messages == 0 && incomplete {
        Coverage::Unavailable(status, "未读出统一日志消息，匹配数未知")
    } else {
        Coverage::Observed { incomplete }
    }
}

fn trace_framing(data: &[u8]) -> Option<bool> {
    let mut chunks = RawChunksReader::new(data);
    let first = chunks.next()?.ok()?;
    if first.preamble.tag != ChunkTag::Header || RawHeaderChunk::parse(first.data).is_err() {
        return None;
    }
    let mut has_contents = false;
    for chunk in chunks {
        chunk.ok()?;
        has_contents = true;
    }
    Some(has_contents)
}

fn finish(
    quality: &mut Quality,
    coverage: &Coverage,
    source: Source,
    counts: &Counts,
    scope: &str,
) {
    match coverage {
        Coverage::Unavailable(status, note) => quality.availability(source, *status, note),
        Coverage::Observed { incomplete: false } => {
            quality.measured(source, counts, scope, "无匹配消息")
        }
        Coverage::Observed { incomplete: true } => quality.observed(
            source,
            Status::Partial,
            counts,
            &format!("{scope}；仅统计已解码的消息"),
        ),
    }
}

fn short(b: &[u8]) -> Option<i16> {
    let n = i16::from_le_bytes([b[0], b[1]]);
    (n != i16::MIN).then_some(n)
}
fn qmi_payload(b: &[u8]) -> Option<&[u8]> {
    if b.len() < 13
        || b[0] != 1
        || b[4] != 3
        || b[9..11] != [81, 0]
        || u16::from_le_bytes([b[11], b[12]]) as usize != b.len() - 13
    {
        return None;
    }
    Some(&b[13..])
}

fn qmi(b: &[u8], t: i64, sim: u32) -> Option<Vec<Value>> {
    let mut b = qmi_payload(b)?;
    let mut rows = vec![];
    let mut nr = None;
    let mut quality = None;
    while !b.is_empty() {
        let h = b.get(..3)?;
        let n = u16::from_le_bytes([h[1], h[2]]) as usize;
        let v = b.get(3..3 + n)?;
        b = &b[3 + n..];
        match (h[0], n) {
            (23, 4) => nr = Some((short(v), short(&v[2..]))),
            (24, 2) => quality = short(v),
            (20, 6) => {
                let p = short(&v[2..]);
                if p.is_some() && !(p == Some(0) && v[1] == 0 && v[0] as i8 == -125) {
                    rows.push(json!([
                        t,
                        sim,
                        "LTE",
                        p,
                        short(&v[4..]).map(|x| x as f64 / 10.),
                        v[1] as i8,
                        v[0] as i8
                    ]))
                }
            }
            _ => {}
        }
    }
    if let Some((Some(p), s)) = nr {
        rows.push(json!([
            t,
            sim,
            "NR",
            p,
            s.map(|x| x as f64 / 10.),
            quality,
            null
        ]))
    }
    Some(rows)
}
fn has_marker(raw: &str, rendered: &str, marker: &str) -> bool {
    raw.contains(marker) || rendered.contains(marker)
}

fn signal_message(
    nas: &Regex,
    template: &str,
    msg: &str,
    t: i64,
    data: &mut Vec<Value>,
) -> Option<Outcome> {
    if let Some(c) = nas.captures(msg) {
        let decoded = STANDARD
            .decode(&c[2])
            .ok()
            .zip(c[1].parse().ok())
            .and_then(|(bytes, sim)| qmi(&bytes, t, sim));
        Some(match decoded {
            Some(rows) if rows.is_empty() => Outcome::Skipped,
            Some(rows) => {
                data.extend(rows);
                Outcome::Accepted
            }
            None => Outcome::Rejected,
        })
    } else if msg.contains(radio_history::UNLABELLED_MARKER) {
        // A parallel, unlabelled stream is outside the per-SIM signal series.
        Some(Outcome::Skipped)
    } else {
        // The NAS request and response can have the same message ID. Neither
        // is a signal indication, so don't include them in this denominator.
        has_marker(template, msg, "Svc=0x03(NAS) Ind MsgId=0x0051").then_some(Outcome::Rejected)
    }
}

const NAS_PATTERN: &str = r"Svc=0x03\(NAS\) Ind MsgId=0x0051 Sim=(\d+) Bin=\[([A-Za-z0-9+/=]+)\]";

#[derive(Clone, Copy, PartialEq, Eq)]
struct CellFields {
    nr: bool,
    band: i64,
    pid: i64,
    bandwidth: i64,
    pmax: i64,
}

struct CellSample {
    time: f64,
    sim: Option<u32>,
    fields: CellFields,
    row: usize,
}

fn dictionary_sample(samples: &[CellSample], time: f64, fields: CellFields) -> Option<&CellSample> {
    const WINDOW_NS: f64 = 150_000_000.;
    let first = samples.partition_point(|sample| time - sample.time > WINDOW_NS);
    let mut matches = samples[first..]
        .iter()
        .take_while(|sample| sample.time - time <= WINDOW_NS)
        .filter(|sample| sample.fields == fields);
    let mut nearest = matches.next()?;
    let sim = nearest.sim?;
    let mut tied = false;
    for sample in matches {
        // The dictionary is independent: even a farther match can belong to another SIM.
        if sample.sim != Some(sim) {
            return None;
        }
        match (sample.time - time)
            .abs()
            .total_cmp(&(nearest.time - time).abs())
        {
            Ordering::Less => {
                nearest = sample;
                tied = false;
            }
            Ordering::Equal => tied = true,
            Ordering::Greater => {}
        }
    }
    (!tied).then_some(nearest)
}

fn apply_cell_dictionary(
    rows: &mut [Value],
    samples: &mut [CellSample],
    checks: Vec<(f64, CellFields)>,
) {
    samples.sort_unstable_by(|a, b| a.time.total_cmp(&b.time));
    let mut nearest = vec![None::<(f64, bool)>; rows.len()];
    for (time, fields) in checks {
        if let Some(sample) = dictionary_sample(samples, time, fields) {
            let best = &mut nearest[sample.row];
            match best {
                None => *best = Some((time, false)),
                Some((previous, tied)) => match (time - sample.time)
                    .abs()
                    .total_cmp(&(*previous - sample.time).abs())
                {
                    Ordering::Less => *best = Some((time, false)),
                    Ordering::Equal => *tied = true,
                    Ordering::Greater => {}
                },
            }
        }
    }
    for sample in samples {
        if let Some((time, false)) = nearest[sample.row] {
            // Compare in the source clock above; preserve the report's existing µs rounding.
            rows[sample.row][14] =
                json!(((time / 1e6 - sample.time / 1e6) * 1000.).round() / 1000.);
        }
    }
}

pub fn read(
    path: &Path,
    present: bool,
    d: &mut Value,
    quality: &mut Quality,
) -> anyhow::Result<()> {
    let nas = Regex::new(NAS_PATTERN)?;
    let pcc = Regex::new(
        r"(\w+) Network Config PCC .*UL\(freq=([\d.]+) bw=([\d.]+|nan)\) DL\(freq=([\d.]+), bw=([\d.]+)\)",
    )?;
    let speed = Regex::new(
        r"Cell  PhysicalInterfaceSampler new entry IfSample from (.+?) interval ([\d.]+) rx-bytes (\d+) tx-bytes (\d+) rx-tput ([\d.]+) Mbps tx-tput ([\d.]+) Mbps",
    )?;
    let mut cells = std::collections::HashMap::new();
    let mut unscoped_cells = std::collections::HashMap::new();
    let mut triggers = std::collections::HashMap::new();
    let mut samples = Vec::new();
    let mut checks = Vec::new();
    let dict = Regex::new(
        r"Technology(NR|LTE),.*?band: (\d+), PID: (\d+),.*?bandwidth: (\d+),.*?PMax: (\d+),",
    )?;
    let up = Regex::new(
        r"^Evaluated interface bandwidth: .*ul: (\d+) Kbps, dl: (\d+) Kbps, rat: (\w+)",
    )?;
    let setting = Regex::new(
        r"Setting interface bandwidth for 'pdp_ip\d+': uplink: (\d+) bps, downlink: (\d+) bps, rat: (\w+)",
    )?;
    let mut events = crate::events::Events::default();
    let mut qmi_stats = Counts::default();
    let mut reporting_stats = Counts::default();
    let mut extra_signal = radio_history::ExtraSignal::default();
    d["reporting"] = json!([]);
    d["failures"] = json!([]);
    let mut speed_stats = Counts::default();
    let mut snap_stats = Counts::default();
    let mut pcc_stats = Counts::default();
    let mut up_stats = Counts::default();
    let mut setting_stats = Counts::default();
    let mut unlabelled_qmi = 0;
    let coverage = visit(path, present, quality, |e| {
        let t = (e.time / 1e6) as i64;
        events.consume(d, e, t);
        match e.category.unwrap_or("") {
            "netepochs" if e.raw_message().contains("Finding RAT and cell id") => {
                if e.time.is_finite()
                    && let Some(c) = dict.captures(&e.message())
                {
                    let val = |i: usize| c[i].parse::<i64>().ok();
                    if let (Some(band), Some(pid), Some(bandwidth), Some(pmax)) =
                        (val(2), val(3), val(4), val(5))
                    {
                        checks.push((
                            e.time,
                            CellFields {
                                nr: &c[1] == "NR",
                                band,
                                pid,
                                bandwidth,
                                pmax,
                            },
                        ));
                    }
                }
            }
            k if k.starts_with("cm.")
                && e.raw_message().contains("Received cell info update for") =>
            {
                if k.strip_prefix("cm.")
                    .and_then(subscription_suffix)
                    .is_some()
                    && let Some(trigger) = e.message().split_whitespace().last().filter(|x| {
                        x.starts_with('k') && x.bytes().all(|v| v.is_ascii_alphanumeric())
                    })
                {
                    triggers.insert(k.to_owned(), trigger.to_owned());
                }
            }
            "NAS.qmux" => {
                let msg = e.message();
                if let Some(outcome) = signal_message(
                    &nas,
                    e.raw_message(),
                    &msg,
                    t,
                    d["signal"].as_array_mut().unwrap(),
                ) {
                    if matches!(outcome, Outcome::Skipped)
                        && msg.contains(radio_history::UNLABELLED_MARKER)
                    {
                        unlabelled_qmi += 1;
                        extra_signal.unlabelled(e.time, &msg);
                    } else if matches!(outcome, Outcome::Accepted) {
                        extra_signal.explicit(e.time);
                    }
                    qmi_stats.add(outcome);
                }
            }
            k if k.starts_with("sig.qmi.")
                && e.process.and_then(|path| path.rsplit('/').next()) == Some("CommCenter") =>
            {
                if let Some(result) =
                    radio_history::reporting(k, e.raw_message(), &e.message(), e.time)
                {
                    match result {
                        Ok(row) => {
                            reporting_stats.add(Outcome::Accepted);
                            crate::push(d, "reporting", row);
                        }
                        Err(()) => reporting_stats.add(Outcome::Rejected),
                    }
                }
            }
            "flow-scrutiny" => {
                let msg = e.message();
                if let Some(c) = speed.captures(&msg)
                    && let Ok(time) =
                        chrono::DateTime::parse_from_str(&c[1], "%Y-%m-%d %H:%M:%S%.f %z")
                {
                    let f = |i: usize| c[i].parse::<f64>().ok();
                    if !(2..=6).all(|i| f(i).is_some_and(f64::is_finite))
                        || !f(2).is_some_and(|s| (s * 1000.).round() >= 1. && s < 8.63e12)
                    {
                        speed_stats.add(Outcome::Rejected);
                        return;
                    }
                    speed_stats.add(Outcome::Accepted);
                    d["speed"].as_array_mut().unwrap().push(json!([
                        time.timestamp_millis(),
                        f(2),
                        f(3),
                        f(4),
                        f(5),
                        f(6)
                    ]));
                } else if has_marker(
                    e.raw_message(),
                    &msg,
                    "Cell  PhysicalInterfaceSampler new entry IfSample",
                ) {
                    speed_stats.add(Outcome::Rejected);
                }
            }
            k if (k == "cm" || k.starts_with("cm."))
                && e.raw_message().starts_with("Index: %d, MCC:")
                && e.raw_message().contains("Band info:") =>
            {
                use macos_unifiedlogs::chunks::firehose::item::{RawItemValue, parse_items_data};
                // The registration model logs cell details too. Keep that source out of
                // the serving-cell series so it cannot compete with the cm.<sim> records.
                if k == "cm.mdl" || k.starts_with("cm.mdl.") {
                    snap_stats.add(Outcome::Skipped);
                    return;
                }
                let sim = k.strip_prefix("cm.").and_then(subscription_suffix);
                let mut outcome = Outcome::Rejected;
                if e.raw_message().starts_with(
                    "Index: %d, MCC: %03d, MNC: %0.*d, Band info: %u, Area code: %d, Cell ID:",
                ) && e.raw_message().contains("EARFCN: %d, PID: %u")
                    && let macos_unifiedlogs::log_entry::ItemsData::Regular { data, flags, .. } =
                        e.items()
                    && let Ok((_, v)) = parse_items_data(data, *flags)
                {
                    let f = |i: usize| match v.items.get(i)?.value {
                        RawItemValue::I64(x) => Some(x),
                        _ => None,
                    };
                    if let (
                        Some(mcc),
                        Some(w @ 2..=3),
                        Some(mnc),
                        Some(band),
                        Some(ch),
                        Some(pid),
                    ) = (f(1), f(2), f(3), f(4), f(7), f(8))
                    {
                        outcome = Outcome::Accepted;
                        let nr = e.raw_message().contains("SCS: %u, GSCN:");
                        let plmn = format!("{mcc:03}-{mnc:0width$}", width = w as usize);
                        let (aliases, prefix) = if sim.is_some() {
                            (&mut cells, 'X')
                        } else {
                            (&mut unscoped_cells, 'U')
                        };
                        let next = aliases.len() + 1;
                        let id = aliases
                            .entry((plmn.clone(), nr, band, f(5), ch, pid))
                            .or_insert(next);
                        let rows = d["snap"].as_array_mut().unwrap();
                        if e.time.is_finite()
                            && let (Some(bandwidth), Some(pmax)) = (f(11), f(16))
                        {
                            samples.push(CellSample {
                                time: e.time,
                                sim,
                                fields: CellFields {
                                    nr,
                                    band,
                                    pid,
                                    bandwidth,
                                    pmax,
                                },
                                row: rows.len(),
                            });
                        }
                        rows.push(json!([
                            t,
                            sim,
                            format!("{prefix}{id:02}"),
                            if nr { "NR" } else { "LTE" },
                            band,
                            ch,
                            f(11),
                            if nr { f(12) } else { None },
                            if nr { f(13) } else { None },
                            plmn,
                            if nr { f(14) } else { None },
                            f(16),
                            e.time / 1e6,
                            triggers.remove(k),
                            null
                        ]));
                    }
                }
                snap_stats.add(outcome);
            }
            k if k.starts_with("sdmc.") || k == "sfw.nw.cfg" => {
                let (re, key, div, marker, stats) = if k == "sfw.nw.cfg" {
                    (
                        &setting,
                        "setting",
                        1e6,
                        "Setting interface bandwidth for 'pdp_ip",
                        &mut setting_stats,
                    )
                } else {
                    (
                        &up,
                        "up",
                        1000.,
                        "Evaluated interface bandwidth:",
                        &mut up_stats,
                    )
                };
                let msg = e.message();
                if let Some(c) = re.captures(&msg)
                    && let (Ok(a), Ok(b)) = (c[1].parse::<u64>(), c[2].parse::<u64>())
                {
                    stats.add(Outcome::Accepted);
                    d[key].as_array_mut().unwrap().push(json!([
                        t,
                        &c[3],
                        a,
                        b,
                        a as f64 / div,
                        b as f64 / div
                    ]));
                } else if has_marker(e.raw_message(), &msg, marker) {
                    stats.add(Outcome::Rejected);
                }
            }
            "Public" if e.process.unwrap_or("").ends_with("WirelessRadioManagerd") => {
                let msg = e.message();
                if let Some(c) = pcc.captures(&msg) {
                    let f = |i: usize| {
                        c[i].parse::<f64>()
                            .ok()
                            .filter(|x| *x > 0. && x.is_finite())
                    };
                    if f(4).is_none() || f(5).is_none() {
                        pcc_stats.add(Outcome::Rejected);
                        return;
                    }
                    pcc_stats.add(Outcome::Accepted);
                    d["pcc"].as_array_mut().unwrap().push(json!([
                        t,
                        &c[1],
                        f(2),
                        f(3),
                        f(4),
                        f(5)
                    ]));
                } else if has_marker(e.raw_message(), &msg, "Network Config PCC") {
                    pcc_stats.add(Outcome::Rejected);
                }
            }
            _ => {}
        }
    });
    let qmi_note = format!(
        "每条 NAS 指示计一次；排除未标订阅 {unlabelled_qmi} 条、无有效信号 {} 条",
        qmi_stats.skipped - unlabelled_qmi
    );
    let (extra, extra_stats) = extra_signal.finish();
    d["extraSignal"] = json!(extra);
    d["reporting"]
        .as_array_mut()
        .unwrap()
        .sort_by(|a, b| a[3].as_f64().unwrap().total_cmp(&b[3].as_f64().unwrap()));
    for (source, counts, scope) in [
        (QMI, &qmi_stats, qmi_note.as_str()),
        (
            REPORTING,
            &reporting_stats,
            "逐条统计 CommCenter 的信号上报启动／停止消息；须有明确数字订阅，首次通知之前的状态未知",
        ),
        (
            EXTRA_SIGNAL,
            &extra_stats,
            "统计未标订阅的 NAS 指示；仅保留三项指标有效且距所有明确订阅有效点超过 2.1 秒的 NR 点；无参照、过近、同毫秒重复或冲突按规则排除",
        ),
        (
            SPEED,
            &speed_stats,
            "统计蜂窝接口采样消息；检查时间与吞吐字段",
        ),
        (
            CONNECTION,
            &events.connections,
            "按连接路径摘要计；仅纳入同时明确标注蜂窝接口和 uses cell 的路径",
        ),
        (
            FAILURES,
            &events.failure_counts,
            "按指定格式的蜂窝路径不可用及带错误的断开通知计；排除未标明 uses cell 或原因不在支持范围的记录。重复通知逐条保留，不能用作断网次数",
        ),
        (
            SNAP,
            &snap_stats,
            "检查关键小区字段；排除注册模型消息，保留未标明订阅的服务快照；字典仅用于无歧义对照",
        ),
        (PCC, &pcc_stats, "统计 PCC 配置消息；检查下行频率及带宽"),
        (UP, &up_stats, "统计带宽估算消息；检查上下行数值"),
        (
            SETTING,
            &setting_stats,
            "统计蜂窝接口带宽设置消息；检查上下行数值",
        ),
    ] {
        finish(quality, &coverage, source, counts, scope);
    }
    apply_cell_dictionary(d["snap"].as_array_mut().unwrap(), &mut samples, checks);
    Ok(())
}

#[cfg(test)]
const TEST_CELL: CellFields = CellFields {
    nr: true,
    band: 78,
    pid: 5,
    bandwidth: 100,
    pmax: 23,
};

#[cfg(test)]
fn dictionary_test_delays(
    snapshots: &[(f64, Option<u32>, CellFields)],
    checks: &[f64],
) -> Vec<Value> {
    let mut rows = Vec::new();
    let mut samples = Vec::new();
    for (row, &(ms, sim, fields)) in snapshots.iter().enumerate() {
        rows.push(json!([
            ms as i64,
            sim,
            format!("X{row:02}"),
            "NR",
            fields.band,
            626666,
            fields.bandwidth,
            null,
            null,
            "001-01",
            null,
            fields.pmax,
            ms,
            "kBaseband",
            null
        ]));
        samples.push(CellSample {
            time: ms * 1e6,
            sim,
            fields,
            row,
        });
    }
    let original = rows.clone();
    let checks = checks.iter().map(|&ms| (ms * 1e6, TEST_CELL)).collect();
    apply_cell_dictionary(&mut rows, &mut samples, checks);
    for (before, after) in original.iter().zip(&rows) {
        assert_eq!(
            before.as_array().unwrap()[..14],
            after.as_array().unwrap()[..14]
        );
    }
    rows.into_iter().map(|row| row[14].clone()).collect()
}

#[test]
fn dictionary_uses_all_five_fields_before_distance() {
    let snapshots = [
        (150., Some(1), TEST_CELL),
        (
            300.,
            Some(2),
            CellFields {
                nr: false,
                ..TEST_CELL
            },
        ),
        (
            300.,
            Some(2),
            CellFields {
                band: 77,
                ..TEST_CELL
            },
        ),
        (
            300.,
            Some(2),
            CellFields {
                pid: 6,
                ..TEST_CELL
            },
        ),
        (
            300.,
            Some(2),
            CellFields {
                bandwidth: 80,
                ..TEST_CELL
            },
        ),
        (
            300.,
            Some(2),
            CellFields {
                pmax: 22,
                ..TEST_CELL
            },
        ),
        (450.001, Some(2), TEST_CELL),
    ];
    assert_eq!(
        dictionary_test_delays(&snapshots, &[300.]),
        vec![
            json!(150.0),
            Value::Null,
            Value::Null,
            Value::Null,
            Value::Null,
            Value::Null,
            Value::Null
        ]
    );
}

#[test]
fn dictionary_never_chooses_between_matching_sim_or_unscoped_candidates() {
    for other in [Some(2), None] {
        for time in [1000., 1150.] {
            let snapshots = [(time, other, TEST_CELL), (1000., Some(1), TEST_CELL)];
            assert_eq!(
                dictionary_test_delays(&snapshots, &[1000.]),
                vec![Value::Null; 2]
            );
        }
    }
    assert_eq!(
        dictionary_test_delays(&[(1000., None, TEST_CELL)], &[1000.]),
        vec![Value::Null]
    );
}

#[test]
fn dictionary_rejects_equidistant_and_duplicate_snapshots() {
    for snapshots in [
        [(1000.25, Some(1), TEST_CELL), (999.75, Some(1), TEST_CELL)],
        [(1000., Some(1), TEST_CELL), (1000., Some(1), TEST_CELL)],
    ] {
        assert_eq!(
            dictionary_test_delays(&snapshots, &[1000.]),
            vec![Value::Null; 2]
        );
    }
    let snapshots = [(1050., Some(1), TEST_CELL), (980., Some(1), TEST_CELL)];
    assert_eq!(
        dictionary_test_delays(&snapshots, &[1000.]),
        vec![Value::Null, json!(20.0)]
    );
}

#[test]
fn dictionary_rejects_equidistant_and_duplicate_checks_and_keeps_the_unique_closest() {
    let snapshots = [(1000., Some(1), TEST_CELL)];
    for checks in [[999.75, 1000.25], [1001., 1001.]] {
        assert_eq!(
            dictionary_test_delays(&snapshots, &checks),
            vec![Value::Null]
        );
    }
    for checks in [[999.75, 1000.5], [1000.5, 999.75]] {
        assert_eq!(
            dictionary_test_delays(&snapshots, &checks),
            vec![json!(-0.25)]
        );
    }
}

#[test]
fn invalid_frame() {
    assert!(qmi(&[1; 12], 0, 1).is_none());
    assert_eq!(short(&[0, 128]), None)
}
#[test]
fn signal_keeps_sim_and_excludes_lte_placeholder() {
    let mut frame = vec![1, 0, 0, 128, 3, 1, 4, 0, 0, 81, 0, 21, 0];
    frame.extend([
        23, 4, 0, 156, 255, 0, 128, 24, 2, 0, 246, 255, 20, 6, 0, 131, 0, 0, 0, 0, 0,
    ]);
    frame[1] = (frame.len() - 1) as u8;
    assert_eq!(
        qmi(&frame, 123, 4),
        Some(vec![json!([123, 4, "NR", -100, null, -10, null])])
    );
    frame.pop();
    assert!(qmi(&frame, 123, 4).is_none());
}

#[test]
fn signal_counts_messages_once_and_excludes_requests_and_responses() {
    let nas = Regex::new(NAS_PATTERN).unwrap();
    let mut rows = Vec::new();
    let mut counts = Counts::default();
    let mut frame = vec![1, 0, 0, 128, 3, 1, 4, 0, 0, 81, 0, 16, 0];
    frame.extend([23, 4, 0, 156, 255, 0, 128, 20, 6, 0, 131, 0, 156, 255, 0, 0]);
    let encoded = STANDARD.encode(frame);
    let valid = format!("Svc=0x03(NAS) Ind MsgId=0x0051 Sim=4 Bin=[{encoded}]");
    let unlabelled = format!("{}{encoded}]", radio_history::UNLABELLED_MARKER);
    for msg in [
        valid.as_str(),
        unlabelled.as_str(),
        "Svc=0x03(NAS) Req MsgId=0x0051 Sim=4 Bin=[AAA=]",
        "Svc=0x03(NAS) Resp MsgId=0x0051 Sim=4 Bin=[AAA=]",
        "Svc=0x03(NAS) Ind MsgId=0x0051 Bin=[AAA=]",
        "Svc=0x03(NAS) Ind MsgId=0x0051 Sim=4 Bin=[bad!]",
    ] {
        if let Some(outcome) = signal_message(&nas, "", msg, 123, &mut rows) {
            counts.add(outcome);
        }
    }
    assert_eq!(rows.len(), 2);
    assert_eq!(
        (
            counts.seen(),
            counts.accepted,
            counts.rejected,
            counts.skipped
        ),
        (4, 1, 1, 2)
    );
}
