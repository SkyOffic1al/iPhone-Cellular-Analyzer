<p align="center">
  <img src="docs/assets/logo.svg" width="128" height="128" alt="蓝色制图网格上的白色蜂窝信号塔">
</p>

<h1 align="center">iPhone 蜂窝分析工具</h1>

<p align="center">
  <em>iPhone Cellular Analyzer</em>
</p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

<p align="center">
  <a href="#quick-start">下载和使用</a> &nbsp;·&nbsp;
  <a href="#preview">报告能看什么</a> &nbsp;·&nbsp;
  <a href="#build">从源码构建</a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md#简体中文">参与贡献</a>
</p>

<p align="center">
  <a href="#quick-start"><img src="https://img.shields.io/badge/%E5%B9%B3%E5%8F%B0-Windows%20x64%20%7C%20Linux%20x64-0969da" alt="适用平台：Windows x64 和 Linux x64"></a>
  <a href="#quick-start"><img src="https://img.shields.io/badge/macOS-%E5%BE%85%E9%AA%8C%E8%AF%81-d4a72c" alt="macOS：待验证"></a>
  <a href="#quick-start"><img src="https://img.shields.io/badge/%E7%8A%B6%E6%80%81-%E9%A2%84%E8%A7%88%E7%89%88-8250df" alt="开发预览版"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-MIT-2da44e" alt="MIT 许可证"></a>
</p>

这个工具用来查看 iPhone 诊断包里的蜂窝网络记录。把 `sysdiagnose.tar.gz` 交给它，就能在本机生成一份可以离线打开的 HTML 报告。

我本来是想像在其他手机平台上一样，随时看看手机的蜂窝网络状态，但在 iPhone 上没找到趁手的工具。后来发现 iOS 的诊断包里其实记了不少东西，就想试试能不能把有用的记录找出来，回头看看当时发生了什么。

这是一时兴起做的小项目，后面有空会慢慢更新。目前我只用自己的 **iPhone 17 Pro（中国联通）** 测过，还没有其他机型或运营商的样本可对照。报告能看到一些信号和网络切换记录，但诊断包只保留了部分历史，记录多久、记到什么都有限，有些地方会是空白。所以现在先放出预览版，供大家试用。

<a name="quick-start"></a>

## 下载和使用

登录 GitHub，打开 [Actions 构建页面](https://github.com/SkyOffic1al/iPhone-Cellular-Analyzer/actions/workflows/build.yml)，点进 `main` 上最近一次带有 **Artifacts** 的运行，在页面底部下载测试包。目前可下载 Windows x64 和 Linux x64；macOS 还没通过构建验证，暂时没有测试包。测试包保留 30 天。

1. 按 [Apple 的说明](https://developer.apple.com/feedback-assistant/profiles-and-logs/)获取 iPhone 的 sysdiagnose，保留原始 `.tar.gz`，不用解压诊断包。
2. 解压下载的测试包。Windows 可以把诊断包拖到 `iphone-cellular-analyzer.exe` 上，也可以双击程序后填入路径；Linux 在解压后的目录打开终端，运行 `./iphone-cellular-analyzer`，再按提示填入路径。
3. 用浏览器打开生成的 HTML。没有指定输出路径时，报告会保存在程序所在目录。

命令行用法见[使用指南](docs/使用指南.md#使用)。

<a name="preview"></a>

## 报告能看什么

报告分四页。诊断包里有对应记录时，可以看这些内容：

- 📱 **概览：** 确认诊断包是什么时候采集的，来自哪台 iPhone，以及它的 iOS 版本、运营商、SIM 和蜂窝接口信息。
- 📶 **蜂窝信号：** 按 SIM 查看 4G、5G 信号测量和制式切换记录，对照切换前后记录到的服务小区、频段和信道。
- ⚡ **网络性能：** 选一段时间对照上下行速率、流量和连接延迟（RTT），找出延迟偏高或有重传记录的连接。
- 🛠️ **基带诊断：** 查看基带活动、功率与能量估算，以及连接超时等异常通知。「数据质量」里可以看哪些来源有记录、哪些时段有空档。

🔎 **时间线和明细：** 可以缩放时间范围，点一下锁定读数，再对照这个时刻附近的其他轨道。也可以点开单条记录、筛选明细表，把筛选结果导出为 CSV。各项数据怎么来的，见[指标释义](docs/开发参考-指标释义.md)。

<p align="center">
  <a href="docs/assets/report-preview.webp?raw=true"><img src="docs/assets/report-thumbnail.webp" width="480" height="367" alt="蜂窝信号报告示例，显示历史信号分布和时间线"></a>
  <br><sub>示例使用合成数据，点图看完整长图。</sub>
</p>

<a name="build"></a>

## 从源码构建

安装 Rust stable。Windows x64 使用 MSVC 工具链、Visual Studio Build Tools 的 **使用 C++ 的桌面开发**工作负载和 Windows SDK；Linux 需要 C 编译工具（如 Ubuntu 的 `build-essential`）；macOS 需要 Xcode 命令行工具。在仓库根目录运行：

```powershell
cargo build --release --locked
cargo test --release --locked
```

构建产物：`target/release/iphone-cellular-analyzer`（Windows 带 `.exe` 后缀）。首次构建会下载依赖；缓存齐全后可加 `--offline`。测试使用合成数据，无需真实诊断包。浏览器验收和代码入口见[贡献指南](CONTRIBUTING.md#简体中文)。

## 贡献与许可

如果你在别的 iPhone、iOS 版本或运营商上试过，欢迎开 [Issue](https://github.com/SkyOffic1al/iPhone-Cellular-Analyzer/issues) 说说能看到哪些数据、哪里不对。写上机型、iOS 版本和运营商就有帮助，不用上传真实诊断包或报告。想改代码或文档，可以先看[贡献指南](CONTRIBUTING.md#简体中文)。

项目原创代码采用 [MIT 许可证](LICENSE)。第三方组件的出处和许可见[第三方声明](THIRD_PARTY_NOTICES.md)。
