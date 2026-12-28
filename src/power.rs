use crate::quality::{
    Counts, Outcome, POWERLOG_QUERY_ERROR, POWERLOG_QUERY_INTERRUPTED, Quality, Source, Status,
};
use rusqlite::{Connection, OpenFlags, Row, Statement};
use serde_json::{Value, json};
use std::{
    collections::HashMap,
    hash::RandomState,
    path::{Path, PathBuf},
};

#[path = "power_merge.rs"]
mod merge;
use merge::{Excluded, Merge};

const DB: Source = Source::new("powerlog", "Powerlog 数据库", "个文件");
const CLOCK: Source = Source::new("powerlog_time_offset", "Powerlog 校时记录", "行");
const EVENT: Source = Source::new("awd_event", "AWD 事件载荷", "个槽位");
const PERIODIC: Source = Source::new("awd_periodic", "AWD 周期载荷", "个槽位");
const AWD_RADIO: Source = Source::new("awd_radio", "AWD 蜂窝指标", "个载荷");
const AWD_CARRIER: Source = Source::new("awd_carrier", "AWD 载波指标", "个载荷");
const NODES: &str = "PLAccountingOperator_EventNone_Nodes";

struct Stream {
    source: Source,
    key: &'static str,
    table: &'static str,
    sql: &'static str,
    scope: &'static str,
}

impl Stream {
    const fn new(
        id: &'static str,
        name: &'static str,
        key: &'static str,
        table: &'static str,
        sql: &'static str,
        scope: &'static str,
    ) -> Self {
        Self {
            source: Source::new(id, name, "行"),
            key,
            table,
            sql,
            scope,
        }
    }

    fn dependencies(&self) -> impl Iterator<Item = &str> {
        std::iter::once(self.table).chain(self.sql.contains(NODES).then_some(NODES))
    }
}

const ROWS: &str = "统计表的输入行；时间戳和可用字段有效时计入";
const SCREEN_ROWS: &str =
    "统计显示活动表的输入行；只接受 0／1，沿用 Powerlog 的分段系统偏移校时，无适用偏移时标记为近似";
const FILTERED: &str = "统计表的输入行；按蜂窝范围规则排除不匹配行";
const FILTERED_OBSERVED: &str = "仅统计通过蜂窝范围 SQL 筛选的行；排除数未知";
const GROUPS: &str = "按 SQL 分组结果计数，单位为分组行；不是底表记录数";
const JOINED: &str = "按蜂窝 SQL 联接结果计数；不是联接前的底表记录数";
const CLOCK_SCOPE: &str = "统计含时间戳和系统偏移量的校时行";
const TRANSACTION_SCOPE: &str = "统计高吞吐事务输入行；检查时间及至少一个吞吐字段";
const AWD_SLOTS_SCOPE: &str = "每个 ID／数据槽位计一次；检查十六进制和载荷结构，未用槽位排除";
const AWD_RADIO_SCOPE: &str = "统计已支持 ID 的 AWD 蜂窝载荷";
const AWD_CARRIER_SCOPE: &str = "统计 AWD 载波 ID 的载荷；无有效主载波条目时排除";

const STREAMS: &[Stream] = &[
    Stream::new(
        "powerlog_registration",
        "蜂窝注册",
        "reg",
        "PLBBAgent_EventForward_TelephonyRegistration",
        "select timestamp,subsId,serviceOpt,dataInd,status from PLBBAgent_EventForward_TelephonyRegistration",
        ROWS,
    ),
    Stream::new(
        "powerlog_sdm",
        "SDM 状态",
        "sdm",
        "PLBBAgent_EventForward_SDM",
        "select timestamp,subsId,SDMState from PLBBAgent_EventForward_SDM",
        ROWS,
    ),
    Stream::new(
        "powerlog_quick_switch",
        "快速切换",
        "quick",
        "BasebandMetrics_QuickSwitch_1_2",
        "select timestamp,state from BasebandMetrics_QuickSwitch_1_2",
        ROWS,
    ),
    Stream::new(
        "powerlog_intelligent_connectivity",
        "智能连接",
        "smart",
        "BasebandMetrics_IntelligentConnectivity_1_2",
        "select timestamp,featureEnabled,userEnabled from BasebandMetrics_IntelligentConnectivity_1_2",
        ROWS,
    ),
    Stream::new(
        "powerlog_cellular_active",
        "蜂窝接口活跃度",
        "active",
        "PLSCDynamicStoreAgent_EventForward_CellularActive",
        "select timestamp,Active,LinkQuality from PLSCDynamicStoreAgent_EventForward_CellularActive",
        ROWS,
    ),
    Stream::new(
        "powerlog_process_usage",
        "进程蜂窝流量",
        "process",
        "PLProcessNetworkAgent_EventInterval_UsageDiff",
        "select timestamp,timestampEnd,ProcessName,BundleName,CellIn,CellOut from PLProcessNetworkAgent_EventInterval_UsageDiff where CellIn+CellOut>0 order by timestamp",
        FILTERED,
    ),
    Stream::new(
        "powerlog_cellular_condition",
        "应用蜂窝信号统计",
        "cond",
        "PLAppTimeService_Aggregate_CellularCondition",
        "select timestamp,signalbars,count(*),sum(CellUsageTime) from PLAppTimeService_Aggregate_CellularCondition group by timestamp,signalbars",
        GROUPS,
    ),
    Stream::new(
        "powerlog_push",
        "蜂窝推送",
        "pushraw",
        "PLPushAgent_EventPoint_ReceivedPush",
        "select timestamp,DidWake,Size from PLPushAgent_EventPoint_ReceivedPush where ConnectionType='wwan'",
        FILTERED,
    ),
    Stream::new(
        "powerlog_power",
        "基带功耗",
        "power",
        "PLAccountingOperator_EventBackward_PowerEvents",
        "select p.timestamp,n.Name,p.Power,p.Power/1000.0 from PLAccountingOperator_EventBackward_PowerEvents p join PLAccountingOperator_EventNone_Nodes n on p.RootNodeID=n.ID where n.Name in ('BB','BB-Voice','BB-Pssi')",
        JOINED,
    ),
    Stream::new(
        "powerlog_energy_estimate",
        "基带能耗明细",
        "detail",
        "PLAccountingOperator_EventInterval_EnergyEstimateEvents",
        "select timestamp,StartOffset,EndOffset,Energy,CorrectionEnergy,(Energy+CorrectionEnergy)/1000.0 from PLAccountingOperator_EventInterval_EnergyEstimateEvents where ParentEntryID=0 and RootNodeID in (select id from PLAccountingOperator_EventNone_Nodes where Name='BB')",
        FILTERED,
    ),
    Stream::new(
        "powerlog_energy",
        "基带能耗汇总",
        "energy",
        "PLAccountingOperator_Aggregate_RootNodeEnergy",
        "select a.timestamp,a.timeInterval,b.Name,count(*),count(distinct a.NodeID),sum(a.Energy),sum(a.Energy)/1000.0 from PLAccountingOperator_Aggregate_RootNodeEnergy a join PLAccountingOperator_EventNone_Nodes b on a.RootNodeID=b.ID where b.Name in ('BB','BB-Pssi') and a.timeInterval in (3600,86400) group by a.timestamp,a.timeInterval,b.Name",
        GROUPS,
    ),
    Stream::new(
        "powerlog_throughput",
        "高吞吐事务",
        "transaction",
        "PLProcessNetworkAgent_EventForward_HighCellularBWTransactions",
        "select timestamp,HighThroughputLinkRxTputAfterStart,HighThroughputLinkTxTputAfterStart,HighThroughputStartReason,HighThroughputLinkRxTputAfterStart/1000.0,HighThroughputLinkTxTputAfterStart/1000.0 from PLProcessNetworkAgent_EventForward_HighCellularBWTransactions",
        ROWS,
    ),
    Stream::new(
        "powerlog_activity",
        "蜂窝活动",
        "activity",
        "PLBBAgent_EventPoint_TelephonyActivity",
        "select timestamp,subsId,campedRat,signalBars,signalStrength from PLBBAgent_EventPoint_TelephonyActivity where subsId>0",
        FILTERED,
    ),
    Stream::new(
        "powerlog_usage",
        "蜂窝接口流量",
        "usage",
        "PLNetworkAgent_EventBackward_CumulativeNetworkUsage",
        "select timestamp,interface,DownBytes,UpBytes from PLNetworkAgent_EventBackward_CumulativeNetworkUsage where interface glob 'pdp_ip[0-9]*'",
        FILTERED,
    ),
    Stream::new(
        "powerlog_screen",
        "屏幕活动",
        "screen",
        "PLDisplayAgent_EventPoint_Display",
        "select timestamp,Active from PLDisplayAgent_EventPoint_Display",
        SCREEN_ROWS,
    ),
];

fn prepare<'a>(
    c: &'a Connection,
    tables: impl IntoIterator<Item = &'a str>,
    sql: &str,
) -> Result<Statement<'a>, (Status, &'static str)> {
    for table in tables {
        match c.query_row("select exists(select 1 from sqlite_schema where name=?1 collate nocase and type in ('table','view'))", [table], |r| r.get::<_, bool>(0)) {
            Ok(true) => (),
            Ok(false) => return Err((Status::Missing, "数据库缺少所需数据表")),
            Err(_) => return Err((Status::Error, "无法读取数据库表结构")),
        }
    }
    c.prepare(sql).map_err(|e| {
        if e.to_string().contains("no such column:") {
            (Status::Unsupported, "数据表存在，但缺少所需字段")
        } else {
            (Status::Error, "数据表查询无法准备")
        }
    })
}

fn scan(
    s: &mut Statement<'_>,
    mut consume: impl FnMut(&Row<'_>) -> rusqlite::Result<()>,
) -> rusqlite::Result<()> {
    let mut rows = s.query([])?;
    while let Some(row) = rows.next()? {
        consume(row)?;
    }
    Ok(())
}

fn complete(
    quality: &mut Quality,
    source: Source,
    counts: &Counts,
    scope: &str,
    empty: &str,
    interrupted: bool,
) {
    if interrupted && counts.seen() == 0 {
        quality.availability(source, Status::Error, POWERLOG_QUERY_ERROR);
    } else if interrupted {
        let status = if counts.accepted > 0 {
            Status::Partial
        } else {
            Status::Error
        };
        quality.observed(
            source,
            status,
            counts,
            &format!("{scope}；{POWERLOG_QUERY_INTERRUPTED}"),
        );
    } else {
        quality.measured(source, counts, scope, empty);
    }
}

fn unavailable(quality: &mut Quality, status: Status, note: &str) {
    for (source, _) in sources() {
        quality.availability(source, status, note);
    }
}

fn sources() -> impl Iterator<Item = (Source, &'static str)> {
    std::iter::once((CLOCK, CLOCK_SCOPE))
        .chain(STREAMS.iter().map(|stream| {
            let scope = match stream.key {
                "transaction" => TRANSACTION_SCOPE,
                _ if stream.scope == FILTERED => "按蜂窝范围筛选；计数以各库可统计的输入为准",
                _ => stream.scope,
            };
            (stream.source, scope)
        }))
        .chain([
            (EVENT, AWD_SLOTS_SCOPE),
            (PERIODIC, AWD_SLOTS_SCOPE),
            (AWD_RADIO, AWD_RADIO_SCOPE),
            (AWD_CARRIER, AWD_CARRIER_SCOPE),
        ])
}

enum Database {
    Included(usize),
    Duplicate(usize),
    Empty(&'static str),
    Failed(&'static str),
}

pub fn read(paths: &[PathBuf], d: &mut Value, quality: &mut Quality) {
    d["screen"] = json!([]);
    if paths.is_empty() {
        quality.availability(DB, Status::Missing, "未找到 Powerlog 数据库文件");
        unavailable(quality, Status::Missing, "缺少 Powerlog 数据库");
        return;
    }
    let mut catalog = crate::awd::Catalog::default();
    let mut files = Vec::new();
    let mut reports = Vec::new();
    let mut fingerprints = HashMap::<_, Vec<usize>>::new();
    let seed = RandomState::new();
    let multi = paths.len() > 1;
    let mut merger = multi.then(Merge::default);
    let mut labels = Labels::default();
    let mut latest = HashMap::new();
    let mut counts = Counts::default();
    for (index, path) in paths.iter().enumerate() {
        let file = (|| {
            let Ok(meta) = std::fs::metadata(path) else {
                return Database::Failed("数据库文件无法读取");
            };
            let length = meta.len();
            if length == 0 {
                return Database::Empty("数据库文件为空");
            }
            let mut copies = None;
            if multi {
                let Ok(hash) = merge::fingerprint(path, length, &seed) else {
                    return Database::Failed("无法读取数据库文件内容");
                };
                let candidates = fingerprints.entry((length, hash)).or_default();
                for &prior in candidates.iter() {
                    match merge::identical(path, &paths[prior], length) {
                        Ok(true) => return Database::Duplicate(prior + 1),
                        Ok(false) => (),
                        Err(_) => return Database::Failed("无法核对数据库文件内容"),
                    }
                }
                copies = Some(candidates);
            }
            let (c, objects) = match open(path) {
                Ok(db) => db,
                Err(note) => return Database::Failed(note),
            };
            if objects == 0 {
                return Database::Empty("SQLite 可读，但无表结构");
            }
            if let Some(copies) = copies {
                copies.push(index);
            }
            let mut report = Quality::default();
            let offsets = read_clock(&c, &mut report);
            read_info(&c, &offsets, d, &mut latest);
            let mut reader = Reader {
                file: index + 1,
                d,
                quality: &mut report,
                offsets,
                merger: merger.as_mut(),
                labels: &mut labels,
            };
            reader.streams(&c);
            reader.awd(&c, &mut catalog);
            reports.push(report);
            Database::Included(reports.len() - 1)
        })();
        counts.add(match file {
            Database::Included(_) => Outcome::Accepted,
            Database::Failed(_) => Outcome::Rejected,
            Database::Duplicate(_) | Database::Empty(_) => Outcome::Skipped,
        });
        files.push(file);
    }
    let status = match (counts.accepted, counts.rejected, counts.skipped) {
        (0, 0, _) => Status::Empty,
        (0, _, _) => Status::Error,
        (_, 0, 0) => Status::Ok,
        _ => Status::Partial,
    };
    let note = if multi {
        "逐库读取、独立校时；排除逐字节相同的副本和空库。跨库同一精确时间、校时标记及内容相同的记录按库内最大出现次数保留；进程需有名称、应用归属和有效区间，AWD 需有基带时间。相同时间桶、粒度和类别的汇总或同时间同接口的累计读数有冲突时保留先读库，不相加。不同库的累计读数不直接作差。"
    } else {
        match files[0] {
            Database::Included(_) => "SQLite 表结构可读；数据行情况见各表",
            Database::Empty(note) | Database::Failed(note) => note,
            Database::Duplicate(_) => unreachable!(),
        }
    };
    quality.observed(DB, status, &counts, note);
    if multi {
        for (index, file) in files.into_iter().enumerate() {
            let (status, outcome, note, details) = match file {
                Database::Included(report) => (
                    Status::Ok,
                    Outcome::Accepted,
                    "已检查；各表记录计入下方来源汇总".into(),
                    Some(&reports[report]),
                ),
                Database::Duplicate(prior) => (
                    Status::Empty,
                    Outcome::Skipped,
                    format!("与数据库 {prior} 逐字节相同，已排除"),
                    None,
                ),
                Database::Empty(note) => (Status::Empty, Outcome::Skipped, note.into(), None),
                Database::Failed(note) => (Status::Error, Outcome::Rejected, note.into(), None),
            };
            quality.powerlog_file(DB, index + 1, status, outcome, &note, details);
        }
    }
    if reports.is_empty() {
        unavailable(quality, status, "没有可检查数据表的 Powerlog 数据库");
    } else if !multi {
        quality.append(reports.pop().unwrap());
    } else {
        for (source, scope) in sources() {
            quality.combine_powerlog(source, scope, &reports, counts.rejected);
        }
    }
    catalog.finish(d);
}

fn open(path: &Path) -> Result<(Connection, u64), &'static str> {
    let c = Connection::open_with_flags(path, OpenFlags::SQLITE_OPEN_READ_ONLY)
        .map_err(|_| "无法打开数据库文件")?;
    c.execute_batch("PRAGMA trusted_schema=OFF; PRAGMA query_only=ON;")
        .map_err(|_| "数据库无法设为只读查询")?;
    let objects = c
        .query_row("select count(*) from sqlite_schema", [], |r| r.get(0))
        .map_err(|_| "SQLite 文件损坏或格式不受支持")?;
    Ok((c, objects))
}

type Offsets = Vec<(f64, f64)>;

fn offset_at(offsets: &Offsets, time: f64) -> Option<f64> {
    let end = offsets.partition_point(|&(start, _)| start <= time);
    offsets[..end].last().map(|&(_, offset)| offset)
}

fn read_clock(c: &Connection, quality: &mut Quality) -> Offsets {
    let sql =
        "select timestamp,system from PLStorageOperator_EventForward_TimeOffset order by timestamp";
    let mut offsets = vec![];
    match prepare(c, ["PLStorageOperator_EventForward_TimeOffset"], sql) {
        Ok(mut s) => {
            let mut stats = Counts::default();
            let interrupted = scan(&mut s, |row| {
                if let (Ok(t), Ok(offset)) = (row.get::<_, f64>(0), row.get::<_, f64>(1))
                    && t.is_finite()
                    && offset.is_finite()
                {
                    stats.add(Outcome::Accepted);
                    offsets.push((t, offset));
                } else {
                    stats.add(Outcome::Rejected);
                }
                Ok(())
            })
            .is_err();
            complete(
                quality,
                CLOCK,
                &stats,
                CLOCK_SCOPE,
                "校时表无记录",
                interrupted,
            );
        }
        Err((status, note)) => quality.availability(CLOCK, status, note),
    }
    offsets
}

fn read_info(c: &Connection, offsets: &Offsets, d: &mut Value, latest: &mut HashMap<String, f64>) {
    let mut update = |key: String, raw: f64, value: Value| {
        let time = raw + offset_at(offsets, raw).unwrap_or_default();
        if time.is_finite() && latest.get(&key).is_none_or(|&prior| time > prior) {
            latest.insert(key.clone(), time);
            d["info"][key] = value;
        }
    };
    for (field, name) in [("Baseband", "基带代码"), ("BasebandFirmware", "基带固件")] {
        let sql = format!(
            "select timestamp,{field} from PLConfigAgent_EventNone_Config order by timestamp desc limit 1"
        );
        if let Ok((time, value)) = c.query_row(&sql, [], |r| {
            let value = if field == "Baseband" {
                json!(r.get::<_, i64>(1)?)
            } else {
                json!(r.get::<_, String>(1)?)
            };
            Ok((r.get(0)?, value))
        }) {
            update(name.into(), time, value);
        }
    }
    if let Ok(mut s) = c.prepare("select timestamp,subsId,operator from PLBBAgent_EventForward_TelephonyRegistration where operator!='' and subsId>0") {
        let _ = scan(&mut s, |r| {
            if let (Ok(time), Ok(id), Ok(operator)) = (r.get(0), r.get::<_, i64>(1), r.get::<_, String>(2)) {
                update(format!("订阅 {id} · 运营商"), time, json!(operator));
            }
            Ok(())
        });
    }
}

#[derive(Default)]
struct Labels {
    processes: usize,
    bundled_processes: HashMap<(String, String), usize>,
    apps: HashMap<String, usize>,
}

struct Reader<'a> {
    file: usize,
    d: &'a mut Value,
    quality: &'a mut Quality,
    offsets: Offsets,
    merger: Option<&'a mut Merge>,
    labels: &'a mut Labels,
}

impl Reader<'_> {
    fn streams(&mut self, c: &Connection) {
        let mut local_processes = HashMap::new();
        let multi = self.merger.is_some();
        for stream in STREAMS {
            let name = stream.key;
            let mut s = match prepare(c, stream.dependencies(), stream.sql) {
                Ok(s) => s,
                Err((status, note)) => {
                    self.quality.availability(stream.source, status, note);
                    continue;
                }
            };
            let n = s.column_count();
            let mut stats = Counts::default();
            let mut excluded = Excluded::default();
            let interrupted = scan(&mut s, |r| {
                let Some(t) = r.get::<_, f64>(0).ok().filter(|t| t.is_finite()) else {
                    stats.add(Outcome::Rejected);
                    return Ok(());
                };
                let offset = offset_at(&self.offsets, t);
                let time = (t + offset.unwrap_or_default()) * 1000.;
                if !time.is_finite() || time.abs() >= 8.63e15 {
                    stats.add(Outcome::Rejected);
                    return Ok(());
                }
                let mut v = vec![json!(time as i64)];
                let mut process_end = None;
                for i in 1..n {
                    use rusqlite::types::ValueRef::*;
                    if name == "screen" {
                        match r.get::<_, i64>(i) {
                            Ok(active @ 0..=1) => v.push(json!(active == 1)),
                            _ => {
                                stats.add(Outcome::Rejected);
                                return Ok(());
                            }
                        }
                        continue;
                    }
                    if name == "process" && i == 1 {
                        process_end = r.get::<_, f64>(1).ok().and_then(|end| {
                            let adjustment = offset_at(&self.offsets, end);
                            let end = (end + adjustment.unwrap_or_default()) * 1000.;
                            (end.abs() < 8.63e15 && end >= time)
                                .then_some((end, adjustment.is_some()))
                        });
                        v.push(json!(process_end.map(|(end, _)| end as i64)));
                        continue;
                    }
                    if name == "process" && (i == 2 || i == 3) {
                        let label = r.get::<_, String>(i).ok().filter(|x| {
                            if multi {
                                !x.trim().is_empty()
                            } else {
                                !x.is_empty()
                            }
                        });
                        v.push(json!(label));
                        continue;
                    }
                    v.push(match r.get_ref(i)? {
                        Integer(x) => json!(x),
                        Real(x) => json!(x),
                        Text(x) => json!(String::from_utf8_lossy(x)),
                        _ => Value::Null,
                    })
                }
                let has_measurement = if name == "transaction" {
                    v[1..3].iter().any(Value::is_number)
                } else {
                    v[1..].iter().any(|field| !field.is_null())
                };
                if !has_measurement {
                    stats.add(Outcome::Rejected);
                    return Ok(());
                }
                if let Some(merger) = &mut self.merger
                    && (name != "process"
                        || (process_end.is_some() && v[2].is_string() && v[3].is_string()))
                {
                    let stamp = merge::stamp(time, offset.is_some());
                    let bucket = match name {
                        "cond" | "usage" => Some(1),
                        "energy" => Some(2),
                        _ => None,
                    };
                    let bucket = bucket
                        .map(|end| {
                            let mut key = stamp.clone();
                            for i in 1..=end {
                                merge::field(&mut key, r.get_ref(i)?);
                            }
                            Ok::<_, rusqlite::Error>(key)
                        })
                        .transpose()?;
                    let mut key = stamp;
                    let first = if let Some((end, known)) = process_end {
                        key.extend(merge::stamp(end, known));
                        2
                    } else {
                        1
                    };
                    for i in first..n {
                        merge::field(&mut key, r.get_ref(i)?);
                    }
                    let decision = merger.check(self.file, name, key, bucket);
                    if excluded.count(&decision, &mut stats) {
                        return Ok(());
                    }
                }
                if name == "process" {
                    let app = v[3].take();
                    if let Some(process) = v[2].take().as_str() {
                        let next = || {
                            self.labels.processes += 1;
                            self.labels.processes
                        };
                        let id = match (multi, app.as_str()) {
                            (true, Some(bundle)) => self
                                .labels
                                .bundled_processes
                                .entry((process.to_owned(), bundle.to_owned()))
                                .or_insert_with(next),
                            _ => local_processes
                                .entry(process.to_owned())
                                .or_insert_with(next),
                        };
                        v[2] = json!(format!("P{id:03}"));
                    }
                    if let Value::String(app) = app {
                        let next = self.labels.apps.len() + 1;
                        let id = self.labels.apps.entry(app).or_insert(next);
                        v[3] = json!(format!("A{id:03}"));
                    }
                }
                v.push(json!(if offset.is_some() {
                    "已校时"
                } else {
                    "近似"
                }));
                if name == "activity" {
                    v.push(json!(offset))
                }
                if name == "reg" {
                    v.push(json!(time))
                }
                if name == "usage" && self.merger.is_some() {
                    v.push(json!(self.file));
                }
                crate::push(self.d, name, Value::Array(v));
                stats.add(Outcome::Accepted);
                Ok(())
            })
            .is_err();
            let mut scope = if name == "transaction" {
                TRANSACTION_SCOPE
            } else {
                stream.scope
            };
            if stream.scope == FILTERED {
                // These queries are filters on a single row source (no join or
                // grouping to change cardinality), so subtraction is exact.
                let total = if interrupted {
                    None
                } else {
                    c.query_row(&format!("select count(*) from {}", stream.table), [], |r| {
                        r.get::<_, u64>(0)
                    })
                    .ok()
                };
                if let Some(excluded) = total.and_then(|total| total.checked_sub(stats.seen())) {
                    stats.skipped += excluded;
                } else {
                    scope = FILTERED_OBSERVED;
                }
            }
            let empty = if stats.seen() > 0
                || matches!(stream.scope, ROWS | FILTERED | SCREEN_ROWS)
                || matches!(
                    c.query_row(
                        &format!("select exists(select 1 from {})", stream.table),
                        [],
                        |r| r.get::<_, bool>(0)
                    ),
                    Ok(false)
                ) {
                "底表无记录"
            } else {
                "无匹配行或分组"
            };
            complete(
                self.quality,
                stream.source,
                &stats,
                scope,
                empty,
                interrupted,
            );
            excluded.report(self.quality);
        }
    }

    fn awd(&mut self, c: &Connection, catalog: &mut crate::awd::Catalog) {
        let mut radio = Counts::default();
        let mut carrier = Counts::default();
        let mut radio_excluded = Excluded::default();
        let mut carrier_excluded = Excluded::default();
        let mut complete_tables = 0;
        let mut usable_tables = 0;
        let mut unavailable_status = Status::Missing;
        for (table, source) in [("Event", EVENT), ("Periodic", PERIODIC)] {
            let cols = if table == "Event" {
                "metricId,metricData".to_owned()
            } else {
                (0..50)
                    .map(|i| format!("mid_{i},data_{i}"))
                    .collect::<Vec<_>>()
                    .join(",")
            };
            let name = format!("PLBBAgent_EventBackward_BBMav{table}Metrics");
            let sql = format!("select {cols},bbtimestamp from {name}");
            let mut s = match prepare(c, [name.as_str()], &sql) {
                Ok(s) => s,
                Err((status, note)) => {
                    self.quality.availability(source, status, note);
                    unavailable_status = match (unavailable_status, status) {
                        (Status::Error, _) | (_, Status::Error) => Status::Error,
                        (Status::Unsupported, _) | (_, Status::Unsupported) => Status::Unsupported,
                        _ => Status::Missing,
                    };
                    continue;
                }
            };
            let n = s.column_count();
            let mut payloads = Counts::default();
            let mut excluded = Excluded::default();
            let interrupted = scan(&mut s, |r| {
                use rusqlite::types::ValueRef;
                let stamp: Option<i64> = r.get(n - 1).ok();
                for i in (0..n - 1).step_by(2) {
                    let mid = r.get::<_, u64>(i).ok();
                    let hex = r.get_ref(i + 1)?;
                    if table == "Periodic"
                        && matches!(r.get_ref(i)?, ValueRef::Null | ValueRef::Integer(0))
                        && matches!(hex, ValueRef::Null | ValueRef::Text(b""))
                    {
                        payloads.add(Outcome::Skipped);
                        continue;
                    }
                    let payload = mid
                        .zip(hex.as_str().ok())
                        .and_then(|(mid, hex)| crate::awd::payload(hex, mid).map(|raw| (mid, raw)));
                    let outcome = if let Some((mid, raw)) = payload {
                        if let (Some(merger), Some(stamp)) = (&mut self.merger, stamp) {
                            let mut key = Vec::with_capacity(16 + raw.len());
                            key.extend(stamp.to_le_bytes());
                            key.extend(mid.to_le_bytes());
                            key.extend(&raw);
                            let decision = merger.check(self.file, source.id, key, None);
                            if excluded.count(&decision, &mut payloads) {
                                if crate::awd::is_radio(mid) {
                                    radio_excluded.count(&decision, &mut radio);
                                    if crate::awd::is_carrier(mid) {
                                        carrier_excluded.count(&decision, &mut carrier);
                                    }
                                }
                                continue;
                            }
                        }
                        Some(catalog.read(self.d, &raw, mid, table, stamp))
                    } else {
                        None
                    };
                    payloads.add(if outcome.is_some() {
                        Outcome::Accepted
                    } else {
                        Outcome::Rejected
                    });
                    if let Some(mid) = mid.filter(|mid| crate::awd::is_radio(*mid)) {
                        let decoded = outcome.unwrap_or(Outcome::Rejected);
                        radio.add(decoded);
                        if crate::awd::is_carrier(mid) {
                            carrier.add(decoded);
                        }
                    }
                }
                Ok(())
            })
            .is_err();
            complete(
                self.quality,
                source,
                &payloads,
                AWD_SLOTS_SCOPE,
                "AWD 表无记录",
                interrupted,
            );
            excluded.report(self.quality);
            if !interrupted {
                complete_tables += 1;
            } else {
                unavailable_status = Status::Error;
            }
            if !interrupted || payloads.seen() > 0 {
                usable_tables += 1;
            }
        }
        for (source, counts, excluded, scope) in [
            (AWD_RADIO, &radio, &radio_excluded, AWD_RADIO_SCOPE),
            (AWD_CARRIER, &carrier, &carrier_excluded, AWD_CARRIER_SCOPE),
        ] {
            if complete_tables == 2 {
                self.quality
                    .measured(source, counts, scope, "无匹配 ID 的载荷");
            } else if usable_tables > 0 {
                self.quality.observed(
                    source,
                    Status::Partial,
                    counts,
                    &format!("{scope}；仅统计已读取的 AWD 表，其他表缺失或不可读"),
                );
            } else {
                self.quality.availability(
                    source,
                    unavailable_status,
                    "没有可读取的 AWD 表或字段，载荷数未知",
                );
            }
            excluded.report(self.quality);
        }
    }
}
