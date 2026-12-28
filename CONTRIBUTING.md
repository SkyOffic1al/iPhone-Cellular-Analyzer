# 参与贡献

文档修正、浏览器兼容问题、带合成数据的回归测试，都是适合入门的贡献。如果修改指标单位、区间归属、来源选择或匿名规则，建议先通过 GitHub Issue 讨论预期，避免不同日志口径混在一起。

## 提交 Issue 或 PR

1. **Issue**：写清楚程序版本或提交号、Windows 和浏览器版本、复现步骤、预期结果及实际结果。优先使用合成输入或不包含真实设备与时间的示例。
2. **分支**：Fork 仓库后，在自己的分支上修改；一次 PR 聚焦一个问题。
3. **PR**：说明改了什么、为什么改、跑过哪些测试。网页改动可附合成报告截图；解析与统计改动请说明来源、单位、空值处理和原始记录是否仍可追溯。

真实的 sysdiagnose、日志、SQLite 数据库、HTML 报告和 CSV 不进入 Git，也不要附到 Issue 或 PR。带实际数据的截图同样需要留在本地。

## 构建和验收

在 Windows x64 上使用 Rust stable 的 MSVC 工具链和 Visual Studio Build Tools 的 C++ 桌面开发组件。在仓库根目录运行：

```powershell
cargo fmt --check
cargo test --release --locked
cargo build --release --locked
```

构建依赖缓存完成后可加 `--offline`；CLI 与 TUI 的整包测试使用测试程序现场生成的归档，不需要私人样本。

[Windows x64 工作流](.github/workflows/windows.yml) 在推送 `main`、向 `main` 提交 PR 或从 GitHub Actions 手动运行时，在 GitHub 的 Windows 运行器上编译并运行 Rust 测试。来自 `main` 的推送或手动运行成功后，会把 EXE 和许可证文件打包上传到该次运行的 **Artifacts**，保留 30 天。测试包使用固定名称 `iphone-cellular-analyzer-windows-x64-preview`，运行摘要记录提交号和 EXE 的 SHA-256，便于区分每次构建。工作流不创建版本标签或正式 Release。

修改网页时，使用 Python 3.10+ 及本机 Edge 或 Chromium 执行相关脚本。例如：

```powershell
python -B tests/p1_report_copy.py
python -B tests/p1_timeline.py
python -B tests/p1_radio_overview.py
```

测试通常会自动找到 Edge；非默认安装可传 `--browser`。`p1_source_help.py`、`p1_state_timeline.py`、`p1_snapshot_timeline.py` 和读数面板的 CDP 测试还需要 `python -m pip install websocket-client`。部分测试支持 `--report` 检查留在本机的真实报告。Python 和这些测试工具不参与 EXE 运行。

## 从哪里改代码？

| 入口 | 负责的工作 |
| --- | --- |
| `src/main.rs`、`src/report.rs` | 命令行入口、共用分析流程、生成独立 HTML。 |
| `src/archive.rs`、`src/logs.rs`、`src/network.rs` | 读取归档、统一日志、信号与网络指标。 |
| `src/power.rs`、`src/power_merge.rs`、`src/awd.rs` | Powerlog 数据、校时、多库合并和基带历史分档。 |
| `src/tui.rs`、`src/tui/` | Windows 终端表单、进度和结果界面。 |
| `web/schema.json`、`web/model.js` | 表字段、报告模型、时间关联和统计口径。 |
| `web/app.js`、`web/timeline.js` | 页面导航、时间线、同步读数、明细和导出。 |

[指标释义](docs/开发参考-指标释义.md)说明了主要字段与限制。代码注释请优先解释非直观的边界条件和原因；新增第三方代码或素材时，记录出处、版本和许可，并更新[第三方声明](THIRD_PARTY_NOTICES.md)。范围较大的改动宜拆成可以单独验证的提交。
