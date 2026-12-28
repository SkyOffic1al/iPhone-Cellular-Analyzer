use serde_json::{Value, json};

pub const POWERLOG_QUERY_ERROR: &str = "查询遇到数据库读取异常，记录数未知";
pub const POWERLOG_QUERY_INTERRUPTED: &str = "查询中断，仅统计已读取的输入";

#[derive(Clone, Copy)]
pub enum Status {
    Ok,
    Missing,
    Empty,
    Partial,
    Error,
    Unsupported,
}

impl Status {
    fn label(self) -> &'static str {
        match self {
            Self::Ok => "ok",
            Self::Missing => "missing",
            Self::Empty => "empty",
            Self::Partial => "partial",
            Self::Error => "error",
            Self::Unsupported => "unsupported",
        }
    }
}

#[derive(Clone, Copy)]
pub enum Outcome {
    Accepted,
    Rejected,
    Skipped,
}

#[derive(Default)]
pub struct Counts {
    pub accepted: u64,
    pub rejected: u64,
    pub skipped: u64,
}

impl Counts {
    pub fn add(&mut self, outcome: Outcome) {
        match outcome {
            Outcome::Accepted => self.accepted += 1,
            Outcome::Rejected => self.rejected += 1,
            Outcome::Skipped => self.skipped += 1,
        }
    }

    pub fn seen(&self) -> u64 {
        self.accepted + self.rejected + self.skipped
    }

    fn summary<'a>(&self, empty: &'a str) -> (Status, Option<&'a str>) {
        match (self.accepted, self.rejected, self.skipped) {
            (0, 0, 0) => (Status::Empty, Some(empty)),
            (0, 0, _) => (Status::Empty, Some("匹配项均按规则排除")),
            (0, _, _) => (Status::Error, Some("无法解析出有效记录")),
            (_, 0, _) => (Status::Ok, None),
            _ => (Status::Partial, Some("部分输入解析失败")),
        }
    }
}

#[derive(Clone, Copy)]
pub struct Source {
    pub id: &'static str,
    pub name: &'static str,
    pub unit: &'static str,
}

impl Source {
    pub const fn new(id: &'static str, name: &'static str, unit: &'static str) -> Self {
        Self { id, name, unit }
    }
}

#[derive(Default)]
pub struct Quality(Vec<Value>);

impl Quality {
    pub fn append(&mut self, other: Self) {
        self.0.extend(other.0);
    }

    pub fn finish(self) -> Value {
        json!({"version": 1, "sources": self.0})
    }

    pub fn availability(&mut self, source: Source, status: Status, note: &str) {
        self.push(source, status, [None; 4], note);
    }

    pub fn measured(&mut self, source: Source, counts: &Counts, scope: &str, empty: &str) {
        let (status, reason) = counts.summary(empty);
        let note = reason.map_or_else(|| scope.to_owned(), |why| format!("{scope}；{why}"));
        self.observed(source, status, counts, &note);
    }

    pub fn observed(&mut self, source: Source, status: Status, counts: &Counts, note: &str) {
        self.push(
            source,
            status,
            [
                counts.seen(),
                counts.accepted,
                counts.rejected,
                counts.skipped,
            ]
            .map(Some),
            note,
        );
    }

    // Values here cover the described scope only. An unavailable denominator is not zero.
    pub fn push(&mut self, source: Source, status: Status, counts: [Option<u64>; 4], note: &str) {
        let [seen, accepted, rejected, skipped] = counts;
        if let [Some(a), Some(b), Some(c), Some(d)] = counts {
            debug_assert_eq!(a, b + c + d);
        }
        self.0.push(json!({
            "id": source.id, "name": source.name, "status": status.label(), "unit": source.unit,
            "seen": seen, "accepted": accepted, "rejected": rejected, "skipped": skipped,
            "note": note,
        }));
    }

    pub fn powerlog_file(
        &mut self,
        source: Source,
        number: usize,
        status: Status,
        outcome: Outcome,
        note: &str,
        details: Option<&Quality>,
    ) {
        let mut counts = Counts::default();
        counts.add(outcome);
        let mut status = status;
        let mut note = note.to_owned();
        if let Some(details) = details {
            let included = details
                .0
                .iter()
                .filter(|row| row["accepted"].as_u64().is_some_and(|n| n > 0))
                .count();
            note.push_str(&format!("；{included} 项来源有纳入记录"));
            let gaps: Vec<_> = details
                .0
                .iter()
                .filter(|row| {
                    matches!(
                        row["status"].as_str(),
                        Some("partial" | "error" | "unsupported")
                    )
                })
                .filter_map(|row| row["name"].as_str())
                .collect();
            if !gaps.is_empty() {
                status = Status::Partial;
                note.push_str(&format!("；存在失败或覆盖不完整：{}", gaps.join("、")));
            }
        }
        self.observed(source, status, &counts, &note);
        let row = self.0.last_mut().unwrap();
        row["id"] = json!(format!("powerlog_file_{number}"));
        row["name"] = json!(format!("Powerlog 数据库 {number}"));
        row["database"] = json!(number);
        if let Some(details) = details {
            row["sources"] = json!(details.0);
        }
    }

    pub fn powerlog_overlap(&mut self, duplicates: u64, conflicts: u64) {
        if duplicates != 0 || conflicts != 0 {
            let row = self.0.last_mut().unwrap();
            row["duplicates"] = json!(duplicates);
            row["conflicts"] = json!(conflicts);
        }
    }

    pub fn combine_powerlog(
        &mut self,
        source: Source,
        scope: &str,
        files: &[Quality],
        failed: u64,
    ) {
        let mut totals = Counts::default();
        let mut measured = 0;
        let mut incomplete = 0;
        let mut errors = 0;
        let mut unsupported = 0;
        let mut missing = 0;
        let mut interrupted = 0;
        let mut duplicates = 0;
        let mut conflicts = 0;
        for row in files
            .iter()
            .flat_map(|file| &file.0)
            .filter(|row| row["id"] == source.id)
        {
            if let Some(accepted) = row["accepted"].as_u64() {
                totals.accepted += accepted;
                totals.rejected += row["rejected"].as_u64().unwrap();
                totals.skipped += row["skipped"].as_u64().unwrap();
                measured += 1;
            }
            duplicates += row["duplicates"].as_u64().unwrap_or(0);
            conflicts += row["conflicts"].as_u64().unwrap_or(0);
            match row["status"].as_str() {
                Some("partial") => incomplete += 1,
                Some("error") => errors += 1,
                Some("unsupported") => unsupported += 1,
                Some("missing") => missing += 1,
                _ => (),
            }
            let note = row["note"].as_str().unwrap();
            if note == POWERLOG_QUERY_ERROR || note.ends_with(POWERLOG_QUERY_INTERRUPTED) {
                interrupted += 1;
            }
        }
        let mut note = scope.to_owned();
        for (files, reason) in [
            (missing, "缺少所需数据表"),
            (unsupported, "数据表结构不受支持"),
            (interrupted, "查询中断"),
            (errors + incomplete - interrupted, "解析失败或覆盖不完整"),
            (failed, "文件不可读"),
        ] {
            if files > 0 {
                note.push_str(&format!("；{files} 库{reason}"));
            }
        }
        if measured < files.len() || failed > 0 {
            note.push_str("；其他文件或表的记录数未知");
        }
        if measured == 0 {
            let status = if errors + failed > 0 {
                Status::Error
            } else if unsupported > 0 {
                Status::Unsupported
            } else {
                Status::Missing
            };
            self.availability(source, status, &note);
        } else {
            let (summary, reason) = totals.summary("无目标记录");
            let status = if (errors + incomplete + failed > 0 || measured < files.len())
                && (totals.accepted > 0 || totals.rejected == 0 || incomplete > 0)
            {
                Status::Partial
            } else {
                summary
            };
            if let Some(reason) = reason {
                note.push_str(&format!("；{reason}"));
            }
            if duplicates + conflicts > 0 {
                note.push_str(&format!(
                    "；跨库重复排除 {duplicates}，冲突排除 {conflicts}"
                ));
            }
            self.observed(source, status, &totals, &note);
            self.powerlog_overlap(duplicates, conflicts);
        }
    }
}
