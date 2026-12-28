# 第三方组件与许可证

本页区分本项目源码、仓库里已有的第三方内容，以及构建 Windows EXE 时引入的依赖。依赖的许可证只适用于相应的第三方内容；本页不为本项目的原创代码授予许可。

## 随源代码保留的内容

- **Lucide 0.468.0**：使用 [Lucide 官方仓库的 SVG](https://github.com/lucide-icons/lucide/tree/0.468.0/icons)。Lucide 的 ISC 声明及 Feather 派生图标的 MIT 声明已保存在 [`web/icons.js`](web/icons.js)，随 EXE 和其生成的独立 HTML 一起嵌入。未使用 Apple SF Symbols。
- **macos-unifiedlogs 0.8.0**：[`src/logs.rs`](src/logs.rs) 中的日志文件遍历参考了 [Mandiant 的上游实现](https://github.com/mandiant/macos-unifiedlogs/blob/71e6b2fbd37648c1735f8c97cf648e021ba739f5/src/logarchive.rs)，增加了本项目的读取失败和格式检查计数。相应源码标注了出处和改动；[上游 Apache-2.0 原文](licenses/macos-unifiedlogs-0.8.0.txt)及其中的版权声明保留在仓库。

## Windows 构建的直接依赖

版本取自 `Cargo.lock`，许可证取自对应发行包的 Cargo 元数据。表中的 `OR` 表示可从所列许可中选择一种；发布时仍应核对上游实际随包提供的许可与声明文件。

| 上游 | 锁定版本 | 用途 | 许可证 |
| --- | --- | --- | --- |
| [anyhow](https://github.com/dtolnay/anyhow) | 1.0.102 | 错误与上下文 | MIT OR Apache-2.0 |
| [base64](https://github.com/marshallpierce/rust-base64) | 0.22.1 | Base64 编解码 | MIT OR Apache-2.0 |
| [chrono](https://github.com/chronotope/chrono) | 0.4.46 | 日期与时间 | MIT OR Apache-2.0 |
| [clipboard-win](https://github.com/DoumanAsh/clipboard-win) | 5.5.0 | Windows 剪贴板 | BSL-1.0（Boost Software License 1.0） |
| [crossterm](https://github.com/crossterm-rs/crossterm) | 0.28.1 | 终端输入与显示 | MIT |
| [flate2](https://github.com/rust-lang/flate2-rs) | 1.1.11 | gzip 解压 | MIT OR Apache-2.0 |
| [macos-unifiedlogs](https://github.com/mandiant/macos-unifiedlogs) | 0.8.0 | Apple 统一日志解析 | Apache-2.0 |
| [plist](https://github.com/ebarnard/rust-plist) | 1.11.0 | plist 文件解析 | MIT |
| [ratatui](https://github.com/ratatui/ratatui) | 0.29.0 | 终端界面 | MIT |
| [regex](https://github.com/rust-lang/regex) | 1.13.2 | 日志文本匹配 | MIT OR Apache-2.0 |
| [rusqlite](https://github.com/rusqlite/rusqlite) | 0.32.1 | 只读访问 Powerlog 数据库 | MIT |
| [serde_json](https://github.com/serde-rs/json) | 1.0.157 | 报告数据序列化 | MIT OR Apache-2.0 |
| [tar](https://github.com/composefs/tar-rs) | 0.4.47 | tar 归档读取 | MIT OR Apache-2.0 |
| [tempfile](https://github.com/Stebalien/tempfile) | 3.27.0 | 临时文件与目录 | MIT OR Apache-2.0 |
| [unicode-segmentation](https://github.com/unicode-rs/unicode-segmentation) | 1.14.0 | 路径编辑中的字符分割 | MIT OR Apache-2.0 |
| [unicode-width](https://github.com/unicode-rs/unicode-width) | 0.2.0 | 终端字符宽度 | MIT OR Apache-2.0 |

`rusqlite` 启用了 `bundled`，由 MIT 许可的 `libsqlite3-sys` 0.30.1 编译随包提供的 **SQLite 3.46.0**。SQLite 自身的交付代码由上游声明为[公有领域](https://www.sqlite.org/copyright.html)，这不改变 Rust 包装层的 MIT 许可。当前 gzip 后端为 `miniz_oxide`；仅出现在锁文件里的可选依赖，不一定参与此目标的构建。

## 发布前的许可核对

在仓库根目录按当前锁定版本查看实际 Windows 构建图：

```powershell
cargo tree --locked --target x86_64-pc-windows-msvc --edges normal,build --format '{p} | {l}'
```

这份构建图包含传递依赖和编译时组件，不能直接视为 EXE 的组件清单。当前图中没有发现声明为 GPL、AGPL、LGPL 或 MPL 的包。注意以下不同情形：

- **MIT、ISC 和 BSD 类**：分发相应内容时保留上游要求的版权和许可声明。仓库直接带有的 SVG 也属于分发内容。
- **Apache-2.0**：分发时附许可正文；保留适用的上游署名。如有修改的上游文件，标明修改；如该上游发行包附有适用的 `NOTICE`，随发布保留相应内容。
- **BSL-1.0 与 Zlib**：这是不同的宽松许可证。Boost 许可对仅以机器可执行代码分发的副本有声明例外；为了便于核对，发布声明仍可收录。Zlib 要求遵守其来源与修改声明条件，不能把上游代码声称为自己的原创。
- **复合表达式**：例如编译依赖 `unicode-ident` 的 `(MIT OR Apache-2.0) AND Unicode-3.0`，选择 MIT 或 Apache-2.0 后仍需核对其 Unicode 条款；不要把 `AND` 当作可选项。它主要由过程宏使用，不能据此认定最终 EXE 含有相同内容。
- **Windows 运行库**：`.cargo/config.toml` 启用了静态 MSVC CRT。微软运行库不属于本项目开源许可；发布 EXE 前按实际使用的 [Visual Studio 构建工具条款](https://visualstudio.microsoft.com/license-terms/)核对再分发权利。

本文件是来源索引，**不是发布版二进制的完整声明包**。发布 EXE 时，应针对该次构建整理随包分发的许可证正文、版权声明及适用的 `NOTICE`，与 EXE 一起提供。Python、Edge 和浏览器测试使用的 `websocket-client` 是开发工具，不随 EXE 或 HTML 分发。
