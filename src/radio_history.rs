use crate::quality::{Counts, Outcome};
use base64::{Engine, engine::general_purpose::STANDARD};
use serde_json::{Value, json};
use std::collections::BTreeMap;

pub(super) const UNLABELLED_MARKER: &str = "Svc=0x03(NAS) Ind MsgId=0x0051 Bin=[";
const START: &str = "Starting reporting";
const STOP: &str = "Stopping reporting";
const ISOLATION_NS: u64 = 2_100_000_000;

fn epoch_ns(time: f64) -> Option<i64> {
    (time > 0. && time < i64::MAX as f64).then_some(time as i64)
}

fn precise_ms(ns: i64) -> f64 {
    ns as f64 / 1e6
}

pub(super) fn reporting(
    category: &str,
    template: &str,
    message: &str,
    time: f64,
) -> Option<Result<Value, ()>> {
    let suffix = category.strip_prefix("sig.qmi.")?;
    let enabled = match message {
        START => true,
        STOP => false,
        _ if [template, message]
            .iter()
            .any(|s| s.starts_with(START) || s.starts_with(STOP)) =>
        {
            return Some(Err(()));
        }
        _ => return None,
    };
    Some((|| {
        if !suffix.bytes().all(|b| b.is_ascii_digit()) {
            return Err(());
        }
        let sim = suffix.parse::<u32>().map_err(|_| ())?;
        let ms = precise_ms(epoch_ns(time).ok_or(())?);
        Ok(json!([ms as i64, sim, enabled, ms]))
    })())
}

#[derive(Clone, Copy, PartialEq, Eq)]
struct Nr {
    rsrp: i16,
    rsrq: i16,
    snr_tenths: i16,
}

// Well-formed frames without a complete NR triple are out of scope, not corrupt.
fn decode_nr(bytes: &[u8]) -> Result<Option<Nr>, ()> {
    let mut payload = super::qmi_payload(bytes).ok_or(())?;
    if u16::from_le_bytes([bytes[1], bytes[2]]) as usize + 1 != bytes.len() || bytes[6] != 4 {
        return Err(());
    }
    let mut power_and_snr = None;
    let mut quality = None;
    while !payload.is_empty() {
        let header = payload.get(..3).ok_or(())?;
        let size = u16::from_le_bytes([header[1], header[2]]) as usize;
        let value = payload.get(3..3 + size).ok_or(())?;
        payload = &payload[3 + size..];
        match (header[0], size) {
            (0x17, 4) => {
                let pair = (super::short(value), super::short(&value[2..]));
                if power_and_snr.replace(pair).is_some_and(|p| p != pair) {
                    return Err(());
                }
            }
            (0x18, 2) => {
                let rsrq = super::short(value);
                if quality.replace(rsrq).is_some_and(|q| q != rsrq) {
                    return Err(());
                }
            }
            (0x17 | 0x18, _) => return Err(()),
            _ => {}
        }
    }
    Ok(match (power_and_snr, quality) {
        (Some((Some(rsrp), Some(snr_tenths))), Some(Some(rsrq))) if rsrp < 0 => Some(Nr {
            rsrp,
            rsrq,
            snr_tenths,
        }),
        _ => None,
    })
}

struct AtMillisecond {
    first_ns: i64,
    fields: Nr,
    messages: u64,
    conflict: bool,
}

#[derive(Default)]
pub(super) struct ExtraSignal {
    explicit: Vec<i64>,
    unlabelled: Vec<(i64, Nr)>,
    counts: Counts,
}

impl ExtraSignal {
    pub(super) fn explicit(&mut self, time: f64) {
        self.explicit.extend(epoch_ns(time));
    }

    pub(super) fn unlabelled(&mut self, time: f64, message: &str) {
        let decoded = (|| {
            let ns = epoch_ns(time).ok_or(())?;
            let (_, rest) = message.split_once(UNLABELLED_MARKER).ok_or(())?;
            let (encoded, _) = rest.split_once(']').ok_or(())?;
            let bytes = STANDARD.decode(encoded).map_err(|_| ())?;
            Ok(decode_nr(&bytes)?.map(|nr| (ns, nr)))
        })();
        match decoded {
            Ok(Some(point)) => self.unlabelled.push(point),
            Ok(None) => self.counts.add(Outcome::Skipped),
            Err(()) => self.counts.add(Outcome::Rejected),
        }
    }

    pub(super) fn finish(mut self) -> (Vec<Value>, Counts) {
        self.explicit.sort_unstable();
        self.explicit.dedup();
        let mut by_ms = BTreeMap::<i64, AtMillisecond>::new();
        for (ns, fields) in self.unlabelled {
            let i = self.explicit.partition_point(|&at| at < ns);
            let too_close = [i.checked_sub(1), Some(i)]
                .into_iter()
                .flatten()
                .filter_map(|j| self.explicit.get(j))
                .any(|at| ns.abs_diff(*at) <= ISOLATION_NS);
            if self.explicit.is_empty() || too_close {
                self.counts.add(Outcome::Skipped);
                continue;
            }
            let group = by_ms.entry(precise_ms(ns) as i64).or_insert(AtMillisecond {
                first_ns: ns,
                fields,
                messages: 0,
                conflict: false,
            });
            group.first_ns = group.first_ns.min(ns);
            group.messages += 1;
            group.conflict |= group.fields != fields;
        }

        let mut rows = Vec::new();
        for (ms, group) in by_ms {
            if group.conflict {
                self.counts.skipped += group.messages;
                continue;
            }
            let Nr {
                rsrp,
                rsrq,
                snr_tenths,
            } = group.fields;
            rows.push(json!([
                ms,
                rsrp,
                rsrq,
                f64::from(snr_tenths) / 10.,
                precise_ms(group.first_ns)
            ]));
            self.counts.add(Outcome::Accepted);
            self.counts.skipped += group.messages - 1;
        }
        (rows, self.counts)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn message(rsrp: i16, rsrq: i16, snr: i16) -> String {
        let mut frame = vec![1, 24, 0, 128, 3, 17, 4, 0, 0, 81, 0, 12, 0];
        frame.extend([0x17, 4, 0]);
        frame.extend(rsrp.to_le_bytes());
        frame.extend(snr.to_le_bytes());
        frame.extend([0x18, 2, 0]);
        frame.extend(rsrq.to_le_bytes());
        format!("{UNLABELLED_MARKER}{}]", STANDARD.encode(frame))
    }

    #[test]
    fn reporting_uses_only_exact_commands_and_an_explicit_numeric_subscription() {
        assert_eq!(
            reporting("sig.qmi.7", START, START, 1_234_500_000.),
            Some(Ok(json!([1234, 7, true, 1234.5])))
        );
        assert_eq!(
            reporting("sig.qmi.2", STOP, STOP, 1_234_600_000.),
            Some(Ok(json!([1234, 2, false, 1234.6])))
        );
        for (category, raw, rendered) in [
            ("sig.qmi.foo", START, START),
            ("sig.qmi.7.other", START, START),
            ("sig.qmi.1", START, "Starting reporting later"),
            ("sig.qmi.1", STOP, "<private>"),
        ] {
            assert_eq!(reporting(category, raw, rendered, 1e9), Some(Err(())));
        }
        assert_eq!(reporting("sig.qmi.1", "Polling", "Polling", 1e9), None);
        assert_eq!(reporting("set.bb", START, START, 1e9), None);
    }

    #[test]
    fn supplemental_points_use_exact_strict_distance_and_reject_conflicts() {
        let mut series = ExtraSignal::default();
        for t in [10_000_000_000., 1_000_250_000., 10_000_000_000.] {
            series.explicit(t);
        }
        let valid = message(-100, -11, 222);
        for t in [
            3_100_250_000., // Exactly 2100 ms from the early point.
            3_100_249_000., // Just inside, despite sharing a product millisecond.
            3_100_251_000., // Just outside, kept with precise time.
            6_000_200_000., // Conflicting records in one product millisecond.
            7_000_800_000., // Identical metrics in one product millisecond.
            7_000_100_000.,
            7_000_100_000.,
            7_900_000_000.,  // Exactly 2100 ms before the later point.
            12_099_999_000., // Just inside relative to the later point.
        ] {
            series.unlabelled(t, &valid);
        }
        series.unlabelled(6_000_300_000., &message(-101, -11, 222));
        series.unlabelled(4_000_000_000., &message(-100, i16::MIN, 222));
        series.unlabelled(4_100_000_000., &message(-100, -11, i16::MIN));
        series.unlabelled(4_200_000_000., &message(i16::MIN, -11, 222));
        series.unlabelled(4_300_000_000., &message(0, -11, 222));
        series.unlabelled(5_000_000_000., &format!("{UNLABELLED_MARKER}bad!]"));
        let (rows, counts) = series.finish();
        assert_eq!(
            rows,
            [
                json!([3100, -100, -11, 22.2, 3100.251]),
                json!([7000, -100, -11, 22.2, 7000.1]),
            ]
        );
        assert_eq!(
            (
                counts.seen(),
                counts.accepted,
                counts.rejected,
                counts.skipped
            ),
            (15, 2, 1, 12)
        );
    }

    #[test]
    fn supplemental_points_require_valid_framing_and_a_reference() {
        let message = message(-100, -11, -15);
        let mut bytes = STANDARD
            .decode(
                message
                    .strip_prefix(UNLABELLED_MARKER)
                    .unwrap()
                    .trim_end_matches(']'),
            )
            .unwrap();
        bytes[6] = 2; // Response flags in an apparent indication.
        assert!(decode_nr(&bytes).is_err());
        bytes[6] = 4;
        bytes[1] = 0;
        assert!(decode_nr(&bytes).is_err());

        let mut series = ExtraSignal::default();
        series.unlabelled(4_000_000_000., &message);
        let (rows, counts) = series.finish();
        assert!(rows.is_empty());
        assert_eq!((counts.seen(), counts.skipped), (1, 1));
    }
}
