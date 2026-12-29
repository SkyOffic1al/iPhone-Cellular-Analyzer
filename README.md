<p align="center">
  <img src="docs/assets/logo.svg" width="128" height="128" alt="White cellular tower on a blue grid">
</p>

<h1 align="center">iPhone Cellular Analyzer</h1>

<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="#quick-start">Download and use</a> &nbsp;·&nbsp;
  <a href="#preview">What's in the report</a> &nbsp;·&nbsp;
  <a href="#build">Build from source</a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

<p align="center">
  <a href="#quick-start"><img src="https://img.shields.io/badge/Platforms-Windows%20x64%20%7C%20Linux%20x64-0969da" alt="Platforms: Windows x64 and Linux x64"></a>
  <a href="#quick-start"><img src="https://img.shields.io/badge/macOS-pending-d4a72c" alt="macOS: pending verification"></a>
  <a href="#quick-start"><img src="https://img.shields.io/badge/Status-Preview-8250df" alt="Development preview"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-2da44e" alt="MIT License"></a>
</p>

This tool reads cellular network records from an iPhone `sysdiagnose.tar.gz` and turns them into an HTML report you can open offline. All processing happens on your computer.

I wanted to see what my phone's cellular connection was doing in real time, much like I could on other mobile platforms. I couldn't find an iPhone tool that did what I wanted, but iOS keeps quite a bit of information in its diagnostic archives. I started this project to see what I could pull out of those logs and use to look back at what happened.

I started it on a whim and will keep working on it as time allows. So far I've only tested it on my own **iPhone 17 Pro on China Unicom**, with no other devices or carriers to compare against. I can see some useful records, such as signal strength and network switches, but how far back the logs go and what they capture varies. Some parts of the report may be blank. For now, this is a preview for anyone who wants to try it.

<a name="quick-start"></a>

## Download and use

Sign in to GitHub and open the [Actions build page](https://github.com/SkyOffic1al/iPhone-Cellular-Analyzer/actions/workflows/build.yml). Open a recent run on `main` that lists **Artifacts**, then download the package for your platform at the bottom of the page. Windows x64 and Linux x64 previews are available. The macOS builds are still unverified and there is no Mac download yet. Artifacts are kept for 30 days.

1. Follow [Apple's instructions](https://developer.apple.com/feedback-assistant/profiles-and-logs/) to collect a sysdiagnose from your iPhone. Keep the `.tar.gz` as it is.
2. Extract the tool you downloaded. On Windows, drag the diagnostic archive onto `iphone-cellular-analyzer.exe`, or double-click the program and enter the archive path. On Linux, open a terminal in the extracted folder, run `./iphone-cellular-analyzer`, and enter the path when prompted.
3. Open the generated HTML report in a browser. If you leave the output path blank, the report is saved beside the executable.

The program and report currently use Simplified Chinese. See the [usage guide (Chinese)](docs/使用指南.md#使用) for command-line examples.

<a name="preview"></a>

## What's in the report

The report has four pages. Here's what you can look up when the archive contains the relevant records:

- 📱 **Overview:** See when the archive was collected, which iPhone and iOS version it came from, and which carrier, SIM subscriptions, and cellular interfaces were recorded.
- 📶 **Cellular signal:** Follow 4G and 5G signal measurements by SIM. Look up network switches and compare the recorded serving cell, band, and channel around them.
- ⚡ **Network performance:** Compare upload and download rates, data traffic, and connection latency (RTT) over a time range. See which connections had the highest latency or reported retransmissions.
- 🛠️ **Baseband diagnostics:** Review baseband activity, power and energy estimates, and notices such as connection timeouts. The data quality section shows which sources were available and where records are missing.

🔎 **Timeline and records:** Zoom in on a time range, click to lock a reading, and compare tracks around that time. You can open individual records, filter the detail tables, and export the filtered results to CSV. See the [metric reference (Chinese)](docs/开发参考-指标释义.md) for how the numbers are derived.

<p align="center">
  <a href="docs/assets/report-preview.webp?raw=true"><img src="docs/assets/report-thumbnail.webp" width="480" height="367" alt="Example cellular report showing the signal history and timeline"></a>
  <br><sub>The example uses synthetic data. Click the image for the full screenshot.</sub>
</p>

<a name="build"></a>

## Build from source

Install stable Rust. On Windows x64, use the MSVC toolchain and install the **Desktop development with C++** workload in Visual Studio Build Tools, along with a Windows SDK. On Linux, install a C compiler and build tools (for example, `build-essential` on Ubuntu). On macOS, install the Xcode Command Line Tools.

From the repository root:

```sh
cargo build --release --locked
cargo test --release --locked
```

The executable is at `target/release/iphone-cellular-analyzer` (`.exe` on Windows). The first build downloads dependencies. Once they are cached, you can add `--offline`. Tests use synthetic data, so you don't need a real diagnostic archive to run them. See the [contribution guide](CONTRIBUTING.md) for browser tests and an overview of the code.

## Contributing and license

If you try it with a different iPhone, iOS version, or carrier, feel free to [open an issue](https://github.com/SkyOffic1al/iPhone-Cellular-Analyzer/issues) and describe what showed up or what didn't work. The phone model, iOS version, and carrier are helpful. Please keep real diagnostic archives and reports on your own device. If you'd like to change the code or docs, start with the [contribution guide](CONTRIBUTING.md).

The project's own code is under the [MIT License](LICENSE). See the [third-party notices (Chinese)](THIRD_PARTY_NOTICES.md) for dependency and asset licenses.
