# Contributing

[简体中文](#简体中文)

Documentation fixes, browser compatibility fixes, and regression tests with synthetic data are good places to start. If you're changing metric units, how records are assigned to intervals, which sources are used, or how data is anonymized, please open an issue first so we can agree on what the logs mean.

## Opening an issue or pull request

1. **Issue:** Include the build version or commit, your OS and browser versions, steps to reproduce, and what you expected to see versus what actually happened. Use synthetic input or an example without real device details or timestamps.
2. **Branch:** Fork the repository and make your changes on a branch. Keep each pull request focused on one issue.
3. **Pull request:** Explain what changed, why, and which tests you ran. For report changes, a screenshot with synthetic data is helpful. For parsing or statistics changes, explain the source, units, how missing values are handled, and whether readers can still trace the result to the original records.

Keep real sysdiagnose archives, logs, SQLite databases, HTML reports, CSV files, and screenshots containing real data on your own machine. Don't commit them or attach them to an issue or pull request.

## Building and testing

Install the tools for your platform as described in the [README](README.md#build). From the repository root, run:

```sh
cargo fmt --check
cargo test --release --locked
cargo build --release --locked
```

Once dependencies are cached, you can add `--offline` to Cargo build and test commands. End-to-end tests for the CLI and terminal UI generate their own archives and don't need private samples.

The [build workflow](.github/workflows/build.yml) runs only when started manually. In **Actions → Windows, Linux and macOS → Run workflow**, select `main` to build downloadable test packages. The workflow builds and runs the Rust tests on Windows x64, Ubuntu 22.04 x64, and macOS 26 (Apple silicon and Intel). On Linux and macOS it also uses a pseudo-terminal to test path pasting and report generation. Successful jobs on `main` upload the executable and license files as **Artifacts** for 30 days. The run summary records the commit and executable's SHA-256. The workflow doesn't create version tags or GitHub releases.

When changing the HTML report, use Python 3.10+ and a local copy of Edge or Chromium to run the relevant browser tests. For example:

```sh
python -B tests/p1_report_copy.py
python -B tests/p1_timeline.py
python -B tests/p1_radio_overview.py
```

The scripts usually find Edge automatically. Use `--browser` to specify a different browser path. `p1_source_help.py`, `p1_state_timeline.py`, `p1_snapshot_timeline.py`, and `p1_readout_inner_scroll.py` also need `python -m pip install websocket-client`. Some scripts accept `--report` to check an existing report on your own machine. Python and the browser test tools are only needed for development.

## Where to make changes

| Files | What they do |
| --- | --- |
| `src/main.rs`, `src/report.rs` | Command-line entry point, shared analysis pipeline, and standalone HTML generation. |
| `src/archive.rs`, `src/logs.rs`, `src/network.rs` | Archive reading, unified logs, signal measurements, and network metrics. |
| `src/power.rs`, `src/power_merge.rs`, `src/awd.rs` | Powerlog data, clock alignment, merging databases, and baseband history bins. |
| `src/tui.rs`, `src/tui/` | Terminal form, progress display, and results screen. |
| `web/schema.json`, `web/model.js` | Table fields, report model, time alignment, and metric calculations. |
| `web/app.js`, `web/timeline.js` | Navigation, timelines, synchronized readings, record details, and exports. |

The [metric reference (Chinese)](docs/开发参考-指标释义.md) explains the main fields and their limitations. Use code comments to explain non-obvious edge cases and why they matter. When adding third-party code or assets, record the source, version, and license in the [third-party notices](THIRD_PARTY_NOTICES.md). Split larger changes into commits that can be tested independently.

---

## 简体中文

[English](#contributing)

文档修正、浏览器兼容问题、带合成数据的回归测试，都是适合入门的贡献。如果修改指标单位、区间归属、来源选择或匿名规则，建议先通过 GitHub Issue 讨论预期，避免不同日志口径混在一起。

### 提交 Issue 或 PR

1. **Issue**：写清楚程序版本或提交号、系统和浏览器版本、复现步骤、预期结果及实际结果。优先使用合成输入或不包含真实设备与时间的示例。
2. **分支**：Fork 仓库后，在自己的分支上修改；一次 PR 聚焦一个问题。
3. **PR**：说明改了什么、为什么改、跑过哪些测试。网页改动可附合成报告截图；解析与统计改动请说明来源、单位、空值处理和原始记录是否仍可追溯。

真实的 sysdiagnose、日志、SQLite 数据库、HTML 报告和 CSV 不进入 Git，也不要附到 Issue 或 PR。带实际数据的截图同样需要留在本地。

### 构建和验收

按 [README](README.zh-CN.md#build) 安装对应平台的构建工具。在仓库根目录运行：

```powershell
cargo fmt --check
cargo test --release --locked
cargo build --release --locked
```

构建依赖缓存完成后可加 `--offline`；CLI 与 TUI 的整包测试使用测试程序现场生成的归档，不需要私人样本。

[构建工作流](.github/workflows/build.yml) 只在手动启动时运行。需要下载包时，在 **Actions → Windows, Linux and macOS → Run workflow** 里选择 `main`。工作流会在 Windows x64、Ubuntu 22.04 x64、macOS 26（Apple 芯片及 Intel）上原生编译并运行 Rust 测试。Linux 和 macOS 还通过伪终端测试粘贴路径和生成报告。`main` 上通过测试的平台会把对应程序和许可证文件上传到 **Artifacts**，保留 30 天。运行摘要记录提交号和程序的 SHA-256。工作流不创建版本标签或正式 Release。

修改网页时，使用 Python 3.10+ 及本机 Edge 或 Chromium 执行相关脚本。例如：

```powershell
python -B tests/p1_report_copy.py
python -B tests/p1_timeline.py
python -B tests/p1_radio_overview.py
```

测试通常会自动找到 Edge；非默认安装可传 `--browser`。`p1_source_help.py`、`p1_state_timeline.py`、`p1_snapshot_timeline.py` 和同步读数测试 `p1_readout_inner_scroll.py` 还需要 `python -m pip install websocket-client`。部分测试可用 `--report` 显式检查留在本机的报告。Python 和这些测试工具不参与 EXE 运行。

### 从哪里改代码？

| 入口 | 负责的工作 |
| --- | --- |
| `src/main.rs`、`src/report.rs` | 命令行入口、共用分析流程、生成独立 HTML。 |
| `src/archive.rs`、`src/logs.rs`、`src/network.rs` | 读取归档、统一日志、信号与网络指标。 |
| `src/power.rs`、`src/power_merge.rs`、`src/awd.rs` | Powerlog 数据、校时、多库合并和基带历史分档。 |
| `src/tui.rs`、`src/tui/` | 终端表单、进度和结果界面。 |
| `web/schema.json`、`web/model.js` | 表字段、报告模型、时间关联和统计口径。 |
| `web/app.js`、`web/timeline.js` | 页面导航、时间线、同步读数、明细和导出。 |

[指标释义](docs/开发参考-指标释义.md)说明了主要字段与限制。代码注释请优先解释非直观的边界条件和原因；新增第三方代码或素材时，记录出处、版本和许可，并更新[第三方声明](THIRD_PARTY_NOTICES.md)。范围较大的改动宜拆成可以单独验证的提交。
