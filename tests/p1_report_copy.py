"""Check report copy and retained interactions in local Edge, using synthetic reports.

Usage: python -B tests/p1_report_copy.py [--browser PATH]
"""

import argparse
from html import unescape
import json
from pathlib import Path
import re
import subprocess
import tempfile

from p0_metrics import BASE, ROOT, find_browser
from p1_source_help import fixture as source_fixture
from report_assets import page


def fixture(legacy):
    data = source_fixture('short' if legacy else 'mixed')
    if legacy:
        data['signal'] = [row for row in data['signal'] if row[2] != 'LTE']
        data['ltehist'][1][3:] = range(12, 0, -1)
    else:
        data['nrhist'].insert(1, [BASE + 350_000, 816707, 300_000, *range(12, 0, -1)])
        data['nrhist'].append([BASE + 1_220_000, 816707, 1, *range(1, 13)])
        data['quality'] = {'version': 1, 'sources': [
            {'id': 'fixture', 'name': '合成来源', 'status': 'partial', 'seen': 5,
             'accepted': 3, 'rejected': 1, 'skipped': 1, 'unit': '行'},
        ]}
    return data


CHECKS = r"""
(() => {
const check = (condition, label) => { if (!condition) throw Error(label); };
const equal = (actual, expected, label) =>
  check(JSON.stringify(actual) === JSON.stringify(expected), `${label}: ${JSON.stringify(actual)} != ${JSON.stringify(expected)}`);
const normalize = value => value.replace(/\s+/g, ' ').trim();
const text = el => normalize(el.textContent);
const q = selector => {
  const el = document.querySelector(selector);
  check(el, `找不到 ${selector}`);
  return el;
};
const all = selector => [...document.querySelectorAll(selector)];
const shown = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility === 'visible';
const click = selector => {
  const el = q(selector);
  check(shown(el) && !el.disabled, `${selector} 不可点击`);
  el.click();
};
const choose = (selector, value) => {
  const control = q(selector);
  check(shown(control) && [...control.options].some(el => el.value === value && !el.disabled), `${selector} 不提供 ${value}`);
  control.value = value;
  control.dispatchEvent(new Event('change', {bubbles: true}));
};
const settle = () => new Promise(resolve => setTimeout(resolve, 45));

// Look at mounted text and popup payloads, including display:none, closed details and inert templates.
// Match redundant prose, leaving short labels, time bases, readings and interpretation limits free to change wording.
const obsolete = [
  /每柱为原窗的整窗权重占比|柱宽为可见时长|每柱的宽度为原窗可见时长|色段高度为整个原窗的权重占比/,
  /顶边标出重叠位置|重叠窗分层|各柱独立为\s*100%|底边短线可定位不足\s*1\s*像素/,
  /组内按有效测量点计数，每点等权|图上每\s*[\d.,]+\s*(?:毫秒|ms|秒|分钟|小时)\s*一组/,
  /吞吐色柱从零轴填到原区间均速|柱和横记分别取组内最高、最低|零速在轴下留色记/,
  /每个点为一条原始记录，空白表示无记录|细线为同一方向的组内极值|色条表示有记录，空白表示未观测/,
  /每点一条记录，重值叠放；点位置不代表权重|每十倍区间按\s*1、2、5\s*分档；柱高表示各档占比/,
  /横轴：RTT（ms，对数）；纵轴：不超过该 RTT 的有效摘要行比例。切换曲线不改变坐标轴/,
  /短线标示记录时点，条带为区间并集，百分比以选区时长为分母/,
  /按诊断包内可用记录统计，不随时间选区或记录筛选变化。各来源的时间范围、记录粒度和适用条件不同/,
];
const violations = new Map();
function scan(stage) {
  if (document.querySelector('#overview [data-scale-note], #chart [data-scale-note]'))
    violations.set('旧图表说明容器', stage);
  const examine = value => {
    const copy = normalize(value);
    for (const pattern of obsolete) {
      const match = copy.match(pattern);
      if (match && !violations.has(match[0])) violations.set(match[0], stage);
    }
  };
  function walk(root) {
    for (const el of root.querySelectorAll('*')) {
      if (el.closest('script,style')) continue;
      for (const attr of el.attributes) {
        if (/^(?:aria-|data-|title$|alt$|placeholder$)/.test(attr.name)) examine(attr.value);
      }
      if (!el.children.length || el.matches('p,small,span,div,button,summary,aside,dialog')) examine(el.textContent);
      if (el.content instanceof DocumentFragment) walk(el.content);
    }
  }
  walk(document.body);
}

function help(selector, intro, timing, stage) {
  click(selector);
  const popup = q('[role="tooltip"]');
  const copy = text(popup);
  check(shown(popup) && copy.length <= 160 && intro.test(copy) && timing.test(copy), `${stage} 缺少简短简介或原始时间口径：${copy}`);
  scan(stage);
  document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
  check(!shown(popup), `${stage} 信息窗口不可关闭`);
}

const pageNames = {summary:'概览', wireless:'蜂窝信号', performance:'网络性能', diagnostics:'基带诊断'};
async function visit(name) {
  click('#head button[aria-label="切换导航"]');
  await settle();
  const sidebar = q('#side');
  check(document.body.classList.contains('drawer') && sidebar.getBoundingClientRect().right > 0, '窄屏侧栏打开');
  equal(text(q('#brand-name')), 'iPhone 蜂窝分析', '报告侧栏显示项目名');
  equal(all('#side nav a').map(el => el.hash), ['#summary', '#wireless', '#performance', '#diagnostics'], '侧栏四个页面');
  equal(all('#side nav a').map(text), Object.values(pageNames), '侧栏页面名称与顺序');
  check(text(sidebar).includes('Synthetic iPhone'), '侧栏保留设备信息');
  scan(`侧栏 ${name}`);
  const changed = location.hash !== '#' + name;
  const ready = changed ? new Promise(resolve => addEventListener('hashchange', resolve, {once:true})) : null;
  click(`#side a[href="#${name}"]`);
  await ready;
  await settle();
  check(!document.body.classList.contains('drawer') && q('#side [aria-current="page"]').hash === '#' + name,
    `侧栏定位并收起 ${name}`);
  const label = pageNames[name];
  equal(text(q('#head h1')), label, '页面标题');
  equal(document.title, `${label} · Synthetic iPhone · iPhone 蜂窝分析`, '浏览器标签');
  if (name !== 'summary') equal(text(q('#chart .rail h3')), `${label}时间线`, '时间线标题');
  if (name === 'wireless' || name === 'performance') equal(text(q('#insights h3')), `${label}分析`, '分析标题');
  scan(name);
}

function canvasPainted(canvas) {
  if (!shown(canvas) || !canvas.width || !canvas.height) return false;
  const rgba = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
  for (let i = 4; i < rgba.length; i += 4) {
    if (rgba[i] !== rgba[0] || rgba[i+1] !== rgba[1] || rgba[i+2] !== rgba[2] || rgba[i+3] !== rgba[3]) return true;
  }
  return false;
}

function overviewMark(mark, time) {
  const nav = view.nav, box = nav.box.getBoundingClientRect();
  const x = time == null ? (mark.x1 + mark.x2) / 2 : nav.x(time);
  const y = (mark.y1 + mark.y2) / 2;
  const event = new PointerEvent('pointermove', {clientX: box.left+x, clientY: box.top+y});
  nav.box.dispatchEvent(event);
  check(!nav.tip.hidden, '首图悬浮读数');
  scan('首图悬浮读数');
  return () => {
    // Synthetic pointer input is not captured by the browser. Use the same release handler as a click.
    nav.drag = {a: view.a, b: view.b};
    nav.box.dispatchEvent(new PointerEvent('pointerup', {clientX: event.clientX, clientY: event.clientY}));
  };
}

async function closeDialog() {
  click('#dialog button[aria-label="关闭"]');
  await settle();
  check(!q('#dialog').open, '弹窗关闭');
}

async function wireless() {
  await visit('wireless');
  const helpButton = '#overview .overviewHelp .hint';
  const nrPeriod = LEGACY ? /10\s*秒/ : /300\s*秒|5\s*分钟/;
  const nrMeaning = /(?:NR|信号强度|RSRP).*(?:分档|权重|比例)/;
  const percentages = ['0%', '25%', '50%', '75%', '100%'];
  equal(all('#overview .leftAxis span').slice(0, 5).map(text), percentages, 'NR 堆叠百分比轴');
  const legend = all('#overview .legend3 span');
  check(canvasPainted(q('#navBox canvas')) && legend.length === 6 && legend.every(el => shown(el) && /dBm/.test(text(el))), 'NR 首图及分档图例');
  if (!LEGACY) {
    const [first, overlap] = view.nav.marks.filter(mark => !mark.locator);
    check(first.x2 > overlap.x1 && first.y2 < overlap.y1, '重叠 NR 原窗仍分层');
    check(view.nav.marks.some(mark => mark.locator && mark.record.end - mark.record.t === 1), '1 ms 窄窗仍可定位');
  }
  for (const [mode, expected] of [['all','23.1%'], ['idle','28.6%'], ['conn','21.1%']]) {
    choose('#binMode', mode);
    help(helpButton, nrMeaning, nrPeriod, `NR ${mode}`);
    const record = tracks.histnr.records[0], mark = view.nav.marks.find(m => m.record === record && !m.locator);
    check(mark && !mark.group && mark.x2 > mark.x1, 'NR 原窗保持独立');
    const pin = overviewMark(mark);
    check(text(view.nav.tip).includes(expected), `NR ${mode} 显示整窗最强档 ${expected}`);
    pin();
    check(view.lock && view.target === record, `NR ${mode} 选中原始窗口`);
  }
  click('#lane-histnr .laneOpen');
  check(q('#dialog').open && text(q('#dialog .binValues')).includes(LEGACY ? '10 秒' : '300 秒'), 'NR 明细原始窗长');
  check([...q('#dialog .facts').children].some(el => text(el).includes('816707')), 'NR 明细原指标');
  help('#dialog .title .hint', nrMeaning, nrPeriod, 'NR 原窗信息');
  scan('NR 原窗弹窗');
  await closeDialog();

  click('#chart .rail .title button.plain');
  check(q('#dialog').open, '轨道选择打开');
  const track = '#dialog .trackChoice:has(input[value="histnr"])';
  help(`${track} .hint`, nrMeaning, nrPeriod, '轨道选择 NR 信息');
  click(`${track} label`);
  click('#apply');
  await settle();
  check(!document.querySelector('#lane-histnr'), '取消 NR 轨道后真实隐藏轨道');

  choose('#overviewRat', 'LTE');
  if (LEGACY) {
    for (const [key, id, duration, weight] of [['lte816656', 816656, 45, 1], ['lte816657', 816657, 75, 12]]) {
      choose('#overviewLteMetric', key);
      help(helpButton, /LTE.*(?:原始|权重)/, new RegExp(`${duration}\\s*秒`), `LTE AWD ${id}`);
      const mark = view.nav.marks[0];
      equal([mark.group.weights[0], mark.group.total], [weight, 78], `LTE AWD ${id} 原始权重`);
      const pin = overviewMark(mark);
      check(text(view.nav.tip).includes(String(id)) && text(view.nav.tip).includes('78'), 'LTE 原始指标及权重分母');
      pin();
      check(view.target === tracks[key].records[0], 'LTE AWD 点击绑定原窗');
    }
    equal(all('#overview .legend3 span').map(text), Array.from({length:12}, (_, i) => `档${i}`), 'LTE 原档不附加物理单位');
  } else {
    help(helpButton, /信号强度|测量点/, /(?:1\.5\s*秒|1[ ,]?500\s*(?:毫秒|ms)).*(?:不固定|非固定|不等间隔)/, 'LTE 实测');
    const mark = view.nav.marks[0];
    check(mark.group.total === mark.group.records.length && canvasPainted(q('#navBox canvas')), 'LTE 首图绘制实测点数占比');
    overviewMark(mark, mark.group.records[0].t);
    check(/SIM 1/.test(text(view.nav.tip)) && /dBm/.test(text(view.nav.tip)), 'LTE 实测读数保留订阅与功率单位');
  }
  choose('#overviewRat', 'NR');
  choose('#which', 'nrhist');
  check(all('#grid tbody tr').some(el => text(el).includes('816707')), 'NR 原始表仍可选择');
  scan('切换后 NR 原始表');
}

async function performance() {
  await visit('performance');
  click('#chart .allBtn');
  await settle();
  check(text(q('#overview')).includes('pdp_ip4') && canvasPainted(q('#navBox canvas')), '网络性能首图保留接口与渲染');
  help('#lane-rx .laneName .hint', /下行|接收/, /时长.*(?:4\.75\s*秒|4[ ,]?750\s*毫秒)/, '吞吐均速');
  click('#bounds');
  check(q('#dialog').open && q('#dt0').min < q('#dt1').max && text(q('#dialog')).includes('归档时区'), '自定义时间弹窗保留范围和时区');
  scan('自定义时间范围');
  await closeDialog();
  choose('#statKey', 'rtt');
  check(canvasPainted(q('#distribution')) && canvasPainted(q('#ecdf')), '延迟分布及 ECDF 已绘制');
  equal(all('#metrics .vitals strong').map(text), ['19','19','32','99','99'], '延迟分位基于原始摘要');
  q('#ecdf').dispatchEvent(new KeyboardEvent('keydown', {key:'End', bubbles:true, cancelable:true}));
  check(/99\s*ms.*3\s*条\s*\/\s*3\s*条.*100%/.test(text(q('#statRead'))), 'ECDF 保留最大值、单位及全选区分母');
  help('#metrics .title h3 .hint', /RTT|往返/, /连接摘要|逐连接|写入时刻/, '延迟选区统计');
  choose('#statKey', 'rx');
  choose('#speedWeight', 'duration');
  q('#ecdf').dispatchEvent(new KeyboardEvent('keydown', {key:'End', bubbles:true, cancelable:true}));
  check(/3\.2\s*Mbps.*2\.5\s*秒\s*\/\s*2\.5\s*秒.*100%/.test(text(q('#statRead'))), '按有效时长加权保留速率值及秒分母');
  scan('时长加权分布');
  const curve = '#insights [data-ins-curve="0"]';
  check(!!q('#insights [data-ins-ecdf="0"]').getAttribute('d'), '专业分析的 RTT 曲线已绘制');
  click(curve);
  check(!document.querySelector('#insights [data-ins-ecdf="0"]'), '曲线开关真实移除总曲线');
  click(curve);
  click('#insights [data-ins-open="tail"] summary');
  const tail = 'table[aria-label="RTT 长尾摘要"]';
  check(text(q(`${tail} tbody tr th`)) === '99', '长尾仍显示 P95 原始摘要');
  click(`${tail} tbody button`);
  check(q('#dialog').open && /99\s*ms/.test(text(q('#dialog .detailHero'))) && text(q('#dialog .facts')).includes('A001'),
    '长尾定位打开原始连接记录');
  scan('RTT 摘要弹窗');
  await closeDialog();
}

async function diagnostics() {
  await visit('diagnostics');
  for (const [mode, value, timing] of [['bbDay', 2, /日桶|86[ ,]?400\s*秒/], ['bbHour', 5.1, /小时|3[ ,]?600\s*秒/]]) {
    choose('#energyMode', mode);
    help('#overview .overviewHelp .hint', /能量|mWh/, timing, `能量 ${mode}`);
    const mark = view.nav.marks.find(m => m.record?.key === mode);
    check(mark && canvasPainted(q('#navBox canvas')) && /mWh/.test(text(q('#overview .badge'))), '能量首图渲染及单位');
    check(tracks[mode].pts.some(p => p.v === value), `保留原桶 ${mode}`);
  }
  choose('#reviewRange', '整份诊断');
  const notice = '#insights [data-review-event]';
  check(text(q(notice).closest('tr')).includes('NWPath'), '异常核查保留原通知来源');
  click(notice);
  check(view.lock && view.target?.key === 'failures' && view.target.t === BASE + 1600, '通知定位原始时刻');
  scan('异常通知定位');

  click('#jumpList summary');
  click('#jumpOptions [data-id="quality"]');
  check(!q('#jumpList').open && scrollY > 0, '本页定位跳转数据质量');
  const quality = q('#quality');
  check(/整包/.test(text(q('#quality .quality-heading'))), '质量统计保留整包范围');
  for (const details of quality.querySelectorAll(':scope > details')) {
    check(!details.open, '质量项默认收起');
    details.querySelector(':scope > summary').click();
    check(details.open, '质量项可展开');
  }
  if (LEGACY) {
    check(/未提供来源/.test(text(quality)) && !document.querySelector('table[aria-label="来源与解析计数"]'), '旧报告不推断来源解析结果');
  } else {
    const counts = q('table[aria-label="来源与解析计数"] tbody tr');
    equal([...counts.cells].slice(0, 8).map(text), ['合成来源','部分解析','行','5','3','1','1','75%'], '质量表保留原始计数、单位与分母');
  }
  const nr = all('table[aria-label="整包 NR 分档窗口"] tbody tr').map(row => [...row.cells].slice(1).map(text));
  equal(nr, Array.from({length:3}, () => [LEGACY ? '2' : '7','0','0']), '质量表保留各模式有效窗口数量');
  help('#quality .quality-heading .hint', /质量|来源|字段/, /整包|原始/, '数据质量信息');
  scan('质量分组展开');
}

(async () => {
  try {
    await visit('summary');
    check(text(q('#page')).includes('Synthetic iPhone') && text(q('#page')).includes('2.50 MB'), '概览保留设备和归档大小');
    await wireless();
    await performance();
    await diagnostics();
    await visit('summary');
    check(!document.querySelector('#overview, #quality'), '返回概览卸载上一页');
    check(!violations.size, `冗余文案仍在报告中：${[...violations].map(([copy, stage]) => `${stage}「${copy}」`).join('；')}`);
    document.documentElement.dataset.reportCopy = 'pass';
  } catch (error) {
    document.documentElement.dataset.reportCopyError = error.stack || String(error);
  }
})();
})();
"""


def run(browser, work, legacy):
    name = 'legacy' if legacy else 'modern'
    data = fixture(legacy)
    data['info'].update(产品='Synthetic iPhone', 机型='iPhone00,0', 版本='1.2.3', 归档字节=2_500_000)
    hook = '''<script>window.onerror = (message, source, line, column, error) => {
      document.documentElement.dataset.reportCopyError = error?.stack || String(message);
    };</script>'''
    script = f'<script>const BASE={BASE}, LEGACY={json.dumps(legacy)};{CHECKS}</script>'
    report = work / f'{name}.html'
    report.write_text(page(data).replace('</head>', hook + '</head>', 1)
                      .replace('</body>', script + '</body>', 1), encoding='utf-8')
    cmd = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking', '--no-first-run',
           '--disable-sync', '--host-resolver-rules=MAP * ~NOTFOUND', '--window-size=520,920',
           '--virtual-time-budget=4000', f'--user-data-dir={work / name}', '--dump-dom', report.as_uri() + '#summary']
    result = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    error = re.search(r'data-report-copy-error="([^"]*)"', result.stdout)
    if error or 'data-report-copy="pass"' not in result.stdout:
        raise AssertionError(f'{name}: {unescape(error[1]) if error else result.stderr[-1000:]}')
    print(f'p1_report_copy {name}: PASS')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    browser = parser.parse_args().browser or find_browser()
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_report_copy_', dir=target, ignore_cleanup_errors=True) as work:
        for legacy in (False, True):
            run(browser, Path(work), legacy)


if __name__ == '__main__':
    main()
