use anyhow::{Result, ensure};
use flate2::read::MultiGzDecoder;
use regex::Regex;
use serde_json::{Value, json};
use std::{
    fs::File,
    io::{self, Read},
    path::{Path, PathBuf},
    time::{Duration, Instant},
};

struct ArchiveReader<F> {
    file: File,
    read: u64,
    size: u64,
    last_update: Instant,
    progress: F,
}

impl<F: FnMut(u64, u64)> Read for ArchiveReader<F> {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        let n = self.file.read(buf)?;
        self.read += n as u64;
        if n > 0
            && (self.read == self.size || self.last_update.elapsed() >= Duration::from_millis(100))
        {
            (self.progress)(self.read, self.size);
            self.last_update = Instant::now();
        }
        Ok(n)
    }
}

pub struct Unpacked {
    pub info: Value,
    pub has_logs: bool,
    pub powerlogs: Vec<PathBuf>,
}

pub fn unpack(path: &Path, dir: &Path, mut progress: impl FnMut(u64, u64)) -> Result<Unpacked> {
    let file = File::open(path)?;
    let size = file.metadata()?.len();
    let mut info = json!({"归档字节":size});
    progress(0, size);
    let mut tar = tar::Archive::new(MultiGzDecoder::new(ArchiveReader {
        file,
        read: 0,
        size,
        last_update: Instant::now(),
        progress,
    }));
    let mut total = 0;
    let tz = Regex::new(r"([+-])(\d\d)(\d\d)_iPhone")?;
    let mut root = None;
    let stamp = Regex::new(
        r"^sysdiagnose_(\d{4}\.\d\d\.\d\d_\d\d-\d\d-\d\d[+-]\d{4})_iPhone-OS_iPhone_[A-Za-z0-9]+$",
    )?;
    let mut sfa = 0;
    let mut has_logs = false;
    let mut powerlogs = Vec::new();
    for item in tar.entries()? {
        let mut e = item?;
        let name = String::from_utf8_lossy(&e.path_bytes()).to_string();
        let Some((prefix, n)) = name.split_once('/') else {
            continue;
        };
        if e.header().entry_type().is_dir() && n.trim_end_matches('/') == "system_logs.logarchive" {
            has_logs = true;
        }
        if !e.header().entry_type().is_file() {
            continue;
        }
        if n.contains("._") {
            continue;
        }
        let log = n.strip_prefix("system_logs.logarchive/");
        let db = n.starts_with("logs/powerlogs/powerlog_") && n.ends_with(".PLSQL");
        let network = matches!(
            n,
            "logs/Networking/ifconfig.txt"
                | "logs/Networking/netstat.txt"
                | "logs/Networking/skywalk.txt"
        );
        let ips = n.starts_with("crashes_and_spins/SFA-networking") && n.ends_with(".ips");
        if log.is_none()
            && !db
            && !network
            && !ips
            && !matches!(
                n,
                "logs/SystemVersion/SystemVersion.plist" | "ioreg/IODeviceTree.txt"
            )
        {
            continue;
        }
        ensure!(
            root.get_or_insert_with(|| prefix.to_string()) == prefix,
            "检测到多个诊断目录"
        );
        if info["capture"].is_null()
            && let Some(c) = stamp.captures(prefix)
            && let Ok(t) = chrono::DateTime::parse_from_str(&c[1], "%Y.%m.%d_%H-%M-%S%z")
        {
            info["capture"] = json!(t.timestamp_millis());
            info["file"] = json!(format!("{prefix}.tar.gz"));
        }
        if info["时区偏移分钟"].is_null()
            && let Some(c) = tz.captures(prefix)
        {
            let mins = c[2].parse::<i32>()? * 60 + c[3].parse::<i32>()?;
            if mins <= 840 && c[3].parse::<i32>()? < 60 {
                info["时区偏移分钟"] = json!(if &c[1] == "-" { -mins } else { mins });
            }
        }
        ensure!(e.size() <= 2_147_483_648, "单文件过大");
        total += e.size();
        ensure!(total <= 8_589_934_592, "解压数据超过 8 GiB");
        if network || ips {
            ensure!(e.size() <= 128 * 1024 * 1024, "网络快照过大");
            let out = if ips {
                sfa += 1;
                dir.join(format!("sfa{sfa}.ips"))
            } else {
                dir.join(n.rsplit('/').next().unwrap())
            };
            io::copy(&mut e, &mut File::create_new(out)?)?;
        } else if log.is_some() || db {
            ensure!(
                n.split('/').all(|s| !s.is_empty()
                    && !s.starts_with('.')
                    && !s.ends_with(['.', ' '])
                    && s.bytes()
                        .all(|b| b.is_ascii_alphanumeric() || b"-_. ".contains(&b))),
                "异常归档路径"
            );
            let out = if db {
                let path = dir.join(format!("powerlog-{}.db", powerlogs.len() + 1));
                powerlogs.push(path.clone());
                path
            } else {
                has_logs = true;
                dir.join(n)
            };
            std::fs::create_dir_all(out.parent().unwrap())?;
            io::copy(&mut e, &mut File::create_new(out)?)?;
        } else {
            ensure!(e.size() < 32_000_000, "元数据过大");
            let mut buf = vec![];
            e.read_to_end(&mut buf)?;
            if n.ends_with("plist") {
                if let Ok(p) = plist::Value::from_reader(io::Cursor::new(buf)) {
                    for (k, f) in [
                        ("系统", "ProductName"),
                        ("版本", "ProductVersion"),
                        ("构建", "ProductBuildVersion"),
                    ] {
                        info[k] = json!(
                            p.as_dictionary()
                                .and_then(|d| d.get(f))
                                .and_then(|x| x.as_string())
                        );
                    }
                }
            } else if let Some(m) =
                Regex::new(r"iPhone\d+,\d+")?.find(&String::from_utf8_lossy(&buf))
            {
                info["机型"] = json!(m.as_str());
                // Never use the user's personal device name as a product label.
                if let Some(product) = product(m.as_str()) {
                    info["产品"] = json!(product)
                }
            }
        }
    }
    io::copy(&mut tar.into_inner(), &mut io::sink())?;
    Ok(Unpacked {
        info,
        has_logs,
        powerlogs,
    })
}

fn product(model: &str) -> Option<&'static str> {
    Some(match model {
        "iPhone12,1" => "iPhone 11",
        "iPhone12,3" => "iPhone 11 Pro",
        "iPhone12,5" => "iPhone 11 Pro Max",
        "iPhone12,8" => "iPhone SE (2nd generation)",
        "iPhone13,1" => "iPhone 12 mini",
        "iPhone13,2" => "iPhone 12",
        "iPhone13,3" => "iPhone 12 Pro",
        "iPhone13,4" => "iPhone 12 Pro Max",
        "iPhone14,2" => "iPhone 13 Pro",
        "iPhone14,3" => "iPhone 13 Pro Max",
        "iPhone14,4" => "iPhone 13 mini",
        "iPhone14,5" => "iPhone 13",
        "iPhone14,6" => "iPhone SE (3rd generation)",
        "iPhone14,7" => "iPhone 14",
        "iPhone14,8" => "iPhone 14 Plus",
        "iPhone15,2" => "iPhone 14 Pro",
        "iPhone15,3" => "iPhone 14 Pro Max",
        "iPhone15,4" => "iPhone 15",
        "iPhone15,5" => "iPhone 15 Plus",
        "iPhone16,1" => "iPhone 15 Pro",
        "iPhone16,2" => "iPhone 15 Pro Max",
        "iPhone17,1" => "iPhone 16 Pro",
        "iPhone17,2" => "iPhone 16 Pro Max",
        "iPhone17,3" => "iPhone 16",
        "iPhone17,4" => "iPhone 16 Plus",
        "iPhone17,5" => "iPhone 16e",
        "iPhone18,1" => "iPhone 17 Pro",
        "iPhone18,2" => "iPhone 17 Pro Max",
        "iPhone18,3" => "iPhone 17",
        "iPhone18,4" => "iPhone Air",
        _ => return None,
    })
}
