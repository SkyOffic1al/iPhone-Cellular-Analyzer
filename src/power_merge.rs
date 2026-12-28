use crate::quality::{Counts, Outcome, Quality};
use rusqlite::types::ValueRef;
use std::{
    collections::HashMap,
    fs::File,
    hash::{BuildHasher, Hasher, RandomState},
    io::{self, Read},
    path::Path,
};

const BLOCK: usize = 64 * 1024;

pub(super) fn fingerprint(path: &Path, length: u64, seed: &RandomState) -> io::Result<u64> {
    let mut file = File::open(path)?;
    let mut hash = seed.build_hasher();
    let mut buffer = [0; BLOCK];
    for offset in (0..length).step_by(BLOCK) {
        let chunk = &mut buffer[..(length - offset).min(BLOCK as u64) as usize];
        file.read_exact(chunk)?;
        hash.write(chunk);
    }
    Ok(hash.finish())
}

pub(super) fn identical(a: &Path, b: &Path, length: u64) -> io::Result<bool> {
    let (mut a, mut b) = (File::open(a)?, File::open(b)?);
    let (mut left, mut right) = ([0; BLOCK], [0; BLOCK]);
    for offset in (0..length).step_by(BLOCK) {
        let n = (length - offset).min(BLOCK as u64) as usize;
        a.read_exact(&mut left[..n])?;
        b.read_exact(&mut right[..n])?;
        if left[..n] != right[..n] {
            return Ok(false);
        }
    }
    Ok(true)
}

pub(super) enum Decision {
    Include,
    Duplicate,
    Conflict,
}

#[derive(Default)]
pub(super) struct Excluded {
    duplicates: u64,
    conflicts: u64,
}

impl Excluded {
    pub(super) fn count(&mut self, decision: &Decision, counts: &mut Counts) -> bool {
        match decision {
            Decision::Include => return false,
            Decision::Duplicate => self.duplicates += 1,
            Decision::Conflict => self.conflicts += 1,
        }
        counts.add(Outcome::Skipped);
        true
    }

    pub(super) fn report(&self, quality: &mut Quality) {
        quality.powerlog_overlap(self.duplicates, self.conflicts);
    }
}

// Use exact source values, not the rounded timestamps or anonymized report rows.
pub(super) fn stamp(time: f64, calibrated: bool) -> Vec<u8> {
    let mut key = Vec::with_capacity(48);
    key.push(u8::from(calibrated));
    field(&mut key, ValueRef::Real(time));
    key
}

pub(super) fn field(key: &mut Vec<u8>, value: ValueRef<'_>) {
    match value {
        ValueRef::Null => key.push(0),
        ValueRef::Integer(x) => {
            key.push(1);
            key.extend(x.to_le_bytes());
        }
        // SQLite can report a whole number as either an integer or a real.
        ValueRef::Real(x)
            if (i64::MIN as f64..-(i64::MIN as f64)).contains(&x) && x == (x as i64) as f64 =>
        {
            field(key, ValueRef::Integer(x as i64));
        }
        ValueRef::Real(x) => {
            key.push(2);
            key.extend(x.to_le_bytes());
        }
        ValueRef::Text(x) | ValueRef::Blob(x) => {
            key.push(if matches!(value, ValueRef::Text(_)) {
                3
            } else {
                4
            });
            key.extend((x.len() as u64).to_le_bytes());
            key.extend(x);
        }
    }
}

#[derive(Default)]
struct Occurrences {
    file: usize,
    maximum: u64,
    current: u64,
}

#[derive(Default)]
pub(super) struct Merge {
    exact: HashMap<&'static str, HashMap<Vec<u8>, Occurrences>>,
    owners: HashMap<&'static str, HashMap<Vec<u8>, usize>>,
}

impl Merge {
    pub(super) fn check(
        &mut self,
        file: usize,
        stream: &'static str,
        key: Vec<u8>,
        bucket: Option<Vec<u8>>,
    ) -> Decision {
        let exact = self.exact.entry(stream).or_default();
        if let Some(bucket) = bucket {
            let owner = self
                .owners
                .entry(stream)
                .or_default()
                .entry(bucket)
                .or_insert(file);
            if *owner != file && !exact.contains_key(&key) {
                return Decision::Conflict;
            }
        }
        let count = exact.entry(key).or_default();
        if count.file != file {
            count.maximum = count.maximum.max(count.current);
            count.current = 0;
            count.file = file;
        }
        count.current += 1;
        if count.current <= count.maximum {
            Decision::Duplicate
        } else {
            Decision::Include
        }
    }
}
