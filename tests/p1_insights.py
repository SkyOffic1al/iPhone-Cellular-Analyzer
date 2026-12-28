"""Offline Edge assertions: python -B tests/p1_insights.py -v.

EDGE_BINARY overrides browser discovery. P1_INSIGHTS_OLD_REPORT optionally lists
legacy standalone reports (separated by the OS path separator). Generated pages
and Edge profiles stay under target/.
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
TARGET = ROOT / "target"
T = 1_700_000_000_000
RESULT = re.compile(rb'<output id="p1-result">([^<]+)</output>')
REPORT = re.compile(r'<script type="application/json" id="report">(.*?)</script>', re.S)


def read(path):
    return path.read_text(encoding="utf-8-sig")


def edge_binary():
    if path := os.environ.get("EDGE_BINARY"):
        return path
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            path = Path(base) / "Microsoft/Edge/Application/msedge.exe"
            if path.is_file():
                return str(path)
    return shutil.which("msedge") or shutil.which("microsoft-edge")


def fixture():
    def flow(dt, proto, rtt, retx, ooo, ecn=(None,) * 4, process="A1"):
        return [T+dt, "nr_sa_sub6", proto, None, rtt, None, None, None, None,
                0, 0, 0, 0, retx, ooo, *ecn, None, None, process]

    def snap(dt, sim, name):
        return [T+dt, sim, name, "NR", 78, 626666, 20, 1, None, None, 0, 0, T+dt, "kBaseband", None]

    return {
        "info": {"capture": T+180000, "时区偏移分钟": 0},
        "flow": [flow(1000, "TCP", 110, -1, 0, (5, None, 2, None), "A110"),
                 flow(1000, "TCP", 10, 0, 5, (1, 1, 1, 0), "A10"),
                 flow(4000, "TCP", 100, 7, None), flow(2000, "QUIC", 20, 0, 0),
                 flow(3000, "QUIC", 80, 0, 0), flow(4000, "UDP", 0, 0, 0),
                 flow(5000, "UDP", 4294967295, 0, 0), flow(6000, "", 15, 0, 0),
                 flow(105000, "TCP", 900, 0, 0)],
        "sfaq": [[T+1000, "NW_FQ_BE", None, None, None, 1, 2, 5],
                 [T+2000, "NW_FQ_BE", None, None, None, 0, 4, 8],
                 [T+2000, "NW_FQ_VI", None, None, None, None, 5, 30],
                 [T+3000, "NW_FQ_BE", None, None, None, -1, None, None]],
        "signal": [[T+90000, 1, "NR", -95, 10, -7, None],
                   [T, 1, "NR", -101, 2, -13, None],
                   [T+1000, 1, "NR", -100, 5, -12, None],
                   [T+1000, 2, "NR", -111, 1, -12, None],
                   [T+50000, 1, "NR", -3276.8, None, None, None],
                   [T+60000, None, "NR", -75, 4, -11, None],
                   [T+101000, 1, "NR", -94, 10, -7, None]],
        "snap": [snap(500, 1, "X1"), snap(1000, 2, "X9"), snap(10000, 1, "X2"),
                 snap(10000, 1, "X3"), snap(90100, 1, "X1"), snap(90200, 1, "X1"),
                 snap(1000, None, "X0")],
        "event": [[T+500, "小区注册快照", "NR", "C01", "cm.mdl.1"],
                  [T+500, "蜂窝状态", "NR", "", "untrusted.1"],
                  [T+10000, "信号等级变化", "NR", "2 → 3", "sig.nr.1"],
                  [T+90150, "IMS 注册快照", "NR", "", "5wi.ctr.1.2"],
                  [T+90150, "双工模式", "NR", "TDD", "5wi.sd.1"],
                  [T+90150, "语音注册", "LTE", "VoLTE", "call.1"],
                  [T+90150, "制式切换", "NR", "LTE → NR", "sig.1"]],
        "changes": [[T+90150, "LTE", "NR", 1]],
        "speed": [[T-1000, 5, 0, 12, 0, 0.00002], [T+4000, 2, 0, 0, 0, 0],
                  [T+20000, 1, 4, 0, 0.000032, 0], [T+85000, 10, 3, 0, 0.0000024, 0]],
        "nrhist": [[T+65000, 816707, 100000] + [10] * 12],
        "ltehist": [[T+92000, 816656, 25000] + [10] * 12],
        "reporting": [[T+30000, 1, True], [T, 1, True], [T+5000, 1, False],
                      [T+7000, 1, False], [T+40000, 1, False], [T+40000, 1, True],
                      [T+40000, 1, False], [T+60000, 1, True], [T+70000, 1, False],
                      [T+80000, 2, True], [T-10000, 2, False], [T+10000, 2, True],
                      [T+85000, "1", True]],
        "screen": [[T+3000, False, "<b>校准 A</b>"], [T+23000, True, "校准 B"],
                   [T+45000, False, "校准 B"], [T+50000, "truthy", "无效"]],
        "extraSignal": [[T+60000, -60, -8, 0], [T+61000, -61, None, 10],
                        [T+62000, -3276.8, None, None]],
    }


def gap_fixture():
    data = fixture()
    signal = data['signal'][0]
    data['signal'] = [[T+dt, sim, 'LTE' if dt == 60000 else 'NR', *signal[3:]] for dt, sim in [
        (0, 1), (60000, 1), (360000, 1), (1000, 2), (361000, 2), (5000, 3),
        *((360000+i*61000, 1) for i in range(1, 10)),
    ]]
    data['reporting'] = [[T+70000, 2, False], [T+86000, 2, True], [T+70000, 1, False],
                         [T+86000, 1, True], [T+88000, 1, False], [T+88000, 1, True],
                         [T+61000, 1, False], [T+66000, 1, True], [T+68000, 1, False],
                         [T+290000, 1, False], [T+330000, 1, True], [T+340000, 1, False]]
    for i in range(11):
        data['reporting'] += [[T+70000+i*20000, 1, False], [T+86000+i*20000, 1, True]]
    data['screen'] = [[T+dt, on, text] for dt, on, text in [
        (60000, True, '前测量'), (360000, True, '后测量'), (83000, False, '<em>同刻非活动</em>'),
        (83000, True, '同刻活动'), (310000, True, '选区右端'), (100000, 'truthy', '无效'),
        *((100000+i*1000, i%2 == 0, '校时') for i in range(10)),
    ]]
    snap = data['snap'][0]
    data['snap'] = [[T+dt, sim, name, *snap[3:12], T+dt, *snap[13:]] for dt, sim, name in [
        (60000, 1, 'Xstart'), (360000, 1, 'Xend'), (83000, 2, 'Xother'), (83000, None, 'Xunknown'),
        (83000, 1, 'Xfirst'), (83000, 1, 'Xconflict'), (310000, 1, 'Xlast'),
        *((100000+i*1000, 1, 'Xinside') for i in range(10)),
    ]]
    data['speed'] = [[T+start, (end-start)/1000, rx, tx, 0, 0] for start, end, rx, tx in [
        (60000, 83000, 8, 0), (310000, 325000, 9, 0), (75000, 85000, 10, 0),
        (83000, 85000, 4, 0), (83000, 85000, 0, 0), (304000, 310000, 0, 8),
        (305000, 311000, 7, 0), (50000, 330000, 20, 0),
        *((100000+i*1000, 101000+i*1000, 1, 2) for i in range(8)),
    ]]
    return data


def tail_fixture():
    data = fixture()
    sample = data['flow'][0]
    data['flow'] = [[T+dt, sample[1], stage, None, rtt, *sample[5:21], process] for dt, stage, rtt, process in [
        *((1000+i, 'TCP', 10, 'A1') for i in range(100)),
        *((6000, 'TCP', 200, f'Tie{i}') for i in range(12)),
        (6000, 'TCP', 300, 'High1'), (6000, 'TCP', 300, 'High2'),
        *((7000, 'QUIC', 80, f'Q{i}') for i in range(10)),
        (9000, 'TCP', 900, 'Outside'),
    ]]
    return data


HELPERS = r"""
const p1Time = 1700000000000;
const p1Root = () => document.getElementById('insights');
const p1Part = k => p1Root().querySelector(`[data-ins-part="${k}"]`);
const p1Open = k => p1Root().querySelector(`[data-ins-open="${k}"]`);
const p1Select = k => p1Root().querySelector(`[data-ins-select="${k}"]`);
function p1Assert(test, message) { if (!test) throw new Error(message); }
function p1Equal(actual, expected, message) {
  p1Assert(JSON.stringify(actual) === JSON.stringify(expected), `${message}: ${JSON.stringify(actual)}`);
}
function p1Rows(label) {
  const table = p1Root().querySelector(`table[aria-label="${label}"]`);
  p1Assert(table, 'missing ' + label);
  return [...table.tBodies[0].rows];
}
const p1Cells = row => [...row.cells].map(td => td.textContent.trim());
function p1Choose(select, value) { select.value = value; select.dispatchEvent(new Event('change', {bubbles:true})); }
function p1Range(a, b) { view.set([p1Time+a,p1Time+b]); renderStats(); }
function p1Page(hash) { history.replaceState(null, '', '#' + hash); render(); renderStats(); }
const p1Turn = (key, step) => p1Root().querySelector(`[data-ins-page="${key}"][data-step="${step}"]`);
const p1Tick = () => new Promise(resolve => setTimeout(resolve, 10));
"""


PERFORMANCE = r"""
p1Range(0,100000);
const original = JSON.stringify(D);
const root = p1Root(), stages = p1Rows('RTT 分协议阶段汇总');
p1Equal(stages.map(p1Cells), [
  ['全部','6 / 8','50','110','110','110'], ['TCP','3 / 3','100','110','110','110'],
  ['QUIC','2 / 2','50','80','80','80'], ['UDP','0 / 2','—','—','—','—']
], 'stage RTT validity, ordering and even medians');
const all = root.querySelector('[data-ins-curve="0"]');
const axes = p1Part('ecdf').querySelector('.ins-x').textContent;
p1Equal([...p1Part('ecdf').querySelectorAll('[data-ins-ecdf]')].map(e=>e.dataset.insEcdf), ['0','1','2'], 'empty protocol ECDF omitted');
all.click();
p1Assert(!p1Part('ecdf').querySelector('[data-ins-ecdf="0"]') && all === root.querySelector('[data-ins-curve="0"]'), 'curve filters keep controls');
p1Equal(p1Part('ecdf').querySelector('.ins-x').textContent, axes, 'shared axes independent of selected series');
p1Choose(p1Select('stage'),'1');
const reliability = p1Rows('摘要重传、乱序与 ECN').map(p1Cells);
p1Equal(reliability.slice(0,2), [['重传字节','1 / 2 · 50%','2 / 3'], ['乱序字节','1 / 2 · 50%','2 / 3']], 'independent field denominators');
p1Equal(reliability.slice(2), [['ECN 发送','2 / 2 · 100%','2 / 3'], ['ECN 确认','1 / 1 · 100%','1 / 3'], ['ECN 标记','2 / 2 · 100%','2 / 3'], ['ECN 丢失','0 / 1 · 0%','1 / 3']], 'ECN zero vs absent');
p1Assert(p1Part('reliability').textContent.includes('ECN 四项同时有效 1 / 3 · 33.33%'), 'joint ECN completeness');
const queues = p1Rows('SFA 排队延迟').map(p1Cells);
p1Equal(queues[0].slice(0,5), ['NW_FQ_BE','3','0 · 2 行','3 · 2 行','8 · 2 行'], 'queue fields independently summarized');
p1Assert(queues[1].slice(0,5).join(',') === 'NW_FQ_VI,1,— · 0 行,5 · 1 行,30 · 1 行', 'no invented queue minima');
p1Open('tail').querySelector('summary').click();
await p1Tick();
const tail = p1Rows('RTT 长尾摘要')[0];
p1Equal(p1Cells(tail).slice(2),['TCP','nr_sa_sub6','A110'],'tail references highest row');
tail.querySelector('button').click();
p1Assert(view.target.r === rows('flow').find(r => r[21] === 'A110') && dlg.open && dlg.textContent.includes('A110'), 'exact detail of rows sharing a timestamp');
dlg.close();
renderStats();
p1Assert(p1Open('tail').open && p1Select('stage').value === '1', 'preserve disclosure and stage across time changes');
const selectedControl = p1Select('stage');
selectedControl.focus();
const stableHTML = root.innerHTML;
renderStats();
p1Assert(root.innerHTML === stableHTML && document.activeElement === selectedControl, 'same selection does not replace DOM or focus');
p1Page('wireless');
p1Page('performance');
p1Assert(p1Open('tail').open && p1Select('stage').value === '1' && !p1Root().querySelector('[data-ins-curve="0"]').checked, 'returning from another route restores controls and disclosures');
p1Root().querySelectorAll('details').forEach(e => e.open = true);
p1Assert(p1Root().scrollWidth === p1Root().clientWidth, 'narrow card confines table overflow');
p1Assert([...p1Root().querySelectorAll('.ins-table')].some(e => e.scrollWidth > e.clientWidth), 'wide tables scroll locally');
const scheme = getComputedStyle(p1Root()).backgroundColor;
theme();
p1Assert(scheme !== getComputedStyle(p1Root()).backgroundColor, 'dark theme style changes');
p1Equal(JSON.stringify(D),original,'no mutation of parsed tables');
"""


TAIL_PAGES = r"""
p1Range(0,8000);
p1Open('tail').open = true;
const tail = () => p1Rows('RTT 长尾摘要');
const processes = () => tail().map(r=>r.cells[4].textContent);
p1Choose(p1Select('stage'),'1');
p1Assert(p1Part('tail').textContent.includes('14 / 114') && p1Part('tail').textContent.includes('P95（200 ms，含同值）'), 'P95 includes all ties');
p1Equal(tail().map(r=>r.cells[0].textContent),['300','300','200','200','200','200','200','200'], 'descending first page');
const firstPage = processes();
p1Turn('tail',1).focus();
p1Turn('tail',1).click();
p1Assert(document.activeElement === p1Turn('tail',-1), 'retain keyboard access on the last page');
p1Equal([...firstPage,...processes()].sort(), ['High1','High2',...Array.from({length:12},(_,i)=>`Tie${i}`)].sort(), 'all qualifying rows once across pages');
const tied = tail().find(r=>r.cells[4].textContent === 'Tie3');
p1Assert(tied, 'tie is on the second page');
tied.querySelector('button').click();
p1Assert(dlg.open && view.target.r === rows('flow').find(r=>r[21] === 'Tie3'), 'second page locates an exact same-ms, same-RTT record');
dlg.close();
p1Range(0,8000);
p1Choose(p1Select('stage'),'2');
p1Assert(tail().length === 8 && processes().every(x=>x.startsWith('Q')) && p1Turn('tail',-1).disabled, 'stage changes reset pagination and rows together');
p1Turn('tail',1).click();
p1Equal(tail().length,2,'QUIC second page');
p1Range(5000,8000);
p1Assert(tail().length === 8 && p1Turn('tail',-1).disabled, 'selection change resets page even if stage rows are unchanged');
p1Choose(p1Select('stage'),'1');
p1Equal(processes().slice().sort(),['High1','High2'],'P95 recalculated for changed selection');
p1Choose(p1Select('stage'),'3');
p1Assert(!p1Part('tail').querySelector('table,.ins-pages') && p1Part('tail').textContent.includes('没有有效 RTT'), 'invalid or absent stage shows no stale rows');
"""


WIRELESS = r"""
p1Range(0,100000);
const cellRows = p1Rows('订阅、频段与匿名小区组合').map(p1Cells);
p1Equal(cellRows.find(r=>r[2] === 'X1'), ['SIM 1','NR / n78','X1','3（0）','3','-100（3）','3'], 'same SIM same RAT unique nearest grouping');
p1Equal(cellRows.find(r=>r[2] === 'X9'), ['SIM 2','NR / n78','X9','1（0）','1','-111（1）','0'], 'second SIM is separate');
p1Assert(!cellRows.some(r=>r[2] === 'X0') && p1Part('cells').textContent.includes('可分组快照 6 / 7'), 'unknown SIM does not create group');
const eventSummary = p1Part('events').querySelector('p').textContent;
p1Equal(eventSummary.match(/\d+ \/ \d+|\d+%|歧义 \d+/g), ['3 / 5','60%','5 / 7','歧义 1'], 'strict source SIM, RAT, ties and change duplication');
const eventRows = p1Rows('同订阅近时事件').map(p1Cells);
p1Equal(eventRows.map(r=>r[2]), ['SIM 1','SIM 1','SIM 1'], 'every matched notice retains its source subscription');
p1Equal(eventRows.map(r=>r[3]), ['n78 / X1','n78 / X1','n78 / X1'], 'C retained as separate namespace');
p1Equal(eventRows.map(r=>r[5]), ['-50','-50','0'], 'signed delta to actual snapshot');
const lane = name => [...p1Part('coverage').querySelectorAll('.ins-lane')].find(e=>e.firstElementChild.textContent===name);
p1Assert(lane('上报 · SIM 1').textContent.includes('停报 23%') && lane('上报 · SIM 2').textContent.includes('停报 10%'), 'same-SIM paired stop/start only, repeated and conflicting notifications handled');
p1Assert(lane('历史分档').textContent.includes('2 条 · 90%') && lane('屏幕通知').textContent.includes('1 活动 / 2 非活动'), 'history interval union, screen notifications as points');
p1Assert(p1Part('coverage').textContent.includes('<b>校准 A</b>') && !p1Part('coverage').querySelector('b'), 'screen calibration escaped');
const gap = p1Cells(p1Rows('精细信号空档')[0]);
p1Equal(gap.slice(2), ['89 秒 / 89 秒','23 秒 · 25.84%1 对配对通知','1 / 2','2','4 / 2 / 1'],
  'bounded gaps retain other-source evidence and strict throughput containment');
p1Assert(p1Part('gaps').textContent.includes('空档不表示断网') && p1Part('cells').textContent.includes('不能换算为驻留'), 'interpretation limits');
const extra = p1Root().querySelector('[data-ins-extra]');
p1Assert(!extra.checked && !p1Part('extra').textContent, 'extra defaults off');
const before = ['coverage','gaps','cells','events'].map(k=>p1Part(k).innerHTML);
extra.click();
p1Assert(p1Part('extra').textContent.includes('RSRP (dBm) · 2 条有效点') && p1Part('extra').querySelector('.ins-scatter'), 'standalone RSRP excludes sentinel');
p1Choose(p1Select('field'),'2');
p1Assert(p1Part('extra').textContent.includes('SNR (dB) · 2 条有效点'), 'explicit SNR zero kept');
p1Equal(['coverage','gaps','cells','events'].map(k=>p1Part(k).innerHTML), before, 'extra cannot change any primary diagnosis');
p1Choose(p1Select('sim'),'2');
p1Assert(p1Rows('订阅、频段与匿名小区组合').length === 1 && !lane('上报 · SIM 1') && p1Part('gaps').textContent.startsWith('0 段'), 'filter subscriptions without attributing other sources');
p1Choose(p1Select('sim'),'1');
p1Range(12000,50000);
const clipped = p1Rows('精细信号空档')[0];
p1Assert(clipped.textContent.includes('89 秒 / 38 秒') && clipped.textContent.includes('18 秒 · 47.37%'), 'both gap anchors may be outside selected portion without extrapolation');
p1Open('gaps').open = true;
await p1Tick();
const buttons = [...clipped.querySelectorAll('[data-ins-action]')];
buttons[0].click();
p1Assert(view.a <= p1Time+12000 && view.b >= p1Time+50000, 'gap navigation contains selected gap');
buttons[1].click();
p1Assert(view.target.r === rows('radio').find(r=>r[0]===p1Time+1000 && r[6]===1) && dlg.open, 'gap locates exact bounding measurement');
dlg.close();
p1Range(12000,50000);
p1Rows('精细信号空档')[0].querySelector('[data-ins-gap]').click();
p1Rows('空档停启配对')[0].querySelector('button').click();
p1Assert(view.target?.key === 'reporting' && view.target.r === rows('reporting').find(r=>r[0]===p1Time+7000 && r[1]===1) && dlg.open, 'gap locates matching subscription and reporting action');
dlg.close();
p1Page('performance');
p1Page('wireless');
p1Assert(p1Open('gaps').open && p1Select('sim').value === '1' && p1Select('field').value === '2', 'wireless controls persist');
"""


GAP_EVIDENCE = r"""
p1Choose(document.getElementById('overviewScope'),'rs');
p1Open('gaps').open = true;
p1Choose(p1Select('sim'),'1');
p1Range(0,930000);
p1Assert(p1Part('gaps').textContent.startsWith('10 段') && p1Rows('精细信号空档').length === 8, 'main gap list paginates and excludes exactly 60 seconds');
p1Rows('精细信号空档')[0].querySelector('[data-ins-gap]').click();
p1Assert(p1Part('gap-evidence').textContent.includes('完整空档'), 'first gap opens a single evidence panel');
p1Turn('gaps',1).click();
p1Assert(p1Rows('精细信号空档').length === 2 && !p1Part('gap-evidence').textContent, 'main page change closes evidence');
p1Range(83000,310000);
const gap = () => p1Rows('精细信号空档')[0];
p1Equal(p1Cells(gap()).slice(2), ['300 秒 / 227 秒','183 秒 · 80.62%12 对配对通知','7 / 6','13','14 / 11 / 10'], 'clipped, point and interval evidence counts');
gap().querySelector('[data-ins-gap]').click();
const panel = p1Part('gap-evidence');
p1Assert(document.activeElement.id === 'ins-gap-heading' && panel.textContent.includes('查看完整空档时段'), 'visible keyboard entry and optional whole-gap jump');
const pairs = () => p1Rows('空档停启配对');
p1Assert(pairs().length === 8 && panel.querySelector('.ins-pages').textContent.includes('共 12 条'), 'pair details are paginated');
const first = pairs()[0];
p1Equal(p1Cells(first).slice(1), ['16 秒',`${clock(p1Time+83000)} – ${clock(p1Time+86000)} · 3 秒`,'+10,000 ms / -274,000 ms'], 'first pair distinguishes full duration, clipped overlap, signed deltas');
first.querySelector('button').click();
const stop = rows('reporting').filter(r=>r[0]===p1Time+70000 && r[1]===1 && r[2]==='停止').at(-1);
p1Assert(view.target.r === stop && dlg.open, 'duplicate stop and simultaneous other-SIM stop locate the selected original row');
dlg.close();
first.querySelectorAll('button')[1].click();
const start = rows('reporting').find(r=>r[0]===p1Time+86000 && r[1]===1 && r[2]==='启动');
p1Assert(view.target.r === start && dlg.open, 'duplicate start locates the selected original row');
dlg.close();
view.set([p1Time+83000,p1Time+310000]);
p1Turn('gapEvidence',1).click();
const last = pairs().at(-1);
p1Assert(pairs().length === 4 && p1Turn('gapEvidence',1).disabled, 'all pairs through the final page');
p1Equal(p1Cells(last).slice(1), ['40 秒',`${clock(p1Time+290000)} – ${clock(p1Time+310000)} · 20 秒`,'+230,000 ms / -30,000 ms'], 'last pair and overlap are not extrapolated');
last.querySelectorAll('button')[1].click();
p1Assert(dlg.open && view.target.r === rows('reporting').find(r=>r[0]===p1Time+330000), 'last start jumps outside the selected portion to its original notice');
dlg.close();
view.set([p1Time+83000,p1Time+310000]);
const choose = value => p1Choose(p1Select('gapSource'),value);
choose('1');
const screens = () => p1Rows('空档屏幕通知');
p1Equal(screens().slice(0,2).map(r=>p1Cells(r).slice(1)), [['非活动','<em>同刻非活动</em>'],['活动','同刻活动']], 'individual same-time screen notifications with escaped calibration');
p1Assert(!panel.querySelector('em') && p1Turn('gapEvidence',-1).disabled, 'screen switches independently to first page');
screens()[1].querySelector('button').click();
p1Assert(dlg.open && view.target.r === rows('screen').find(r=>r[2]==='同刻活动'), 'screen jumps to exact source row');
dlg.close();
view.set([p1Time+83000,p1Time+310000]);
p1Turn('gapEvidence',1).click();
p1Equal(p1Cells(screens().at(-1)).slice(1),['活动','选区右端'],'screen notices include selection endpoint inside the full gap');
choose('2');
const snaps = () => p1Rows('空档同 SIM 快照');
p1Equal(snaps().slice(0,2).map(r=>p1Cells(r).slice(2)), [['Xfirst','组内组合不一致'],['Xconflict','组内组合不一致']], 'same-SIM conflicting snapshot rows are visible without merging');
snaps()[1].querySelector('button').click();
p1Assert(dlg.open && view.target.r === rows('snap').find(r=>r[1]==='Xconflict'), 'snapshot jumps to exact source row');
dlg.close();
view.set([p1Time+83000,p1Time+310000]);
p1Turn('gapEvidence',1).click();
p1Assert(p1Cells(snaps().at(-1))[2] === 'Xlast', 'browse snapshots through the right edge');
choose('3');
const throughput = () => p1Rows('空档接口吞吐区间');
p1Equal(throughput().slice(0,4).map(r=>p1Cells(r).slice(2)), [['部分相交','20 / 0'],['部分相交','10 / 0'],['完整且有收发','4 / 0'],['完整，未见有收发','0 / 0']], 'distinguish partial, complete with activity, and complete zero-byte intervals');
throughput()[3].querySelector('button').click();
p1Assert(dlg.open && view.target.r === rows('speed').find(r=>r[0]===p1Time+83000 && r[2]===0), 'throughput jumps to exact interval among same-ms samples');
dlg.close();
view.set([p1Time+83000,p1Time+310000]);
p1Turn('gapEvidence',1).click();
p1Equal(throughput().slice(-2).map(r=>p1Cells(r).slice(2)), [['完整且有收发','0 / 8'],['部分相交','7 / 0']], 'full interval can end exactly at selection boundary without counting its neighbor');
p1Assert(p1Root().scrollWidth === p1Root().clientWidth && panel.querySelectorAll('tbody tr').length === 6, 'narrow layout and bounded evidence DOM');
panel.querySelector('[data-ins-close-gap]').click();
p1Assert(!panel.textContent && document.activeElement === gap().querySelector('[data-ins-gap]'), 'close restores summary control focus');
gap().querySelector('[data-ins-gap]').click();
const wholeGap = [...panel.querySelectorAll('button')].find(b=>b.textContent === '查看完整空档时段');
wholeGap.click();
p1Assert(view.a <= p1Time+60000 && view.b >= p1Time+360000, 'whole gap jump includes both measurement anchors');
p1Choose(p1Select('sim'),'3');
p1Assert(!panel.textContent && p1Part('gaps').textContent.startsWith('0 段'), 'SIM change clears evidence and single-ended gaps are not extrapolated');
"""


REVIEW = r"""
p1Range(0,10000);
const visibleCount = () => p1Root().querySelectorAll('[data-review-event]').length;
p1Equal(visibleCount(),2,'only selected notifications');
p1Equal(p1Cells(p1Root().querySelector('tbody tr')).slice(1),['—','路径受限','受限','NWPath','—'],'no invented cause code or SIM');
p1Assert(!current().keys.includes('extraSignal'),'supplemental signal defaults off');
p1Choose($('reviewRange'),'整份诊断');
p1Equal(visibleCount(),8,'whole report and pagination');
$('reviewNext').click();
p1Equal(visibleCount(),3,'final page size');
$('reviewPrev').click();
const cat = [...$('reviewCategory').options].find(o=>o.textContent.startsWith('连接超时'));
p1Choose($('reviewCategory'),cat.value);
p1Equal(visibleCount(),1,'category filter');
switchKeys(['state']);
p1Root().querySelector('[data-review-event]').click();
p1Assert(view.lock && view.target.r===rows('failures')[1] && view.w===30000,'restore hidden track and pin exact same-ms event');
view.openSelected();
p1Assert(dlg.open && dlg.textContent.includes('NWConnection'),'detail includes original source');
dlg.close();
for (const k of ['reporting','screen','extraSignal','failures']) {
  $('inRange').checked=true;
  p1Root().querySelector(`[data-review-table="${k}"]`).click();
  p1Assert(tableState.k===k && tableState.data.length===raw[k].length && !$('inRange').checked, 'full table link '+k);
  p1Assert(rows(k).every(r=>r.length===D[k][1].length),'column count '+k);
}
p1Equal(rows('sfar')[0].slice(7),Array(10).fill(null),'old TCP fields remain missing');
p1Assert(p1Root().scrollWidth<=p1Root().clientWidth,'review narrow overflow');
"""


LEGACY = r"""
p1Assert(p1Root().textContent.includes('来源未提供') && p1Root().querySelector('[data-ins-extra]').disabled, 'legacy wireless gracefully degrades');
p1Assert(document.querySelectorAll('#side nav a').length === 4, 'four original report pages');
p1Page('performance');
p1Assert(p1Rows('RTT 分协议阶段汇总').length === 4, 'legacy network evidence renders');
p1Page('diagnostics');
p1Assert(p1Root().textContent.includes('无法据此排除故障'), 'absence of notifications is inconclusive');
const quality = document.getElementById('quality'), snapshot = quality.innerHTML;
renderStats();
p1Assert(quality.innerHTML === snapshot && document.getElementById('coverage'), 'P0 kept independent of diagnostic hook');
"""


LEGACY_GAP = r"""
p1Range(12000,50000);
p1Open('gaps').open = true;
const row = p1Rows('精细信号空档')[0];
p1Equal(p1Cells(row).slice(2), ['89 秒 / 38 秒','来源未提供','来源未提供','0','1 / 1 / 1'], 'legacy gap keeps available interval evidence');
row.querySelector('[data-ins-gap]').click();
p1Assert(p1Rows('空档接口吞吐区间').length === 1, 'first available source selected');
p1Choose(p1Select('gapSource'),'0');
p1Assert(p1Part('gap-evidence').textContent.includes('来源未提供。') && !p1Part('gap-evidence').querySelector('table'), 'absent reporting is distinguishable from empty evidence');
"""


class InsightBrowser(unittest.TestCase):
    def standalone(self, data, verify, label):
        script = HELPERS + f"""
window.addEventListener('load', async () => {{
  const result = document.getElementById('p1-result');
  try {{
    renderStats();
    {verify}
    result.textContent = 'PASS {label}';
  }} catch (error) {{ result.textContent = String(error.stack || error); }}
}});"""
        return (report_page(data, script)
                .replace('<script type="application/json" id="report">', '''<output id="p1-result">NOT RUN</output>
<script>window.addEventListener('error', e => {
  document.getElementById('p1-result').textContent = String(e.error?.stack || e.message);
});</script><script type="application/json" id="report">'''))

    def check_edge(self, data, verify, label, route):
        binary = edge_binary()
        if not binary:
            self.skipTest("Microsoft Edge unavailable; set EDGE_BINARY")
        TARGET.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="p1-insights-", dir=TARGET, ignore_cleanup_errors=True) as temp:
            directory = Path(temp)
            page = directory / "check.html"
            page.write_text(self.standalone(data, verify, label), encoding="utf-8")
            run = subprocess.run([
                binary, "--headless=new", "--disable-gpu", "--disable-background-networking",
                "--disable-component-update", "--host-resolver-rules=MAP * ~NOTFOUND",
                "--no-first-run", "--no-default-browser-check", "--window-size=420,850",
                "--virtual-time-budget=1500", f"--user-data-dir={directory / 'profile'}",
                "--dump-dom", page.as_uri() + "#" + route,
            ], capture_output=True, timeout=70)
            match = RESULT.search(run.stdout)
            result = match[1].decode("utf-8", errors="replace") if match else None
            self.assertEqual(result, f"PASS {label}", run.stderr[-2500:].decode(errors="replace"))

    def test_performance(self):
        self.check_edge(fixture(), PERFORMANCE, "performance", "performance")

    def test_wireless(self):
        data = fixture()
        # A later NR window supports the selection without contributing to
        # any of the expected history or signal evidence inside it.
        data['nrhist'].append([T + 105000, 816707, 4000, *([10] * 12)])
        self.check_edge(data, WIRELESS, "wireless", "wireless")

    def test_tail_pages(self):
        self.check_edge(tail_fixture(), TAIL_PAGES, 'tail pages', 'performance')

    def test_jump_pages(self):
        data = tail_fixture()
        row = data['flow'][0]
        data['flow'] = [[*row[:4], 200, *row[5:21], f'P{i}'] for i in range(81)]
        self.check_edge(data, r"""
p1Range(0,8000);
const jump = () => p1Part('tail').querySelector('[data-ins-jump=tail]');
p1Assert(jump().max === '11', 'all ties paged');
jump().value='11';
jump().dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
p1Equal(p1Rows('RTT 长尾摘要').map(r=>r.cells[4].textContent), ['P0'], 'jump to last tied row');
p1Choose(jump(),'12');
p1Equal(jump().value,'11','reject out of bounds page');
p1Choose(jump(),'2');
p1Equal(p1Rows('RTT 长尾摘要')[0].cells[4].textContent,'P72','jump backward by page');
""", 'direct page jump', 'performance')

    def test_gap_evidence(self):
        self.check_edge(gap_fixture(), GAP_EVIDENCE, 'gap evidence', 'wireless')

    def test_quality_gap_link(self):
        self.check_edge(gap_fixture(), r"""
const link = document.querySelector('#quality button[data-wireless-gap^="1:"]');
p1Assert(link, 'quality entrypoint to wireless evidence');
link.click();
await new Promise(resolve=>window.addEventListener('hashchange',resolve,{once:true}));
await p1Tick();
p1Equal([route,p1Select('sim').value,view.a,view.b],['wireless','1',p1Time+60000,p1Time+360000], 'exact SIM and full interval');
p1Assert(p1Open('gaps').open && p1Rows('精细信号空档').length === 1 && p1Rows('空档停启配对').length === 8,'open evidence and exclude other subscriptions');
""", 'gap link', 'diagnostics')

    def test_review(self):
        data = fixture()
        data['sfar'] = [[T, 18, 24, 14, 1, 35, 14]]
        data['failures'] = [[T+2000, None, '路径受限', '受限', 'NWPath', None],
                            [T+2000, None, '连接超时', '超时', 'NWConnection', None]]
        data['failures'] += [[T+i*10000, None, '路径受限', '受限', 'NWPath', None] for i in range(2,11)]
        self.check_edge(data, REVIEW, 'review', 'diagnostics')

    def test_legacy_and_diagnostics(self):
        payload = fixture()
        for key in ("reporting", "screen", "extraSignal"):
            del payload[key]
        self.check_edge(payload, LEGACY, "legacy", "wireless")
        for path in filter(None, os.environ.get("P1_INSIGHTS_OLD_REPORT", "").split(os.pathsep)):
            with self.subTest(path=path):
                match = REPORT.search(read(Path(path)))
                self.assertIsNotNone(match, "expected embedded report data")
                self.check_edge(json.loads(match[1]), LEGACY, "legacy", "wireless")

    def test_legacy_gap_evidence(self):
        payload = fixture()
        del payload['reporting'], payload['screen']
        self.check_edge(payload, LEGACY_GAP, 'legacy gap evidence', 'wireless')


if __name__ == "__main__":
    unittest.main()
