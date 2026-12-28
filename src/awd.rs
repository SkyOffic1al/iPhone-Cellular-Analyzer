use crate::quality::Outcome;
use serde_json::{Value, json};

pub fn is_carrier(mid: u64) -> bool {
    matches!(mid, 816705 | 816654)
}

pub fn is_radio(mid: u64) -> bool {
    is_carrier(mid) || matches!(mid, 816697 | 816707 | 816656 | 816657 | 816664 | 816730)
}
fn var(b: &mut &[u8]) -> Option<u64> {
    let mut v = 0;
    for shift in (0..64).step_by(7) {
        let (&n, tail) = b.split_first()?;
        *b = tail;
        if shift == 63 && n > 1 {
            return None;
        }
        v |= ((n & 127) as u64) << shift;
        if n < 128 {
            return Some(v);
        }
    }
    None
}
fn field<'a>(b: &mut &'a [u8]) -> Option<(u64, Option<u64>, &'a [u8])> {
    let key = var(b)?;
    let id = key >> 3;
    if id == 0 {
        return None;
    }
    let n = match key & 7 {
        0 => return Some((id, Some(var(b)?), &[])),
        2 => usize::try_from(var(b)?).ok()?,
        1 => 8,
        5 => 4,
        _ => return None,
    };
    let (v, rest) = b.split_at_checked(n)?;
    *b = rest;
    Some((id, None, v))
}
use std::collections::{BTreeMap, BTreeSet};

pub fn payload(hex: &str, mid: u64) -> Option<Vec<u8>> {
    let bytes = hex.as_bytes();
    if bytes.is_empty() || !bytes.len().is_multiple_of(2) {
        return None;
    }
    let raw = bytes
        .chunks_exact(2)
        .map(|a| Some(((a[0] as char).to_digit(16)? * 16 + (a[1] as char).to_digit(16)?) as u8))
        .collect::<Option<Vec<_>>>()?;
    // Check every envelope before contributing anything to the report.
    let mut data = raw.as_slice();
    while !data.is_empty() {
        let (id, _, mut inner) = field(&mut data)?;
        if id != mid || inner.is_empty() {
            return None;
        }
        while !inner.is_empty() {
            field(&mut inner)?;
        }
    }
    Some(raw)
}

#[derive(Default)]
struct Entry {
    count: u64,
    first: Option<i64>,
    last: Option<i64>,
    fields: BTreeSet<u64>,
    children: BTreeSet<u64>,
    nested: BTreeSet<u64>,
}
#[derive(Default)]
pub struct Catalog(BTreeMap<(u64, bool), Entry>);
impl Catalog {
    pub fn finish(self, d: &mut Value) {
        for ((id, event), v) in self.0 {
            let list = |s: BTreeSet<u64>| {
                if s.is_empty() {
                    "—".to_owned()
                } else {
                    s.iter().map(u64::to_string).collect::<Vec<_>>().join(",")
                }
            };
            crate::push(
                d,
                "all",
                json!([
                    id,
                    if event { "事件" } else { "周期" },
                    v.count,
                    v.first,
                    v.last,
                    list(v.fields),
                    list(v.children),
                    list(v.nested)
                ]),
            )
        }
    }
    pub fn read(
        &mut self,
        d: &mut Value,
        mut data: &[u8],
        mid: u64,
        table: &str,
        stamp: Option<i64>,
    ) -> Outcome {
        let mut outcome = Outcome::Skipped;
        while !data.is_empty() {
            let (_, _, inner) = field(&mut data).expect("validated AWD payload");
            match self.message(d, mid, table, stamp, inner) {
                None | Some(Outcome::Rejected) => {
                    outcome = Outcome::Rejected;
                    break;
                }
                Some(Outcome::Accepted) => outcome = Outcome::Accepted,
                Some(Outcome::Skipped) => (),
            }
        }
        outcome
    }
    fn message(
        &mut self,
        d: &mut Value,
        mid: u64,
        table: &str,
        stamp: Option<i64>,
        mut inner: &[u8],
    ) -> Option<Outcome> {
        let mut child_count = 0;
        let mut nums = [None; 5];
        let summary = self.0.entry((mid, table == "Event")).or_default();
        summary.count += 1;
        if let Some(t) = stamp {
            summary.first = Some(summary.first.unwrap_or(t).min(t));
            summary.last = Some(summary.last.unwrap_or(t).max(t));
        }
        let mut bins = [None; 64];
        let mut carriers = vec![];
        while !inner.is_empty() {
            let (k, n, mut sub) = field(&mut inner)?;
            if n.is_some() {
                summary.fields.insert(k);
            }
            if !sub.is_empty() {
                child_count += 1;
                let mut v = [None; 6];
                while !sub.is_empty() {
                    let Some((key, x, _)) = field(&mut sub) else {
                        break;
                    };
                    summary.nested.insert(key);
                    if key < 6 {
                        v[key as usize] = x
                    }
                }
                if k == 3 && is_carrier(mid) {
                    carriers.push(v)
                }
                if k != 2 || !matches!(mid, 816707 | 816656 | 816657 | 816664 | 816730) {
                    continue;
                }
                let slot = bins.get_mut(v[1]? as usize)?;
                if slot.is_some() {
                    return None;
                }
                *slot = Some(v[2]?)
            } else if k < 5 {
                nums[k as usize] = n
            }
        }
        if table == "Periodic" {
            summary.children.insert(child_count);
        }
        if !is_radio(mid) {
            // A well-formed generic metric is recognized by the catalog even
            // when no dedicated cellular decoder is implemented for its ID.
            nums[1]?;
            return Some(Outcome::Skipped);
        }
        let t = nums[1].filter(|&t| t < 8_630_000_000_000_000)?;
        match mid {
            816697 => crate::push(d, "state", json!([t, nums[2]?, nums[3]?, nums[4]?])),
            816707 | 816656 | 816657 if bins[..12].iter().all(Option::is_some) => {
                let mut row = vec![json!(t), json!(mid), json!(nums[4]?)];
                row.extend(bins[..12].iter().map(|x| json!(x)));
                crate::push(
                    d,
                    if mid == 816707 { "nrhist" } else { "ltehist" },
                    Value::Array(row),
                )
            }
            816707 | 816656 | 816657 => return Some(Outcome::Rejected),
            816664 => crate::push(
                d,
                "acct",
                json!([
                    t,
                    nums[4]?,
                    bins[1],
                    bins[2],
                    bins[17],
                    bins[18],
                    bins[19],
                    bins[20],
                    bins[2]?.checked_add(bins[20]?)?,
                    stamp
                ]),
            ),
            816730 => crate::push(
                d,
                "time730",
                json!([
                    stamp,
                    bins.iter()
                        .flatten()
                        .try_fold(0u64, |a, x| a.checked_add(*x))?
                ]),
            ),
            _ if is_carrier(mid) => {
                let mut valid = false;
                let empty = carriers
                    .iter()
                    .filter(|c| c[4] != Some(0) && c[1..4] == [Some(0); 3])
                    .count();
                for c in carriers {
                    if c[4] == Some(0) && c[1]? > 0 {
                        crate::push(
                            d,
                            "carrier",
                            json!([
                                t,
                                mid,
                                if mid == 816705 { "NR" } else { "LTE" },
                                c[1],
                                c[3]?,
                                c[2],
                                empty
                            ]),
                        );
                        valid = true;
                    }
                }
                if !valid {
                    return Some(Outcome::Skipped);
                }
            }
            _ => return Some(Outcome::Skipped),
        }
        Some(Outcome::Accepted)
    }
}
#[test]
fn bounds() {
    assert_eq!(var(&mut &[0x81, 1][..]), Some(129));
    assert!(var(&mut &[255; 10][..]).is_none());
    assert!(payload("9ae48e03ff", 816707).is_none());
}
#[test]
fn multiple_messages_in_one_column() {
    let mut catalog = Catalog::default();
    let mut d = json!({});
    let raw = payload("0a0208010a020802", 1).unwrap();
    catalog.read(&mut d, &raw, 1, "Event", Some(1));
    catalog.finish(&mut d);
    assert_eq!(d["all"][0][2], 2)
}
