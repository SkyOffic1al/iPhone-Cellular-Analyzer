# Contributing

[简体中文](CONTRIBUTING.zh-CN.md)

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

The [build workflow](.github/workflows/build.yml) builds and runs the Rust tests on Windows x64, Ubuntu 22.04 x64, and macOS 26 (Apple silicon and Intel). It runs on pushes to `main`, pull requests targeting `main`, or when triggered manually. On Linux and macOS it also uses a pseudo-terminal to test path pasting and report generation. Successful jobs on `main` upload the executable and license files as **Artifacts** for 30 days. The run summary records the commit and executable's SHA-256. The workflow doesn't create version tags or GitHub releases.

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
