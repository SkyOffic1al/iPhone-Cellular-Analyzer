"""Run offline browser assertions: python tests/p0_quality_browser.py [-v].

Optional: EDGE_BINARY selects the Edge binary. P0_QUALITY_OLD_REPORT selects a
legacy standalone report for the integration test. Temporary files stay in target/.
"""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from report_assets import page as report_page


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
TARGET = ROOT / "target"
RESULT = re.compile(rb'<output id="p0-quality-result">([^<]+)</output>')


def read(path):
    return path.read_text(encoding="utf-8")


def edge_binary():
    if path := os.environ.get("EDGE_BINARY"):
        return path
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            path = Path(base) / "Microsoft/Edge/Application/msedge.exe"
            if path.is_file():
                return str(path)
    return shutil.which("msedge") or shutil.which("microsoft-edge")


def report_json(value):
    return json.dumps(value, ensure_ascii=False).replace("<", r"\u003c")


SOURCE_FIXTURE = {"version": 1, "sources": [
    {"id": "ok", "name": "<b>精细信号&接口</b>", "status": "ok", "seen": 8,
     "accepted": 6, "rejected": 0, "skipped": 2, "unit": "<i>条消息</i>", "note": "<u>统计范围</u>"},
    {"id": "missing", "name": "缺失源", "status": "missing", "unit": "行", "seen": None},
    {"id": "empty", "name": "空源", "status": "empty", "unit": "行", "seen": 0,
     "accepted": 0, "rejected": 0, "skipped": 0},
    {"id": "partial", "name": "部分源", "status": "partial", "unit": "行", "seen": 7,
     "accepted": 3, "rejected": 2, "skipped": 1},
    {"id": "error", "name": "失败源", "status": "error", "unit": "行", "note": "格式错误"},
    {"id": "unsupported", "name": "不支持源", "status": "unsupported", "note": "格式不支持"},
    {"id": "unknown", "name": "未知源", "status": "unrecognized"},
]}


def fixture():
    t = 1_700_000_000_000
    return {
        "info": {"时区偏移分钟": 0, "internet": "蜂窝接口"},
        "quality": SOURCE_FIXTURE,
        "signal": [
            [t+121000, 1, "NR", -100, 8, -8, None],  # intentionally unsorted
            [t, 1, "NR", -100, 0, -8, None], [t, 1, "NR", -100, 0, -8, None],
            [t, 1, "LTE", -100, 0, -8, 0], [t+60000, 1, "NR", -100, None, -8, None],
            [t+200000, 1, "NR", -100, -3276.8, -8, None],
            [t+1000, 2, "LTE", -100, None, -8, -70], [t+65000, 2, "LTE", -100, -4, -8, -69],
            [t+170, 3, "NR", -100, -8, -8, None], [t, None, "NR", -100, -8, -8, None],
        ],
        "speed": [
            [t+61000, 10, 5, 0], [t+59000, 4, 1, 0], [t+61000, 10, 5, 0], [t+61000, 10, 6, 0],
            [t+62000, 30, 0, 0], [t+120000, 3, 0, 1], [t+125000, 20, 0, 3],
            [t+145000, 10, 0, 0], [t+220000, 0, 6, 0], [t+185000, 30, 8, 0],
        ],
        "pcc": [[t,"NR",3500,20,3500,20], [t+1,"NR",None,0,3500,20], [t+2,"NR",0,None,3500,20]],
        "flow": [
            [t,"LTE","TCP",None,0,0,0,None], [t,"LTE","UDP",None,None,4294967295,0,None],
            [t+2,"LTE","QUIC",None,35,None,25,0], [t+3,"LTE","TCP",None,4294967295,5,11,None],
            [t+4,"LTE","QUIC",None,-2,-1,12,4294967295],
        ],
        "state": [[t,2,1,1], [t+1000,1,2,1000], [t+2001,2,1,1000],
                  [t+3000,1,2,400], [t+4000,2,1,1000], [t+6000,1,2,2000], [t+6000,1,3,2000]],
        "acct": [[t+2001,2001,0,0,0,0,0,0,998,1], [t+2001,2001,0,0,0,0,0,0,997,2],
                 [t+2001,2400,0,0,0,0,0,0,1000,3], [t+3000,3000,0,0,0,0,0,0,1400,4],
                 [t+6000,3000,0,0,0,0,0,0,2000,5]],
        "up": [[t,"NR",16,24,0.016,0.024], [t+2,"NR",16,0,0.016,0], [t+4,"NR",16,0,0.016,0]],
        "setting": [[t,"NR",2000,3000,0.002,0.003], [t+3,"NR",3000,0,0.003,0]],
        "usage": [[t,"蜂窝接口",5,10], [t+1,"蜂窝接口",6,8], [t+2,"蜂窝接口",1,2], [t+3,"蜂窝接口",3,4]],
    }


def gap_pages_fixture():
    start = 1_700_000_000_000
    times = [start]
    for seconds in range(61, 84):
        times.append(times[-1] + seconds * 1000)
    signal = [
        [t, 0, "LTE", None, None, None, -70] if i % 2 else [t, 0, "NR", None, 0, None, None]
        for i, t in enumerate(times)
    ] + [
        [start + 30000, 0, "NR", -32768, -3276.8, None, None],
        [start + 31000, 0, "LTE", None, None, None, None],
        [start + 32000, None, "NR", -100, None, None, None],
        [start + 33000, -1, "NR", -100, None, None, None],
        [start + 34000, "0", "NR", -100, None, None, None],
        [None, 0, "NR", -100, None, None, None],
    ]
    zero, positive, missing = [0] * 6, [0, 0, 0, 0, 2, 0], [None] + [0] * 5
    bins = [(positive, positive), (positive, zero), (zero, positive), (zero, zero),
            (missing, positive), (zero, missing), (missing, missing)]
    # Keep every weight and duration used by the quality counts. Place two
    # valid windows at the edges of the wireless comparison period.
    ends = [start, times[-1], *(start + 1000 * i for i in range(3, 8))]
    return {
        "info": {"capture": times[-1], "时区偏移分钟": 0},
        "signal": signal,
        "extraSignal": [[start + 35000, -100, -10, 5]],
        "speed": [[start-1000, 3, 9, 0], [start, 5, 5, 0], [start, 5, 8, 0],
                  [start+56000, 5, 0, 9], [start+58000, 5, 6, 0], [start+66000, 3, 0, 0]],
        "nrhist": sorted([[end, 816707, 1000, *idle, *connected] for end, (idle, connected) in zip(ends, bins)]
                         + [[start + 8000, 816707, 0, *positive, *positive]]),
    }


JS_HELPERS = r"""
function p0Assert(test, message) { if (!test) throw new Error(message); }
function p0Find(section, label, name) {
  const table = section.querySelector(`table[aria-label="${label}"]`);
  if (!table) throw new Error(`Missing table: ${label}`);
  const row = [...table.tBodies[0].rows].find(r => r.cells[0].textContent === name);
  if (!row) throw new Error(`Missing row: ${name}`);
  return [...row.cells].slice(1).map(cell => cell.textContent.trim());
}
function p0Eq(actual, expected, message) {
  p0Assert(JSON.stringify(actual) === JSON.stringify(expected), `${message}: ${JSON.stringify(actual)}`);
}
function p0Finish(value) { document.getElementById('p0-quality-result').textContent = value; }
"""


JS_SYNTHETIC = r"""
try {
  const mount = document.getElementById('mount');
  const snapshot = JSON.stringify(D);
  mount.innerHTML = qualitySection();
  const root = document.getElementById('quality');
  p0Eq(JSON.stringify(D), snapshot, 'no report model mutation');
  p0Eq(root.querySelectorAll('details[open]').length, 0, 'progressive disclosure');
  const first = root.querySelector('summary');
  first.click();
  p0Assert(first.parentElement.open, 'native details control');
  const field = (name) => p0Find(root, '关键指标可用率', name);
  p0Eq(field('NR SNR'), ['5', '7', '7', '71.43%', '空值 1 · 无效哨兵 1 · 含有效 0 2'], 'NR SNR');
  p0Eq(field('LTE SNR'), ['2', '3', '3', '66.67%', '空值 1 · 含有效 0 1'], 'LTE SNR');
  p0Eq(field('RSSI（精细信号）'), ['3', '10', '3', '100%', '不适用 7 · 含有效 0 1'], 'NR RSSI excluded');
  p0Eq(field('PCC 上行频率'), ['1', '3', '3', '33.33%', '空值 1 · 0（不计） 1'], 'PCC frequency');
  p0Eq(field('PCC 上行带宽').slice(0, 4), ['1', '3', '3', '33.33%'], 'PCC bandwidth');
  p0Eq(field('有效 RTT'), ['1', '5', '5', '20%', '空值 1 · 无效哨兵 1 · 0（不计） 1 · 其他无效 1'], 'RTT');
  p0Eq(field('DNS 耗时'), ['2', '5', '5', '40%', '空值 1 · 无效哨兵 1 · 其他无效 1 · 含有效 0 1'], 'DNS');
  p0Eq(field('TLS 1.3 耗时'), ['1', '5', '4', '25%', '空值 2 · 无效哨兵 1 · 不适用 1 · 含有效 0 1'], 'TLS');
  const source = (name) => p0Find(root, '来源与解析计数', name);
  p0Eq(source('<b>精细信号&接口</b>'), ['已解析','<i>条消息</i>','8','6','0','2','100%','<u>统计范围</u>'], 'escaped source text');
  p0Eq(source('空源').at(-2), '—', 'no rate without applicable objects');
  p0Eq(source('部分源').at(-2), '—', 'no rate from inconsistent counts');
  p0Assert(!root.querySelector('tbody :is(b,i,u)'), 'source values cannot create HTML elements');
  p0Eq(source('缺失源').slice(0, 6), ['缺源','行','—','—','—','—'], 'missing source');
  p0Eq(source('空源').slice(0, 6), ['无目标记录','行','0','0','0','0'], 'empty source');
  p0Assert(source('部分源').at(-1).includes('计数不守恒'), 'count conservation');
  p0Eq(source('失败源').at(-1), '格式错误', 'error reason');
  p0Eq(source('不支持源')[0], '不支持', 'unsupported source');
  p0Eq(source('未知源')[0], '未报告', 'unknown source');
  const gaps = id => p0Find(root, '精细信号采样与长空档', `SIM ${id}`);
  p0Eq(gaps(1).slice(2), ['2','79 秒','2','2'], 'same SIM gaps, exclude exactly 60s and boundary crossers');
  p0Eq(gaps(2).slice(2), ['1','64 秒','1','1'], 'SIM 2 independent gaps');
  p0Eq(gaps(3).slice(2), ['—','—','—','—'], 'SIM with no adjacent points');
  p0Eq(p0Find(root, '长空档明细', 'SIM 1').slice(-2), ['79 秒','1'], 'longest gap and fully contained nonzero intervals');
  const speed = p0Find(root, '区间记录覆盖', '蜂窝接口采样');
  p0Eq([speed[0], ...speed.slice(2)], ['9 / 10','156 秒','96 秒','61.54%'], 'interval coverage uses union');
  const state = p0Find(root, '区间记录覆盖', '基带状态');
  p0Eq([state[0], ...state.slice(2)], ['7 / 7','6.001 秒','5.401 秒','90%'], 'state coverage uses union');
  p0Eq(p0Find(root, '同毫秒记录检查', '精细信号'), ['10','1','1','1'], 'same-ms vs exact repeats');
  p0Eq(p0Find(root, '同毫秒记录检查', '接口采样'), ['10','1','1','1'], 'same interval and distinct payloads');
  p0Eq(p0Find(root, '同毫秒记录检查', '连接摘要'), ['5','1','1','0'], 'same-ms is not a duplicate');
  p0Assert(root.textContent.includes('可核对 2 / 5 · ≤2 ms 1 / 2'), 'state integral accepts boundary and rejects gaps/conflicts');
  p0Assert(root.textContent.includes('上行 1 / 2；下行 1 / 1，含零排除 1'), '8× among positive pairs only');
  p0Assert(root.textContent.includes('已配对 2 / 3 条上游记录'), 'one-to-one bandwidth pairing');
  p0Assert(root.textContent.includes('有回退 2 / 3 个可比较的相邻点 · 下行 1 · 上行 2'), 'counter rollbacks');
  p0Assert(root.textContent.includes('信号空档不是断网') && root.textContent.includes('不能证明切换成功'), 'boundaries of interpretation');
  const light = getComputedStyle(root).backgroundColor;
  document.body.classList.add('dark');
  p0Assert(light !== getComputedStyle(root).backgroundColor, 'theme follows report');
  root.querySelectorAll('details').forEach(detail => detail.open = true);
  p0Assert(mount.scrollWidth === mount.clientWidth, 'narrow card does not overflow');
  p0Assert([...root.querySelectorAll('.quality-table')].some(wrap => wrap.scrollWidth > wrap.clientWidth), 'wide tables scroll locally');
  D.radio[3] = Array.from({length:2443}, (_,i) => [i, 'NR', -100, -10, i ? 1 : null, null, 1]);
  D.speed[3] = [[0,100,0,0], [100001,100,1,0]];
  mount.innerHTML = qualitySection();
  p0Eq(p0Find(mount, '关键指标可用率', 'NR SNR')[3], '99.96%', 'do not round one missing measurement to 100%');
  p0Eq(p0Find(mount, '区间记录覆盖', '蜂窝接口采样').at(-1), '>99.99%', 'one millisecond gap is still incomplete');
  raw.usage = [[0,'蜂窝接口',91,92,'已校时',1],[1,'蜂窝接口',11,12,'已校时',2],
               [2,'蜂窝接口',10,14,'已校时',2],[3,'蜂窝接口',9,11,'近似',1]];
  buildTables();
  mount.innerHTML = qualitySection();
  p0Eq(rows('counter').map(r=>r.slice(3)),[[null,null,1],[null,null,2],[1,0,2],[null,null,1]],'counter discontinuities at both file boundaries');
  const rollback = [...mount.querySelectorAll('.quality-check')].find(el => el.querySelector('h4').textContent.includes('历史累计计数'));
  p0Eq(rollback.querySelector('strong').textContent, '有回退 1 / 1 个可比较的相邻点 · 下行 1 · 上行 0', 'quality summary compares only the same database');
  p0Assert(/(?:^|[^0-9])2 对相邻记录[^。]*未比较/.test(rollback.textContent), `two pairs cross database boundaries: ${rollback.textContent}`);
  for (const key of Object.keys(D)) D[key][3] = [];
  for (const key of Object.keys(raw)) if (Array.isArray(raw[key])) raw[key] = [];
  delete raw.quality;
  mount.innerHTML = qualitySection();
  p0Assert(mount.textContent.includes('未提供来源质量统计') && mount.textContent.includes('暂无可比较的窗口'), 'empty legacy report');
  p0Eq(p0Find(mount, '关键指标可用率', '有效 RTT'), ['0','0','0','—','无明细行'], 'zero denominator');
  p0Eq(p0Find(mount, '整包 NR 分档窗口', '仅空闲'), ['—','—','—'], 'unreported NR windows are unknown');
  raw.nrhist = [];
  mount.innerHTML = qualitySection();
  p0Eq(p0Find(mount, '整包 NR 分档窗口', '仅空闲'), ['0','0','0'], 'reported empty NR windows have zero counts');
  raw.quality = {version:99, sources:[]};
  p0Assert(qualitySection().includes('版本不受支持'), 'unknown quality schema version');
  p0Finish('PASS synthetic');
} catch (error) { p0Finish(String(error.stack || error)); }
"""


class QualityBrowser(unittest.TestCase):
    def report_data(self):
        old = os.environ.get("P0_QUALITY_OLD_REPORT")
        if not old:
            # Clean checkouts have no private reports. Use a small legacy payload.
            return {"info": {"capture": 1700000001000, "时区偏移分钟": 0},
                    "flow": [[1700000000000, "LTE", "TCP", "good", 19, 0, 17, None, 97] + [None] * 15]}
        match = re.search(r'<script type="application/json" id="report">(.*?)</script>', read(Path(old)), re.S)
        self.assertIsNotNone(match, "expected embedded report data")
        return json.loads(match[1])

    def standalone(self, payload, verify):
        return report_page(payload, JS_HELPERS + verify).replace(
            "</body>", '<output id="p0-quality-result">NOT RUN</output></body>')

    def run_edge(self, html, label, fragment=""):
        binary = edge_binary()
        if not binary:
            self.skipTest("Microsoft Edge unavailable; set EDGE_BINARY")
        TARGET.mkdir(exist_ok=True)
        there = tempfile.TemporaryDirectory(prefix="p0-quality-", dir=TARGET, ignore_cleanup_errors=True)
        with there as path:
            path = Path(path)
            page = path / "check.html"
            page.write_text(html, encoding="utf-8")
            run = subprocess.run([
                binary, "--headless=new", "--disable-gpu", "--disable-background-networking",
                "--no-first-run", "--no-default-browser-check", "--window-size=420,850",
                f"--user-data-dir={path / 'profile'}", "--dump-dom", page.as_uri() + fragment,
            ], capture_output=True, timeout=70)
            match = RESULT.search(run.stdout)
            result = match[1].decode("utf-8", errors="replace") if match else None
            self.assertEqual(result, f"PASS {label}", run.stderr[-2500:].decode(errors="replace"))

    def test_synthetic_and_empty(self):
        html = f"""<!doctype html><meta charset="utf-8"><style>{read(WEB / 'style.css')}</style>
<div id="mount" style="width:min(330px,100%)"></div><output id="p0-quality-result">NOT RUN</output>
<script type="application/json" id="report">{report_json(fixture())}</script><script>
const schema = {read(WEB / 'schema.json')};
{read(WEB / 'model.js')}
{read(WEB / 'icons.js')}
{read(WEB / 'quality.js')}
const D = buildTables(), rows = k => D[k][3];
const esc = x => String(x).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
const fmt = x => x.toLocaleString('zh-CN', {{maximumFractionDigits:6}});
const clock = t => new Date(t+zone).toISOString().slice(5,23).replace('T',' ');
{JS_HELPERS}
{JS_SYNTHETIC}</script>"""
        self.run_edge(html, "synthetic")

    def test_legacy_report_diagnostics(self):
        payload = self.report_data()
        payload.pop('quality', None)
        verify = r"""
window.addEventListener('load', () => {
  try {
    const root = document.getElementById('quality');
    p0Assert(root && document.getElementById('coverage') && document.getElementById('records'), 'diagnostics and original sections mount');
    p0Assert(root.textContent.includes('未提供来源质量统计'), 'legacy report does not infer a parser result');
    p0Assert(Number(p0Find(root, '关键指标可用率', '有效 RTT')[0].replaceAll(',', '')) > 0, 'uses actual legacy rows');
    raw.quality = p0SourceFixture;
    root.outerHTML = qualitySection();
    p0Assert(document.getElementById('quality').textContent.includes('格式错误'), 'v1 quality object injected into legacy report renders');
    p0Finish('PASS legacy');
  } catch (error) { p0Finish(String(error.stack || error)); }
});
"""
        html = self.standalone(payload, f'const p0SourceFixture = {report_json(SOURCE_FIXTURE)};{verify}')
        self.run_edge(html, "legacy", fragment="#diagnostics")

    def test_current_diagnostics_entrypoint(self):
        payload = self.report_data()
        payload["quality"] = SOURCE_FIXTURE
        verify = r"""
window.addEventListener('load', () => {
  try {
    p0Assert(document.querySelectorAll('#side nav a').length === 4, 'four original report pages');
    const root = document.getElementById('quality');
    p0Assert(root && document.getElementById('coverage') && document.getElementById('records'), 'normal diagnostics entry point');
    p0Assert(document.querySelector('#jumpOptions [data-id="quality"]'), 'quality jump anchor');
    p0Eq(p0Find(root, '来源与解析计数', '失败源').at(-1), '格式错误', 'uses provided source reasons');
    const snapshot = root.innerHTML;
    document.getElementById('inRange').click();
    p0Eq(root.innerHTML, snapshot, 'quality does not depend on table filter');
    for (const hash of ['summary', 'wireless', 'performance']) {
      history.replaceState(null, '', '#' + hash);
      render();
      p0Assert(!document.getElementById('quality') && document.querySelector('#side nav [aria-current="page"]').hash === '#' + hash,
        'quality only on diagnostics: ' + hash);
    }
    history.replaceState(null, '', '#diagnostics');
    render();
    p0Eq(document.getElementById('quality').innerHTML, snapshot, 'quality stable after navigation');
    p0Finish('PASS diagnostics');
  } catch (error) { p0Finish(String(error.stack || error)); }
});
"""
        html = self.standalone(payload, verify)
        self.run_edge(html, "diagnostics", fragment="#diagnostics")

    def test_complete_gap_pages_and_nr_windows(self):
        verify = r"""
window.addEventListener('load', () => {
  try {
    const root = document.getElementById('quality');
    root.style.maxWidth = '330px';
    const model = JSON.stringify(D);
    const originalTable = document.querySelector('#records');
    const originalRows = originalTable.innerHTML;
    const signalTable = root.querySelector('table[aria-label="精细信号采样与长空档"]');
    const summary = p0Find(root, '精细信号采样与长空档', 'SIM 0');
    p0Eq([summary[0], ...summary.slice(2)], ['24','23','83 秒','1','2'],
      'valid single-metric NR and LTE points, including zero, bound only same-SIM gaps');
    const validSamples = [...signalTable.tBodies[0].rows].reduce((n,r) => n + Number(r.cells[1].textContent), 0);
    p0Eq(raw.signal.length - validSamples, 6, 'six invalid or unknown-scope input rows are outside the gap sample table');
    const coverage = signalTable.closest('details');
    const excluded = [...coverage.querySelectorAll('p')].find(el => /(?:^|[^0-9])6 条(?:因|未计入)/.test(el.textContent));
    p0Assert(excluded && /未参与|未计入/.test(excluded.textContent), 'quality reports the six excluded signal rows');
    const nr = mode => p0Find(root, '整包 NR 分档窗口', mode);
    p0Eq(nr('全模式（空闲 + 连接）'), ['3','1','3'], 'combined weights require both reported modes');
    p0Eq(nr('仅空闲'), ['2','3','2'], 'idle windows independent of connection windows');
    p0Eq(nr('仅连接'), ['3','2','2'], 'connection windows independent of idle windows');
    p0Assert(root.textContent.includes('各模式不可相加') && root.textContent.includes('另有 1 条因时间无效'),
      'non-additive modes and invalid time');
    const table = root.querySelector('table[aria-label="长空档明细"]');
    table.closest('details').open = true;
    table.closest('details').parentElement.closest('details').open = true;
    const pager = root.querySelector('.quality-gap-pages');
    const [prev, next] = pager.querySelectorAll('button');
    const label = () => pager.querySelector('[role="status"]').textContent;
    const page = () => Array.from(table.tBodies[0].rows, r => [r.cells[3].textContent, r.cells[4].textContent]);
    p0Assert(prev.disabled && !next.disabled, 'first page bounds');
    p0Eq(label(), '共 23 段 · 第 1 / 3 页', 'full-pack page count');
    const first = page();
    next.focus();
    next.click();
    const second = page();
    p0Eq(label(), '共 23 段 · 第 2 / 3 页', 'announces next page');
    next.click();
    const third = page();
    p0Assert(next.disabled && !prev.disabled && document.activeElement === prev, 'last page bounds and keyboard focus');
    p0Eq([first.length, second.length, third.length], [10,10,3], 'only one page of gaps is mounted at once');
    p0Eq([...first, ...second, ...third].map(r => r[0]), Array.from({length:23}, (_,i) => `${83-i} 秒`), 'all gaps once in longest-first order');
    p0Eq(third.at(-1), ['61 秒','2'], 'identical interval bounds count once and crossing intervals do not count');
    p0Eq(second[0][1], '0', 'known coverage can report zero contained active intervals');
    prev.click();
    prev.click();
    p0Eq(page(), first, 'previous restores first page');
    p0Assert(prev.disabled && document.activeElement === next, 'first-page keyboard focus');
    p0Assert(root.scrollWidth === root.clientWidth && table.parentElement.scrollWidth > table.parentElement.clientWidth,
      'narrow quality card does not overflow; details table scrolls locally');
    for (const control of pager.querySelectorAll('button')) {
      const bounds = control.getBoundingClientRect(), card = root.getBoundingClientRect();
      p0Assert(bounds.left >= card.left && bounds.right <= card.right, 'paging controls fit in narrow card');
    }
    p0Eq(originalTable.innerHTML, originalRows, 'paging does not alter original table controls or rows');
    p0Eq(JSON.stringify(D), model, 'paging does not mutate report data');

    history.replaceState(null, '', '#wireless');
    render();
    view.set([raw.speed[0][0], raw.info.capture]);
    renderInsights();
    const wirelessGaps = document.querySelector('[data-ins-part="gaps"]');
    p0Assert(wirelessGaps.textContent.startsWith('23 段'), 'wireless diagnostics see the same set of full-pack gaps');
    view.set([raw.speed[0][0], raw.speed[0][0] + 62000]);
    renderInsights();
    const wirelessTable = wirelessGaps.querySelector('table[aria-label="精细信号空档"]');
    const wirelessTraffic = [...wirelessTable.tBodies[0].rows[0].cells].at(-1).textContent.trim();
    p0Eq(wirelessTraffic, '5 / 3 / 3',
      'wireless diagnostics count each original throughput row that qualifies');
    wirelessTable.querySelector('[data-ins-gap]').click();
    const evidence = document.querySelector('[data-ins-select="gapSource"]');
    evidence.value = '3';
    evidence.dispatchEvent(new Event('change', {bubbles:true}));
    const intervals = document.querySelector('table[aria-label="空档接口吞吐区间"]');
    p0Eq([...intervals.tBodies[0].rows].map(row => [...row.cells].slice(2).map(cell => cell.textContent)), [
      ['部分相交','9 / 0'], ['完整且有收发','5 / 0'], ['完整且有收发','8 / 0'],
      ['完整且有收发','0 / 9'], ['部分相交','6 / 0'],
    ], 'wireless evidence retains both different original rows with the same interval bounds');
    p0Finish('PASS gaps');
  } catch (error) { p0Finish(String(error.stack || error)); }
});
"""
        self.run_edge(self.standalone(gap_pages_fixture(), verify), "gaps", fragment="#diagnostics")


if __name__ == "__main__":
    unittest.main()
