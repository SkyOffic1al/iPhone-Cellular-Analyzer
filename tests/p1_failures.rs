#[path = "../src/failures.rs"]
mod failures;
#[allow(dead_code)]
#[path = "../src/quality.rs"]
mod quality;

use quality::{Counts, Outcome};
use serde_json::{Value, json};

fn push(data: &mut Value, key: &str, row: Value) {
    assert_eq!(key, "failures");
    data[key].as_array_mut().unwrap().push(row);
}

const NETWORK: &str = "com.apple.network";
const PATH_TEMPLATE: &str = "[C%{public}s %{public}s%{public}s %{public}s %{public}s (%{public}@)] event: %{public}s:%{public}s @%d.%03ds, uuid: %{public,uuid_t}.16P";
const ERROR_TEMPLATE: &str = "[C%{public}s %{public}s%{public}s %{public}s %{public}s (%{public}@)] event: %{public}s:%{public}s @%d.%03ds, error %{public}@";
const DENIED: &str = "[C99 failure-test.example:443 tcp, bundle: example.test (unsatisfied (Denied over cellular interface), interface: pdp_ip7[LTE], ipv6, uses cell)] event: path:unsatisfied @0.000s, uuid: 12345678-9abc-4def-8123-456789abcdef";
const TIMEOUT: &str = "[C7 192.0.2.1:42 quic-connection (satisfied (Path is satisfied), viable, interface: pdp_ip0[nr_sa_sub6], ipv4, dns, uses cell)] event: flow:disconnect @12.345s, error Operation timed out";

#[test]
fn accepts_only_fixed_whitelisted_output() {
    let mut data = json!({"failures":[],"event":[[0,"既有表"]],"dnsraw":[[0,128]]});
    let mut counts = Counts::default();
    for (t, template, message) in [
        (100, PATH_TEMPLATE, DENIED),
        (
            101,
            PATH_TEMPLATE,
            &DENIED.replace(
                "12345678-9abc-4def-8123-456789abcdef",
                "123456789ABC4DEF8123456789ABCDEF",
            ),
        ),
        (
            102,
            PATH_TEMPLATE,
            &DENIED.replace(
                "Denied over cellular interface",
                "Interface type 'cellular' is prohibited by parameters",
            ),
        ),
        (103, ERROR_TEMPLATE, TIMEOUT),
        (
            103,
            ERROR_TEMPLATE,
            &TIMEOUT.replace("Operation timed out", "Software caused connection abort"),
        ),
    ] {
        counts.add(
            failures::consume(&mut data, t, Some(NETWORK), "connection", template, message)
                .unwrap(),
        );
    }
    assert_eq!((counts.seen(), counts.accepted), (5, 5));
    assert_eq!(
        data,
        json!({"event":[[0,"既有表"]],"dnsraw":[[0,128]],"failures":[
            [100, null, "蜂窝路径受限", "系统报告蜂窝接口路径被拒绝", "NWPath", null],
            [101, null, "蜂窝路径受限", "系统报告蜂窝接口路径被拒绝", "NWPath", null],
            [102, null, "蜂窝路径受限", "系统连接参数禁止使用蜂窝接口", "NWPath", null],
            [103, null, "蜂窝连接超时", "系统记录经蜂窝接口的连接因超时断开", "NWConnection", null],
            [103, null, "蜂窝连接中止", "系统记录经蜂窝接口的连接被软件中止", "NWConnection", null]
        ]})
    );
}

#[test]
fn filters_duplicates_and_non_cellular_or_unconfirmed_candidates() {
    let mut data = json!({"failures":[]});
    let mut counts = Counts::default();
    for (index, (t, subsystem, category, template, message)) in [
        (1, "example.test", "connection", PATH_TEMPLATE, DENIED),
        (1, NETWORK, "resolver", ERROR_TEMPLATE, TIMEOUT),
        (1, NETWORK, "connection", "summary", DENIED),
        (
            1,
            NETWORK,
            "connection",
            PATH_TEMPLATE,
            &DENIED.replace("path:unsatisfied", "flow:start_connect"),
        ),
        (
            1,
            NETWORK,
            "connection",
            ERROR_TEMPLATE,
            &TIMEOUT.replace("flow:disconnect", "flow:start_connect"),
        ),
        (
            1,
            NETWORK,
            "connection",
            ERROR_TEMPLATE,
            &TIMEOUT.replace("interface: pdp_ip0[nr_sa_sub6]", "interface: en0[Wi-Fi]"),
        ),
        (
            1,
            NETWORK,
            "connection",
            ERROR_TEMPLATE,
            &TIMEOUT.replace("uses cell", "uses wifi"),
        ),
        (
            1,
            NETWORK,
            "connection",
            ERROR_TEMPLATE,
            &TIMEOUT.replace("Operation timed out", "Operation canceled"),
        ),
        (
            1,
            NETWORK,
            "connection",
            ERROR_TEMPLATE,
            &TIMEOUT.replace("Operation timed out", "unknown prefix Operation timed out"),
        ),
        (
            1,
            NETWORK,
            "connection",
            PATH_TEMPLATE,
            &DENIED.replace("Denied over cellular interface", "No network route"),
        ),
        (
            1,
            NETWORK,
            "connection",
            ERROR_TEMPLATE,
            &TIMEOUT.replace("12.345s", "<private>s"),
        ),
        (
            1,
            NETWORK,
            "connection",
            PATH_TEMPLATE,
            &DENIED.replace("12345678-9abc-4def-8123-456789abcdef", "<private>"),
        ),
        (
            1,
            NETWORK,
            "connection",
            PATH_TEMPLATE,
            &DENIED.replace("pdp_ip7[LTE]", "pdp_ip7unexpected"),
        ),
        (0, NETWORK, "connection", ERROR_TEMPLATE, TIMEOUT),
        (
            1,
            "com.apple.CommCenter",
            "cm.qmi.2",
            "getCellInfo",
            "Get Cell Info failed: Error in response with code 53",
        ),
        (
            1,
            "com.apple.CoreTelephony",
            "Client",
            "reestablish",
            "Connection interrupted. Attempting to reestablish connection",
        ),
    ]
    .into_iter()
    .enumerate()
    {
        if let Some(result) =
            failures::consume(&mut data, t, Some(subsystem), category, template, message)
        {
            assert!(
                !matches!(result, Outcome::Accepted),
                "unexpected accepted synthetic case {index}"
            );
            counts.add(result);
        }
    }
    assert_eq!((counts.seen(), counts.rejected, counts.skipped), (8, 4, 4));
    assert_eq!(data, json!({"failures":[]}));
}
