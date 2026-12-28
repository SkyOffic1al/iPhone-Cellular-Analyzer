mod archive;
mod awd;
mod events;
mod logs;
mod network;
mod power;
mod quality;
mod report;
mod tui;

use anyhow::{Result, ensure};
use serde_json::{Value, json};
use std::{
    env,
    io::{self, IsTerminal, Write},
    path::{Path, PathBuf},
};

const APP_NAME: &str = "iPhone 蜂窝分析";

fn push(d: &mut Value, k: &str, row: Value) {
    if d[k].is_null() {
        d[k] = json!([])
    }
    d[k].as_array_mut().unwrap().push(row)
}

fn line(prompt: &str) -> Result<Option<String>> {
    print!("{prompt}");
    io::stdout().flush()?;
    let mut s = String::new();
    Ok((io::stdin().read_line(&mut s)? > 0).then_some(s))
}

fn run_text(input: PathBuf, output: PathBuf) -> Result<report::Report> {
    report::validate_input(&input)?;
    let output = report::validate_output(&output)?;
    let report = report::generate(&input, output, |progress| {
        if let report::Progress::Started(stage) = progress {
            println!(
                "[{}/{}] {}",
                stage as usize + 1,
                report::Stage::ALL.len(),
                stage.label()
            );
        }
    })?;
    println!("\n{}", report.summary());
    println!("报告已保存：{}", report.path.display());
    Ok(report)
}

fn run_prompt() -> Result<()> {
    let _palette = tui::TextPalette::apply(io::stdout());
    println!("{APP_NAME} · 完全离线，在本机生成 HTML 报告");
    let input =
        line("输入 sysdiagnose .tar.gz 路径：")?.ok_or_else(|| anyhow::anyhow!("输入已结束"))?;
    let output = line("输出 HTML 路径（留空保存到程序所在目录）：")?.unwrap_or_default();
    let report = run_text(
        report::path_from_text(&input).into(),
        report::path_from_text(&output).into(),
    )?;
    if io::stdin().is_terminal()
        && io::stdout().is_terminal()
        && line("按 O 回车打开报告，或直接回车退出：")?
            .is_some_and(|s| s.trim().eq_ignore_ascii_case("o"))
    {
        open_report(&report.path)?;
    }
    Ok(())
}

fn open_report(path: &Path) -> Result<()> {
    #[cfg(windows)]
    let opener = "explorer.exe";
    #[cfg(target_os = "macos")]
    let opener = "open";
    #[cfg(not(any(windows, target_os = "macos")))]
    let opener = "xdg-open";
    std::process::Command::new(opener).arg(path).spawn()?;
    Ok(())
}

fn run(args: &[std::ffi::OsString]) -> Result<()> {
    if let Some(input) = args.first() {
        let _palette = tui::TextPalette::apply(io::stdout());
        ensure!(args.len() <= 2, "一次只处理一个诊断包");
        run_text(
            PathBuf::from(input),
            args.get(1).map(PathBuf::from).unwrap_or_default(),
        )?;
    } else if !tui::run()? {
        run_prompt()?;
    }
    Ok(())
}

fn main() -> std::process::ExitCode {
    let args: Vec<_> = env::args_os().skip(1).collect();
    if let Err(e) = run(&args) {
        let _palette = tui::TextPalette::apply(io::stderr());
        eprintln!("分析失败：{e:#}");
        if args.is_empty() && io::stdin().is_terminal() && io::stdout().is_terminal() {
            let _palette = tui::TextPalette::apply(io::stdout());
            let _ = line("回车退出：");
        }
        return std::process::ExitCode::FAILURE;
    }
    std::process::ExitCode::SUCCESS
}
