use crate::{archive, logs, network, power, quality};
use anyhow::{Context, Result, ensure};
use serde_json::{Value, json};
use std::{
    env,
    io::Write,
    path::{Path, PathBuf},
};

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Stage {
    Archive,
    Interfaces,
    Powerlog,
    UnifiedLogs,
    Cleanup,
    Write,
}

impl Stage {
    pub const ALL: [Self; 6] = [
        Self::Archive,
        Self::Interfaces,
        Self::Powerlog,
        Self::UnifiedLogs,
        Self::Cleanup,
        Self::Write,
    ];

    pub fn label(self) -> &'static str {
        match self {
            Self::Archive => "扫描归档与校验 gzip",
            Self::Interfaces => "解析网络接口",
            Self::Powerlog => "读取 Powerlog / AWD",
            Self::UnifiedLogs => "解析统一日志",
            Self::Cleanup => "整理记录与清理临时文件",
            Self::Write => "写出 HTML 报告",
        }
    }
}

pub enum Progress {
    Started(Stage),
    ArchiveBytes { read: u64, size: u64 },
}

pub struct Report {
    pub path: PathBuf,
    pub records: usize,
}

impl Report {
    pub fn summary(&self) -> String {
        format!("共分析出 {} 条数据", self.records)
    }
}

fn record_count(data: &Value) -> usize {
    // Count parsed rows before the browser derives or joins any tables. The AWD
    // catalog, network configuration batches and AWD 816730 join input are auxiliary.
    data.as_object()
        .expect("report data is an object")
        .iter()
        .filter(|(key, _)| !matches!(key.as_str(), "info" | "all" | "batches" | "time730"))
        .filter_map(|(_, value)| value.as_array())
        .map(Vec::len)
        .sum()
}

pub fn path_from_text(s: &str) -> String {
    let s = s.trim();
    let unquoted_command = s.strip_prefix('&').and_then(|rest| {
        let path = rest.trim_start();
        (rest.len() > path.len() && path.starts_with(['\'', '"'])).then_some(path)
    });
    let path = unquoted_command.unwrap_or(s);
    if let Some(inner) = path.strip_prefix('\'').and_then(|s| s.strip_suffix('\'')) {
        return inner.replace("''", "'");
    }
    if let Some(inner) = path.strip_prefix('"').and_then(|s| s.strip_suffix('"')) {
        return inner.to_owned();
    }
    path.to_owned()
}

pub fn validate_input(input: &Path) -> Result<()> {
    ensure!(input.is_file(), "请选择一个存在的 sysdiagnose 压缩包");
    Ok(())
}

pub fn validate_output(output: &Path) -> Result<PathBuf> {
    let output = if output.as_os_str().is_empty() {
        env::current_exe()?.with_file_name(format!(
            "蜂窝网络_{}.html",
            chrono::Local::now().format("%Y%m%d_%H%M%S")
        ))
    } else {
        std::path::absolute(output)?
    };
    ensure!(
        output
            .extension()
            .is_some_and(|s| s.eq_ignore_ascii_case("html")),
        "请指定 .html 文件名"
    );
    ensure!(!output.try_exists()?, "目标文件已存在，请更换文件名");
    let parent = output.parent().context("无法确定输出目录")?;
    ensure!(parent.is_dir(), "输出目录不存在：{}", parent.display());
    Ok(output)
}

pub fn generate(
    input: &Path,
    output: PathBuf,
    mut progress: impl FnMut(Progress),
) -> Result<Report> {
    let data = analyze(input, &mut progress)?;
    progress(Progress::Started(Stage::Write));
    let parent = output.parent().context("无法确定输出目录")?;
    let mut file = tempfile::NamedTempFile::new_in(parent).context("无法在输出目录创建文件")?;
    file.write_all(
        include_str!("../web/template.html")
            .replace("__BRAND_LOGO__", include_str!("../docs/assets/logo.svg"))
            .replace(
                "__STYLE__",
                concat!(
                    include_str!("../web/style.css"),
                    "\n",
                    include_str!("../web/timeline.css"),
                    "\n",
                    include_str!("../web/distribution.css"),
                    "\n",
                    include_str!("../web/insights.css"),
                    "\n",
                    include_str!("../web/failure-review.css")
                ),
            )
            .replace(
                "__APP__",
                concat!(
                    "const schema=",
                    include_str!("../web/schema.json"),
                    ";\n",
                    include_str!("../web/model.js"),
                    "\n",
                    include_str!("../web/icons.js"),
                    "\n",
                    include_str!("../web/quality.js"),
                    "\n",
                    include_str!("../web/timeline.js"),
                    "\n",
                    include_str!("../web/distribution.js"),
                    "\n",
                    include_str!("../web/insights.js"),
                    "\n",
                    include_str!("../web/failure-review.js"),
                    "\n",
                    include_str!("../web/app.js")
                ),
            )
            .replace("__DATA__", &data.to_string().replace('<', "\\u003c"))
            .as_bytes(),
    )
    .context("写入 HTML 失败")?;
    file.flush().context("刷新 HTML 文件失败")?;
    file.persist_noclobber(&output)
        .with_context(|| format!("保存报告失败：{}", output.display()))?;

    Ok(Report {
        path: output,
        records: record_count(&data),
    })
}

fn analyze(path: &Path, progress: &mut impl FnMut(Progress)) -> Result<Value> {
    progress(Progress::Started(Stage::Archive));
    let tmp = tempfile::tempdir().context("无法创建分析临时目录")?;
    let extracted = archive::unpack(path, tmp.path(), |read, size| {
        progress(Progress::ArchiveBytes { read, size })
    })?;
    let mut d = json!({"info":extracted.info,"signal":[],"speed":[],"snap":[],"pcc":[],"state":[],"power":[],"detail":[],"energy":[],"activity":[],"usage":[],"transaction":[],"up":[],"setting":[]});
    let mut quality = quality::Quality::default();
    progress(Progress::Started(Stage::Interfaces));
    network::read(tmp.path(), &mut d, &mut quality)?;
    progress(Progress::Started(Stage::Powerlog));
    power::read(&extracted.powerlogs, &mut d, &mut quality);
    progress(Progress::Started(Stage::UnifiedLogs));
    let logs = tmp.path().join("system_logs.logarchive");
    logs::read(&logs, extracted.has_logs, &mut d, &mut quality)?;
    progress(Progress::Started(Stage::Cleanup));
    d["quality"] = quality.finish();
    for v in d.as_object_mut().unwrap().values_mut() {
        if let Some(rows) = v.as_array_mut() {
            rows.sort_by_key(|r| r[0].as_i64());
        }
    }
    ensure!(
        record_count(&d) > d["screen"].as_array().map_or(0, Vec::len),
        "诊断包内没有可识别的蜂窝记录，请检查日志是否完整或系统版本是否受支持"
    );
    tmp.close().context("清理临时目录失败")?;
    Ok(d)
}

#[test]
fn terminal_count_uses_table_rows_and_excludes_auxiliary_tables() {
    let data = json!({
        "info": {"model": "iPhone", "values": [1, 2]},
        "all": [[816697, "事件", 200]],
        "batches": [[10], [20]],
        "time730": [[1000]],
        "signal": [[1, "LTE"], [2, "NR"]],
        "dnsraw": [[1, 5]],
        "energy": [[1, 3600, "BB", 27]],
        "snap": [],
        "missing": null
    });
    assert_eq!(record_count(&data), 4);
    assert_eq!(record_count(&json!({"all": [[1]], "batches": [[2]]})), 0);
}
