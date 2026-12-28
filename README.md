<p align="center">
  <img src="docs/assets/logo.svg" width="128" height="128" alt="蓝色制图网格上的白色蜂窝信号塔">
</p>

<h1 align="center">iPhone 蜂窝分析</h1>

<p align="center">
  <em>iPhone Cellular Analyzer</em><br>
  <strong>📶 掉了一格？查查历史记录。</strong><br>
  把 iPhone 的诊断包变成一份可交互、可离线查看的蜂窝网络报告。
</p>

<p align="center">
  <img src="docs/assets/badges.svg" width="348" height="28" alt="Windows / Linux / macOS · 离线报告 · 开发预览">
</p>

<p align="center">
  <a href="#preview">报告预览</a> &nbsp;·&nbsp;
  <a href="#quick-start">快速开始</a> &nbsp;·&nbsp;
  <a href="#build">从源码构建</a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md">参与贡献</a>
</p>

---

<a name="preview"></a>

## 🔎 5G 是什么时候切到 4G 的？

在时间线上框选那段时间，点击锁定切换时刻，再对照当时的信号、服务小区、速率与延迟。想核对读数？从图表跳到对应记录，还可以筛选明细、导出 CSV。

<p align="center">
  <a href="docs/assets/report-preview.webp?raw=true"><img src="docs/assets/report-thumbnail.webp" width="480" height="367" alt="蜂窝信号页缩略图：新版信号塔标志、历史信号分布和同步时间线。点击查看完整长图"></a>
  <br><sub>合成数据演示 · 点击图片查看完整高清长图</sub>
</p>

## 📊 一份报告，四个视角

| 页面 | 先看什么 | 能对照哪些记录 |
| :--- | :--- | :--- |
| 🧭 **概览** | 这份包来自哪台设备？ | 机型、iOS、基带版本、运营商和蜂窝接口 |
| 📡 **蜂窝信号** | 哪段信号变弱或发生切换？ | NR/LTE 信号、历史分档、服务小区、频段和语音注册 |
| ⚡ **网络性能** | 网速和延迟在哪段发生变化？ | 上下行速率、流量、连接延迟、重传和进程流量 |
| 🛠️ **基带诊断** | 当时的基带状态如何？ | 状态变化、异常通知、模型功率、能量和数据覆盖 |

想弄清图上某个数字怎么来的？看[使用指南](docs/使用指南.md)和[指标释义](docs/开发参考-指标释义.md)。

<a name="quick-start"></a>

## 🚀 快速开始

**`sysdiagnose.tar.gz` → 本地分析程序 → 单文件 HTML 报告**

1. **拿到诊断包。** 在 [Apple 的诊断日志说明](https://developer.apple.com/feedback-assistant/profiles-and-logs/)中查找 **Sysdiagnose for iOS/iPadOS**。保留原始 `.tar.gz`，无需解压。
2. **运行分析程序。** Windows 10/11 x64 可以双击 `iphone-cellular-analyzer.exe`，或把归档直接拖到 EXE 上。Linux 和 macOS 在解压后的目录打开终端，运行 `./iphone-cellular-analyzer`。在终端表单中填入归档路径，再按 `Enter`。输出路径留空时，报告保存在程序所在目录。
3. **打开报告。** 用现代浏览器打开生成的 HTML。分析和查看都在本机完成，无需 Python、Node.js、数据库服务或 Web 服务器。

> [!TIP]
> **下载测试版：** 登录 GitHub，打开 [Actions → Windows, Linux and macOS](https://github.com/SkyOffic1al/iPhone-Cellular-Analyzer/actions/workflows/windows.yml)，选择 `main` 上最近一次成功运行，在页面下方 **Artifacts** 选择对应平台的测试包：`windows-x64`、`linux-x64`（Ubuntu 22.04 环境构建）、`macos-arm64`（Apple 芯片）或 `macos-x64`（Intel）。解压后运行，测试包保留 30 天。

<details>
<summary>⌨️ 命令行用法</summary>

```powershell
.\iphone-cellular-analyzer.exe ".\diagnose.tar.gz" ".\report.html"
```

Linux 和 macOS：

```sh
./iphone-cellular-analyzer ./diagnose.tar.gz ./report.html
```

一次分析一个包。指定的输出目录须已存在，已有文件不会被覆盖。

</details>

<a name="build"></a>

## 🧰 从源码构建

安装 Rust stable。Windows x64 使用 MSVC 工具链、Visual Studio Build Tools 的 **使用 C++ 的桌面开发**工作负载和 Windows SDK；Linux 需要 C 编译工具（如 Ubuntu 的 `build-essential`）；macOS 需要 Xcode 命令行工具。在仓库根目录运行：

```powershell
cargo build --release --locked
cargo test --release --locked
```

构建产物：`target/release/iphone-cellular-analyzer`（Windows 带 `.exe` 后缀）。首次构建会下载依赖；缓存齐全后可加 `--offline`。测试使用合成数据，无需真实诊断包。浏览器验收和代码入口见[贡献指南](CONTRIBUTING.md)。

## 🔒 隐私与适用范围

> [!IMPORTANT]
> **请把真实诊断包和报告留在本机。** 程序以只读方式处理归档。报告即使对部分标识做了匿名化，仍可能包含真实时间、机型、运营商、信道和流量。GitHub 上的示例、Issue 和 PR 请使用合成数据。

- **分析范围：** 聚焦 iPhone 蜂窝网络，一包一报告。目前不分析 Wi-Fi、蓝牙，也不支持跨包对比。
- **读数限制：** 可见指标取决于机型、iOS 和日志覆盖。空白表示缺少可用记录，不能读成零或「没有发生」。
- **发布状态：** 独立项目，与 Apple 无关联。当前提供开发测试包，尚无正式版。

## 🤝 贡献与许可

欢迎用合成数据报告问题、改进文档或补充测试。复现时注明测试包对应的提交号、操作步骤、预期和实际结果。详见[贡献指南](CONTRIBUTING.md)。

项目原创代码采用 [MIT 许可证](LICENSE)。第三方组件的出处和许可见[第三方声明](THIRD_PARTY_NOTICES.md)。
