use crate::{push, quality::Outcome};
use regex::Regex;
use serde_json::{Value, json};
use std::sync::LazyLock;

const PATH_TEMPLATE: &str = "[C%{public}s %{public}s%{public}s %{public}s %{public}s (%{public}@)] event: %{public}s:%{public}s @%d.%03ds, uuid: %{public,uuid_t}.16P";
const ERROR_TEMPLATE: &str = "[C%{public}s %{public}s%{public}s %{public}s %{public}s (%{public}@)] event: %{public}s:%{public}s @%d.%03ds, error %{public}@";

static CELLULAR_PATH: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r" \((unsatisfied|satisfied) \(([^()\r\n]+)\), (?:viable, )?interface: pdp_ip[0-9]+\[[a-zA-Z0-9_]+\](, [^\r\n]+)\z").unwrap()
});
static PATH_SUFFIX: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"\A[0-9]+\.[0-9]{3}s, uuid: (?:[[:xdigit:]]{32}|[[:xdigit:]]{8}(?:-[[:xdigit:]]{4}){3}-[[:xdigit:]]{12})\z",
    )
    .unwrap()
});
static ERROR_SUFFIX: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"\A[0-9]+\.[0-9]{3}s, error ([^\r\n]+)\z").unwrap());

// Measure explicit network-framework events only. Flow start, protocol-level
// echoes and changing connection state can carry the same path or error text.
pub(super) fn consume(
    data: &mut Value,
    t: i64,
    subsystem: Option<&str>,
    category: &str,
    template: &str,
    message: &str,
) -> Option<Outcome> {
    if subsystem != Some("com.apple.network") || category != "connection" {
        return None;
    }
    let path_event = match template {
        PATH_TEMPLATE => true,
        ERROR_TEMPLATE => false,
        _ => return None,
    };
    if !message.starts_with("[C") || !message.contains(", interface: pdp_ip") {
        return None;
    }
    let (path, event) = message.rsplit_once(")] event: ")?;
    let marker = if path_event {
        "path:unsatisfied @"
    } else {
        "flow:disconnect @"
    };
    let suffix = event.strip_prefix(marker)?;
    let Some(path) = CELLULAR_PATH.captures(path) else {
        return Some(Outcome::Rejected);
    };
    if !path[3]
        .split(", ")
        .any(|attribute| attribute == "uses cell")
    {
        return Some(Outcome::Skipped);
    }
    let (kind, detail, source) = match (path_event, &path[1]) {
        (true, "unsatisfied") => {
            if !PATH_SUFFIX.is_match(suffix) {
                return Some(Outcome::Rejected);
            }
            let detail = match &path[2] {
                "Interface type 'cellular' is prohibited by parameters" => {
                    "系统连接参数禁止使用蜂窝接口"
                }
                "Denied over cellular interface" => "系统报告蜂窝接口路径被拒绝",
                _ => return Some(Outcome::Skipped),
            };
            ("蜂窝路径受限", detail, "NWPath")
        }
        (false, "satisfied") => {
            let Some(error) = ERROR_SUFFIX.captures(suffix) else {
                return Some(Outcome::Rejected);
            };
            let (kind, detail) = match &error[1] {
                "Operation timed out" => ("蜂窝连接超时", "系统记录经蜂窝接口的连接因超时断开"),
                "Software caused connection abort" => {
                    ("蜂窝连接中止", "系统记录经蜂窝接口的连接被软件中止")
                }
                _ => return Some(Outcome::Skipped),
            };
            (kind, detail, "NWConnection")
        }
        _ => return Some(Outcome::Skipped),
    };
    if t <= 0 {
        return Some(Outcome::Rejected);
    }
    push(
        data,
        "failures",
        json!([t, null, kind, detail, source, null]),
    );
    Some(Outcome::Accepted)
}
