"""Check source information popovers in a synthetic standalone report in Edge.

Usage: python -B tests/p1_source_help.py [--browser PATH]
Requires websocket-client for real browser mouse, keyboard and touch input.
"""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from p0_metrics import BASE, ROOT, find_browser, fixture as metrics_fixture
from p1_state_timeline import Browser, debug_target
from report_assets import page


def fixture(case):
    t = BASE
    data = metrics_fixture()
    data['info'].update(capture=t + 1_600_000, internet='pdp_ip4', 时区偏移分钟=0)
    # True QMI gaps differ within each RAT: NR median 250 ms, LTE median 1.5 s.
    data['signal'] = sorted([
        [t + offset, 1, rat, -99 + index, 4 + index, -9, -70 if rat == 'LTE' else None]
        for rat, offsets in [('NR', (0, 125, 250, 375, 625, 875, 1125, 1375, 1625, 2125)),
                             ('LTE', (0, 750, 2250, 5250))]
        for index, offset in enumerate(offsets)
    ])
    data['extraSignal'] = [[t + 500, -85, -8, 3]]  # No same-source interval can be inferred.
    data['nrhist'] = [
        [t + end, 816707, length, *range(1, 13)]
        for end, length in ([(300_000, 300_000), (600_000, 300_000), (900_000, 300_000),
                             (1_200_000, 300_000), (1_210_000, 10_000)] if case == 'mixed' else
                            [(10_000, 10_000), (20_000, 10_000)])
    ]
    data['ltehist'] = [[t + 45_000, 816656, 45_000, *range(1, 13)],
                       [t + 75_000, 816657, 75_000, *range(1, 13)]]
    data['event'] = [[t + offset, category, rat, detail, source] for offset, category, rat, detail, source in [
        (125, '信号等级变化', 'NR', '1 → 4', 'sig.nr.1'),
        (375, '链路评分变化', '', '20 → 40', 'symptomsd netepochs iftype 5'),
        (875, 'IMS 注册快照', 'NR', 'Registered Voice', '5wi.ctr.1'),
        (1000, '制式切换', 'NR', 'LTE → NR', 'sig.1'),
    ]]
    data['changes'] = [[t + 1000, 'LTE', 'NR', 1]]
    data['reg'] = [[t + 600, 1, 36, '可用', '已注册']]
    data['so'] = [[t + 500, 1, 36, 36, 'NR Sub-6', 'nr', True]]
    data['activity'] = [[t + 700, 1, 'NR', 4, None, None, 70]]
    data['speed'] = [[t, 2.5, 1_000_000, 100_000, 3.2, .32],
                     [t + 10_000, 7, 1_100_000, 1_000, 1.25, .001]]
    data['usage'] = [[t - 500, 'pdp_ip4', 100, 70], [t + 10_000, 'pdp_ip4', 2_100_100, 101_070]]
    data['process'] = [[t, t + 5000, 'P1', 'A1', 130, 24]]
    data['energy'] = [[t - 1_000, 86_400, 'BB', 0, 0, 2_000, 2, '原始'],
                      [t, 3_600, 'BB', 0, 0, 5_100, 5.1, '原始'],
                      [t + 500, 3_600, 'BB-Pssi', 0, 0, 12_000, 12, '近似'],
                      [t + 1000, 86_400, 'BB-Pssi', 0, 0, 840, .84, '原始']]
    data['dnsraw'] = [[t + 500, 1]]
    data['pushraw'] = [[t + 750, 1, 0]]
    data['reporting'] = [[t - 300, 1, True], [t + 1200, 1, False]]
    data['screen'] = [[t - 200, True], [t + 1100, False]]
    data['failures'] = [[t + 1600, 1, '路径受限', '受限', 'NWPath', None]]
    if case == 'sparse':
        data['nrhist'] = []
        data['ltehist'] = []
        data['signal'] = data['signal'][:1]
    if case == 'sim':
        # Positive gaps by SIM: [1, 1, 1, 1, 1, 120] and [19, 19, 19, 150] s.
        # Each has a long gap reachable from Data Quality; pooled median is 10 s.
        data['nrhist'] = []
        data['ltehist'] = []
        data['signal'] = sorted([t + seconds * 1000, sim, 'NR', -95, 5, -9, None]
                                for sim, offsets in [(1, (0, 1, 2, 3, 4, 5, 125)), (2, (9, 28, 47, 66, 216))]
                                for seconds in offsets)
    return data


CHECKS = r"""
const p1 = (() => {
  const check = (ok, message) => { if (!ok) throw Error(message); };
  const settle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const tooltip = () => [...document.querySelectorAll('[role="tooltip"]')].find(visible);
  const visible = el => !!el?.getClientRects().length && getComputedStyle(el).visibility === 'visible';
  const normal = value => value.trim().replace(/\s+/g, ' ');
  const lane = key => `#lane-${key} .laneName`;
  const timing = /原始|原窗|周期|分档|间隔|时长|不定|不固定|不等间隔|区间|逐[条次笔]|每[条次笔]|每(?:个)?(?:连接|事务)|(?:按|每)(?:小时|日|天)|快照|离散|通知|事件|汇总|归集|汇编|累计|入库|推导|推算|缺失|未知|没有|不可判定|整包|首末记录|起止时间/;
  function element(selector) {
    const el = document.querySelector(selector);
    check(el, `找不到 ${selector}`);
    return el;
  }
  function trigger(container) {
    const root = typeof container === 'string' ? element(container) : container;
    const button = root.matches('.hint') ? root : root.querySelector('.hint');
    check(button && visible(button) && button.tabIndex >= 0 && !button.disabled,
      `${root.id || normal(root.textContent).slice(0, 60)}：缺少可访问的信息入口`);
    check(normal(button.getAttribute('aria-label') || button.textContent || button.title), '信息入口应有名称');
    return button;
  }
  function hit(selector) {
    const el = element(selector), rect = el.getBoundingClientRect();
    const x = (rect.left + rect.right) / 2, y = (rect.top + rect.bottom) / 2;
    const top = document.elementFromPoint(x, y);
    return {x, y, hit: el.contains(top), top: top?.closest('button, [id]')?.outerHTML.slice(0, 160), scrollY};
  }
  async function control(selector, block) {
    const el = element(selector);
    const attempts = [];
    for (const position of block ? [block] : ['center', 'end', 'nearest']) {
      el.scrollIntoView({block: position, inline: 'nearest', behavior: 'instant'});
      await settle();
      const first = hit(selector);
      await settle();
      const second = hit(selector);
      if (second.hit && first.x === second.x && first.y === second.y && first.scrollY === second.scrollY)
        return [second.x, second.y];
      attempts.push({position, first, second});
    }
    throw Error(`${selector} 在 ${innerWidth}×${innerHeight} 下不可点击：${JSON.stringify(attempts)}`);
  }
  function waitForScroll() {
    if (scrollY > 0) return settle();
    return new Promise((resolve, reject) => {
      const scrolled = () => {
        if (scrollY <= 0) return;
        clearTimeout(timeout);
        window.removeEventListener('scroll', scrolled);
        settle().then(resolve);
      };
      const timeout = setTimeout(() => {
        window.removeEventListener('scroll', scrolled);
        reject(Error('滚轮未能从页首滚动到时间线方向'));
      }, 2000);
      window.addEventListener('scroll', scrolled);
    });
  }
  const touchEvents = [];
  let touchTarget;
  for (const type of ['touchstart', 'touchend', 'pointercancel', 'click']) {
    document.addEventListener(type, event => {
      if (!touchTarget) return;
      touchEvents.push({type, trusted: event.isTrusted, matched: touchTarget.contains(event.target),
        target: event.target.closest('.hint')?.getAttribute('aria-label') ?? event.target.tagName,
        pointerType: event.pointerType});
    }, true);
  }
  function armTouch(selector, x, y) {
    const current = hit(selector);
    check(current.hit && current.x === x && current.y === y,
      `${selector} 触摸前已移位或被覆盖：${JSON.stringify(current)}`);
    touchTarget = element(selector);
    touchEvents.length = 0;
  }
  function readTouch(selector) {
    touchTarget = null;
    const trail = JSON.stringify(touchEvents);
    for (const type of ['touchstart', 'touchend', 'click'])
      check(touchEvents.some(event => event.type === type && event.trusted && event.matched &&
        (type !== 'click' || event.pointerType === 'touch')),
        `${selector} 未收到可信 ${type}：${trail}`);
    return read(`${selector} 窄屏触摸（${trail}）`, true);
  }
  function focusBefore(selector) {
    const icon = trigger(selector);
    const stops = [...document.querySelectorAll('button, a[href], select, input, summary, [tabindex]')]
      .filter(el => !el.disabled && el.tabIndex >= 0 && visible(el));
    const previous = stops[stops.indexOf(icon) - 1];
    check(previous, `${selector}：找不到 Tab 的上一个控件`);
    previous.focus({preventScroll: true});
  }
  function read(label, fit = false) {
    const tip = tooltip();
    check(tip, `${label}：没有可见的信息小窗口`);
    const text = normal(tip.innerText);
    check(text.length && text.length <= 240 && !/(?:undefined|\[object Object\])/.test(text),
      `${label}：信息小窗口缺少简介或不够简洁（${text.length} 字符）：${text}`);
    if (fit) {
      const rect = tip.getBoundingClientRect();
      const viewport = {left: 0, top: 0, right: innerWidth, bottom: innerHeight};
      const inside = (item, bounds, tolerance = 0) => item.left >= bounds.left - tolerance &&
        item.top >= bounds.top - tolerance && item.right <= bounds.right + tolerance && item.bottom <= bounds.bottom + tolerance;
      check(inside(rect, viewport, 1), `${label}：小窗口超出视口 (${JSON.stringify(rect.toJSON())})`);
      // Rounded scroll metrics include non-text overflow. Check the actual text fragments and hit-test
      // them, so cropped or obscured text still fails even when the popup itself is in the viewport.
      const range = document.createRange();
      range.selectNodeContents(tip);
      const lines = [...range.getClientRects()].filter(line => line.width > 0 && line.height > 0);
      check(lines.length && Number(getComputedStyle(tip).opacity) > 0, `${label}：小窗口没有可见文字`);
      for (const line of lines) {
        const y = (line.top + line.bottom) / 2;
        const samples = [line.left + .5, (line.left + line.right) / 2, line.right - .5];
        check(inside(line, viewport) && inside(line, rect) &&
          samples.every(x => tip.contains(document.elementFromPoint(x, y))),
          `${label}：小窗口文字被裁切或遮挡 (${JSON.stringify(line.toJSON())}；小窗口 ${JSON.stringify(rect.toJSON())})`);
      }
    }
    return text;
  }
  function open(container, label, needsTiming = true) {
    const icon = trigger(container);
    document.activeElement.blur();
    icon.focus({preventScroll: true});
    check(document.activeElement === icon, `${label}：信息入口不可聚焦`);
    const text = read(label);
    if (needsTiming) check(text.length >= 12 && timing.test(text), `${label}：缺少原始记录方式：${text}`);
    return text;
  }
  function select(id, value) {
    const input = element(`#${id}`);
    check([...input.options].some(option => option.value === value), `${id} 不提供 ${value}`);
    input.value = value;
    input.dispatchEvent(new Event('change', {bubbles: true}));
  }
  function pageReady(name) {
    const ready = () => document.querySelector(`#nav-${name}[aria-current="page"]`) &&
      document.querySelector('#scopeTotals > div') && document.querySelector('#statKey');
    if (ready()) return settle();
    return new Promise((resolve, reject) => {
      const observer = new MutationObserver(() => {
        if (!ready()) return;
        clearTimeout(timeout);
        observer.disconnect();
        settle().then(resolve);
      });
      observer.observe(document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ['aria-current']});
      const timeout = setTimeout(() => {
        observer.disconnect();
        reject(Error(document.documentElement.dataset.testError || `${name} 未显示选区汇总和统计控件`));
      }, 3000);
    });
  }
  async function route(name) {
    element(`#nav-${name}`).click();
    await pageReady(name);
  }
  function table(key, column) {
    select('which', key);
    const header = [...document.querySelectorAll('#grid th')].find(el => column.test(normal(el.innerText)));
    check(header, `${key}：未找到列 ${column}`);
    return columnHelp(header, key, tableHelp());
  }
  function tableHelp() {
    return open('#records .title', '明细表来源说明');
  }
  function columnHelp(column, key, source) {
    const heading = normal(column.innerText);
    const label = `${key} · ${heading}`;
    const text = open(column, label, false);
    const own = text.split(/[。！？；]/).map(normal).filter(Boolean).filter(part => !source.includes(part));
    check(own.some(part => part !== heading && !/^(?:此|该|本)?(?:字段|列)(?:显示|保留|记录|呈现|为|是)*(?:该|原|日志|报告|记录|对应|中的|的)*(?:值|内容|数值|数据|读数|原值)+$/.test(part)),
      `${label}：缺少该字段自己的含义：${text}`);
    return text;
  }
  function plotHelp(id) {
    const canvas = element(`#${id}`), panel = canvas.parentElement;
    // The histogram and ECDF may share one explicitly labelled information entry.
    return open(panel.querySelector('.hint') ? panel : panel.closest('.dist-plots'), id);
  }
  function scope(label) {
    const rows = [...document.querySelectorAll('#scopeTotals > div')];
    const row = rows.find(el => label.test(el.innerText));
    check(row, `没有对应的选区汇总 ${label}：${rows.map(el => normal(el.innerText)).join('；')}`);
    return open(row, `选区汇总 ${label}`);
  }
  function inventory() {
    const laneKeys = new Set(), tableKeys = new Set();
    return (async () => {
      for (const name of ['wireless', 'performance', 'diagnostics']) {
        await route(name);
        element('#chart .rail .title button.plain').click();
        const options = [...document.querySelectorAll('#dialog .choices input[type="checkbox"]')];
        check(options.length > 0, `${name}：未列出可选择的轨道`);
        const keys = [...new Set(options.map(input => input.value))];
        for (const option of options) option.checked = true;
        element('#apply').click();
        for (const key of keys) {
          open(lane(key), `${name} 轨道 ${key}`);
          laneKeys.add(key);
        }
        for (const option of [...element('#which').options]) {
          const key = option.value;
          select('which', key);
          const source = tableHelp();
          const columns = [...document.querySelectorAll('#grid th')];
          check(columns.length > 0, `${name} 表 ${key}：没有表头`);
          for (const column of columns) columnHelp(column, `${name} 表 ${key}`, source);
          tableKeys.add(key);
        }
      }
      // The inventory uses production registries only to catch a whole track or table being omitted from the UI.
      const absentTracks = Object.keys(tracks).filter(key => !laneKeys.has(key));
      const absentTables = Object.keys(D).filter(key => !tableKeys.has(key));
      check(!absentTracks.length && !absentTables.length,
        `未覆盖轨道 ${absentTracks.join(', ')}；未覆盖明细表 ${absentTables.join(', ')}`);
      return {tracks: laneKeys.size, tables: tableKeys.size};
    })();
  }
  return {check, settle, tooltip, control, waitForScroll, armTouch, readTouch, focusBefore, read, open, select, route,
    pageReady, table, tableHelp, plotHelp, scope, inventory};
})();
"""


NR_WINDOW = r'分档|权重|信号强度|RSRP'
FIVE_MIN = r'(?<!\d)300(?:[.,]0+)?\s*(?:秒|s\b)|(?<!\d)5\s*分钟'
TEN_SEC = r'(?<!\d)10(?:[.,]0+)?\s*(?:秒|s\b)|(?<!\d)10[ ,]?000\s*(?:毫秒|ms\b)'
NR_GAP = r'(?<!\d)250(?:\.0+)?\s*(?:毫秒|ms\b)|(?<!\d)0\.25(?:0*)\s*(?:秒|s\b)'
LTE_GAP = r'(?<!\d)1[ ,]?500\s*(?:毫秒|ms\b)|(?<!\d)1\.5(?:0*)\s*(?:秒|s\b)'
IRREGULAR = r'不固定|非固定|不等间隔|非等间隔|不定[期时]|不规则|并非.*固定|无固定'
MEDIAN = r'中位(?:数|值)|P50'
CONNECTION = r'逐(?:条|连接)|每(?:条|个|次)?(?:连接|摘要)|(?:按|来自|基于|取自).{0,12}(?:连接|摘要)|连接摘要|写入(?:时刻|时间)'
HOUR = r'小时|(?<!\d)3[ ,]?600\s*(?:秒|s\b)'
DAY = r'日桶|天桶|每日|每天|按日|日汇总|日能量|24\s*小时|(?<!\d)86[ ,]?400\s*(?:秒|s\b)'
NOTICE = r'快照|离散|变化|事件|通知|(?:按|随|发生时|触发时).{0,12}(?:记录|上报)|不固定|不定[期时]'


def match(text, required=(), forbidden=()):
    for pattern in required:
        if not re.search(pattern, text, re.I):
            raise AssertionError(f'信息窗口缺少 /{pattern}/：{text!r}')
    for pattern in forbidden:
        if re.search(pattern, text, re.I):
            raise AssertionError(f'信息窗口不应出现 /{pattern}/：{text!r}')
    return text


def tip(browser, container, *required, forbidden=()):
    return match(browser.js(f'p1.open({json.dumps(container)}, {json.dumps(container)})'), required, forbidden)


def table(browser, key, heading, *required, forbidden=()):
    value = browser.js(f'p1.table({json.dumps(key)}, new RegExp({json.dumps(heading)}, "i"))')
    return match(value, required, forbidden)


def table_source(browser, *required, forbidden=()):
    return match(browser.js('p1.tableHelp()'), required, forbidden)


def choose(browser, control, value):
    browser.js(f'p1.select({json.dumps(control)}, {json.dumps(value)}); p1.settle()')


def keyboard_help(browser, selector):
    js = browser.js
    js(f'p1.focusBefore({json.dumps(selector)})')
    browser.key('Tab', 9)
    js(f'p1.settle().then(() => p1.check(document.activeElement.matches({json.dumps(selector)}), "Tab 未抵达信息入口"))')
    text = js(f'p1.read({json.dumps(selector + " 键盘焦点")}, true)')
    browser.key('Escape', 27)
    js('p1.check(!p1.tooltip(), "Esc 应关闭信息窗口")')
    return text


def touch_help(browser, selector, *, scrolled=False):
    js = browser.js
    x, y = js(f'p1.control({json.dumps(selector)})')
    if scrolled:
        js('p1.check(scrollY > 0, "时间线触摸前必须从页首向下滚动")')
    js(f'p1.armTouch({json.dumps(selector)}, {x}, {y})')
    browser.call('Input.dispatchTouchEvent', type='touchStart', touchPoints=[{'x': x, 'y': y}])
    browser.call('Input.dispatchTouchEvent', type='touchEnd', touchPoints=[])
    js('p1.settle()')
    text = js(f'p1.readTouch({json.dumps(selector)})')
    browser.key('Escape', 27)
    return text


def narrow_touch(browser, enabled):
    if enabled:
        browser.call('Emulation.setDeviceMetricsOverride', mobile=False, width=360, height=480, deviceScaleFactor=1)
        browser.call('Emulation.setTouchEmulationEnabled', enabled=True, maxTouchPoints=1)
    else:
        browser.call('Emulation.setTouchEmulationEnabled', enabled=False)
        browser.call('Emulation.clearDeviceMetricsOverride')
    browser.js('p1.settle()')


def verify_input(browser):
    js = browser.js
    target = '#lane-rs .laneName .hint'
    position = js(f'p1.control({json.dumps(target)})')
    js('document.activeElement.blur()')
    browser.hover(position)
    hovered = match(js('p1.read("真实鼠标悬停", true)'), (r'RSRP|接收功率', MEDIAN, NR_GAP, IRREGULAR))
    browser.hover([3, 3])
    js('p1.check(!p1.tooltip(), "移开鼠标后应收起小窗口")')

    # Tab from the preceding focusable element, so the browser opens the tooltip via keyboard traversal.
    if keyboard_help(browser, target) != hovered:
        raise AssertionError('键盘和鼠标应显示相同的来源说明')
    browser.click(target)
    js('p1.settle().then(() => p1.read("点击重新打开", true))')
    browser.click('#theme')
    js('p1.check(!p1.tooltip(), "点击其他控件应关闭信息窗口")')

    narrow_touch(browser, True)
    try:
        js('p1.check(innerWidth === 360 && navigator.maxTouchPoints === 1, "窄屏触摸设置")')
        js('scrollTo({top:0, behavior:"instant"}); p1.settle()')
        js('p1.check(scrollY === 0, "滚轮输入前应在页首")')
        browser.call('Input.dispatchMouseEvent', type='mouseWheel', x=8, y=420, deltaX=0, deltaY=320)
        js('p1.waitForScroll()')
        for selector, required in [(target, (r'RSRP|接收功率', MEDIAN, NR_GAP, IRREGULAR)),
                                   ('#overview .overviewHelp .hint', (NR_WINDOW, FIVE_MIN)),
                                   ('#records .title .hint', (r'信号|测量', MEDIAN, IRREGULAR))]:
            match(touch_help(browser, selector, scrolled=selector == target), required)
    finally:
        narrow_touch(browser, False)


def verify_wireless(browser):
    js = browser.js
    js('p1.route("wireless")')
    overview = '#overview .overviewHelp'
    history = '#lane-histnr .laneName'
    for mode in ('all', 'idle', 'conn'):
        choose(browser, 'binMode', mode)
        tip(browser, history, NR_WINDOW, FIVE_MIN)
        tip(browser, overview, NR_WINDOW, FIVE_MIN)
    match(js('p1.scope(/NR.*分档/)'), (NR_WINDOW, FIVE_MIN))
    table(browser, 'nrhist', r'窗口\s*[/·]?\s*ms|时长', r'窗.{0,5}(?:时长|长度)|持续', NR_WINDOW)
    table_source(browser, NR_WINDOW, FIVE_MIN)
    tip(browser, history, TEN_SEC + r'|短窗|少量.{0,6}短|另有.{0,6}短|少数.{0,6}短|实际.{0,6}(?:每条|逐条)|长度不一|时长不一')

    # Scope changes replace the overview source and must not retain the NR window claim.
    choose(browser, 'overviewRat', 'LTE')
    tip(browser, overview, r'LTE|QMI|信号强度|接收功率', MEDIAN, LTE_GAP, IRREGULAR, forbidden=(FIVE_MIN,))
    choose(browser, 'overviewRat', 'NR')
    tip(browser, overview, FIVE_MIN)
    choose(browser, 'overviewScope', 'rs')
    tip(browser, overview, r'RSRP|接收功率', NR_GAP, IRREGULAR, forbidden=(FIVE_MIN,))
    choose(browser, 'overviewScope', '')

    nr = tip(browser, '#lane-rs .laneName', r'RSRP|接收功率', MEDIAN, NR_GAP, IRREGULAR)
    lte = tip(browser, '#lane-rssi .laneName', r'RSSI|接收信号强度', MEDIAN, LTE_GAP, IRREGULAR)
    table(browser, 'radio', r'^时间$', r'信号|测量|QMI', r'时刻|时间|时间戳')
    table_source(browser, r'信号|测量', MEDIAN, IRREGULAR)
    for group in ('1000', '5000', '10000'):
        choose(browser, 'pointGroup', group)
        if (tip(browser, '#lane-rs .laneName') != nr or tip(browser, '#lane-rssi .laneName') != lte):
            raise AssertionError(f'显示分组 {int(group) / 1000:g} 秒改变了原始 QMI 说明')
        tip(browser, history, FIVE_MIN)

    for key, words in [('bars', r'等级|信号条|哪一级'), ('reg', r'注册|承载'), ('sig', r'承载|模式'),
                       ('services', r'承载|模式'), ('voice', r'语音|IMS'), ('link', r'链路|评分')]:
        tip(browser, f'#lane-{key} .laneName', words, NOTICE,
            forbidden=(r'固定(?:每|采样)|采样(?:点|间隔中位数)|(?:按|每)\s*\d+(?:\.\d+)?\s*(?:秒|毫秒)',))
    table(browser, 'voice', r'类型|事件', NOTICE, forbidden=(NR_GAP, LTE_GAP))
    table(browser, 'chan', r'快照数', r'汇总|分组|快照')
    tip(browser, '#lane-extraSignal .laneName', r'未标订阅|订阅未标', r'未知|不足|无法|未能|未报告|无相邻|不可',
        forbidden=(NR_GAP, LTE_GAP))

    tip(browser, '#metrics .dist-joint-head', r'配对|联合', r'QMI|同条|同一条|同一通知', NR_GAP, IRREGULAR)
    tip(browser, '#metrics :has(> #matrix) h3', r'矩阵|信道|频段', r'快照|相邻')
    tip(browser, '#insights .ins-subtitle h4', r'选区|覆盖', r'信号|快照|通知|分档')
    tip(browser, '#mobility .title h3', r'制式|事件|通知', r'对齐|前后')


def verify_performance(browser):
    browser.js('p1.route("performance")')
    rate = r'区间|各段|逐段'
    duration = r'(?<!\d)4\.75\s*(?:秒|s\b)|(?<!\d)4[ ,]?750\s*(?:毫秒|ms\b)'
    tip(browser, '#lane-rx .laneName', r'下行|接收', rate, r'均[值速]|平均', duration)
    table(browser, 'speed', r'下行', rate, r'均[值速]|平均')
    table_source(browser, rate, duration)
    tip(browser, '#lane-rtt .laneName', r'RTT|往返', CONNECTION)
    table(browser, 'flow', r'^RTT', r'往返|收到.{0,6}(?:响应|回复)')
    table_source(browser, CONNECTION)
    match(browser.js('p1.scope(/RTT.*中位数|往返.*中位数/)'), (r'RTT|往返', CONNECTION))
    table(browser, 'stat', r'P50', r'中位数|百分位', r'整包|聚合|汇总|分组')
    for key in ('push', 'hourdns'):
        tip(browser, f'#lane-{key} .laneName', HOUR, r'汇总|分组|计数|统计|归集')
    tip(browser, '#rank .title h3', r'进程|流量', r'区间|汇总|聚合')

    for measure, source in [('rtt', CONNECTION), ('rx', rate), ('rtt', CONNECTION)]:
        choose(browser, 'statKey', measure)
        tip(browser, '#metrics .title h3', source)
        match(browser.js('p1.plotHelp("distribution")'), (r'分[布档组]|直方图|样本|数值档', source))
        match(browser.js('p1.plotHelp("ecdf")'), (r'累计|ECDF|比例|占比', source))
    tip(browser, '#insights .ins-subtitle:has(h4) h4', r'RTT|往返|分位', CONNECTION)


def verify_diagnostics(browser):
    browser.js('p1.route("diagnostics")')
    overview = '#overview .overviewHelp'
    for key, unit in [('bbDay', DAY), ('bbHour', HOUR), ('bbDay', DAY)]:
        choose(browser, 'energyMode', key)
        other = DAY if key == 'bbHour' else r'小时桶|(?<!\d)3[ ,]?600\s*(?:秒|s\b)'
        tip(browser, overview, r'能量|mWh', unit, forbidden=(other,))
        tip(browser, f'#lane-{key} .laneName', r'能量|mWh', unit, forbidden=(other,))
    table(browser, 'energy', r'^粒度$', DAY, HOUR)
    table_source(browser, DAY, HOUR)
    tip(browser, '#quality .quality-heading', r'质量|完整性|字段可用性|数据一致性', r'整包|原始|来源')
    tip(browser, '#coverage h3', r'覆盖|起止|首末|空档', r'来源|记录')
    match(browser.js('p1.open([...document.querySelectorAll("#coverage .kv")].find(row => '
                     '/信号测量/.test(row.innerText)), "覆盖区信号测量")'), (MEDIAN, IRREGULAR))
    tip(browser, '#insights .review .title h3', r'异常|通知', NOTICE)


def verify_sim_coverage(browser):
    js = browser.js
    gaps = '#quality table[aria-label="长空档明细"]'
    overview = '#overview .overviewHelp'
    gaps_in_seconds = {1: r'(?<![\d.])1(?:\.0+)?\s*(?:秒|s\b)|(?<!\d)1[ ,]?000\s*(?:毫秒|ms\b)',
                       2: r'(?<![\d.])19(?:\.0+)?\s*(?:秒|s\b)|(?<!\d)19[ ,]?000\s*(?:毫秒|ms\b)'}
    for sim in (1, 2):
        js('p1.route("diagnostics")')
        browser.click('#quality > details:has(table[aria-label="长空档明细"]) > summary')
        browser.click('#quality details details:has(table[aria-label="长空档明细"]) > summary')
        row = js(rf'''[...document.querySelectorAll({json.dumps(gaps + ' tbody tr')})]
          .findIndex(row => /^SIM\s*{sim}$/.test(row.querySelector('th').innerText.trim())) + 1''')
        if not row:
            raise AssertionError(f'数据质量长空档明细没有 SIM {sim}')
        browser.click(f'{gaps} tbody tr:nth-child({row}) button')
        js('p1.pageReady("wireless")')
        js(f'p1.check(/SIM\\s*{sim}\\b/.test(document.querySelector("#overview .overviewName").innerText), '
           f'"质量空档未定位到 SIM {sim} 的首图覆盖")')
        tip(browser, overview, MEDIAN, gaps_in_seconds[sim],
            forbidden=(TEN_SEC, gaps_in_seconds[3 - sim]))
        choose(browser, 'overviewScope', '')
        tip(browser, overview, MEDIAN, TEN_SEC, forbidden=tuple(gaps_in_seconds.values()))


def verify_column_help(browser):
    browser.js('p1.route("performance")')
    for key, columns in [('speed', [(r'^时长\s*/\s*s', r'持续|区间.{0,6}(?:长度|有多长)|(?:单条|每条|本条|该条|每个).{0,12}时长|起止.{0,5}(?:差|间隔)',
                                     r'平均收发速率和字节数')]),
                         ('flow', [(r'^收包$', r'(?:接收|收到|收包).{0,10}(?:数据包|包[数量计]|计数|数量)|数据包.{0,10}(?:接收|收到)',
                                    r'路径估值|ECN'),
                                   (r'^ECN\s*标记$', r'ECN|CE|显式拥塞', r'路径估值')])]:
        choose(browser, 'which', key)
        table_help = tip(browser, '#records .title')
        for heading, description, unrelated in columns:
            field = table(browser, key, heading, description, forbidden=(unrelated,))
            if table_help in field:
                raise AssertionError(f'{key} {heading} 复述整表：{field!r}')
            if 'ECN' in heading:
                match(field, (r'拥塞|\bCE\b', r'标[记注]|包数|计数'))


def verify_module_help(browser, route):
    js = browser.js
    js(f'p1.route({json.dumps(route)})')
    if route == 'wireless':
        rows = '#insights .ins-coverage > .ins-lane'
        label = '接口吞吐'
        required = (r'区间', r'覆盖|相交', MEDIAN)
    else:
        grid = 'table[aria-label="同毫秒记录检查"]'
        browser.click(f'#quality > details:has({grid}) > summary')
        rows = f'#quality {grid} > tbody > tr'
        label = '连接摘要'
        required = (r'同(?:一)?毫秒|重复|相同', CONNECTION)
    row_index = js(f'''[...document.querySelectorAll({json.dumps(rows)})]
      .findIndex(row => row.firstElementChild.innerText.trim() === {json.dumps(label)}) + 1''')
    if not row_index:
        raise AssertionError(f'{route} 找不到来源行 {label}')
    selector = f'{rows}:nth-child({row_index}) .hint'
    match(keyboard_help(browser, selector), required)
    narrow_touch(browser, True)
    try:
        match(touch_help(browser, selector), required)
    finally:
        narrow_touch(browser, False)


def start_page(browser, report, route):
    value = json.dumps(report.name)
    if not browser.js(f'location.pathname.endsWith("/" + {value}) && location.hash === "#{route}"'):
        navigation = browser.call('Page.navigate', url=report.as_uri() + '#' + route)
        if error := navigation.get('errorText'):
            raise AssertionError(f'{report.name}: {error}')
    ready = f'''new Promise((resolve, reject) => {{
      let frames = 0;
      function ready() {{
        const expected = location.pathname.endsWith('/' + {value});
        const error = document.documentElement?.dataset.testError;
        if (expected && error) reject(Error(error));
        else if (expected && document.readyState === 'complete' && typeof p1 === 'object')
          p1.pageReady({json.dumps(route)}).then(resolve, reject);
        else if (++frames === 300) reject(Error('报告未加载：' + location.href));
        else requestAnimationFrame(ready);
      }}
      ready();
    }})'''
    try:
        browser.js(ready)
    except AssertionError as error:
        if not re.search(r'execution context.*destroyed|cannot find context', str(error), re.I):
            raise
        browser.js(ready)


def verify(browser, reports):
    start_page(browser, reports['mixed'], 'wireless')
    verify_input(browser)
    coverage = browser.js('p1.inventory()')
    verify_wireless(browser)
    verify_performance(browser)
    verify_diagnostics(browser)

    start_page(browser, reports['short'], 'wireless')
    for container in ('#lane-histnr .laneName', '#overview .overviewHelp'):
        tip(browser, container, NR_WINDOW, TEN_SEC, forbidden=(FIVE_MIN,))
    table(browser, 'nrhist', r'窗口\s*[/·]?\s*ms|时长', r'窗.{0,5}(?:时长|长度)|持续', forbidden=(FIVE_MIN,))
    table_source(browser, TEN_SEC, forbidden=(FIVE_MIN,))
    tip(browser, '#insights .ins-subtitle h4', forbidden=(FIVE_MIN,))
    start_page(browser, reports['sparse'], 'wireless')
    tip(browser, '#lane-rs .laneName', r'RSRP|接收功率', r'未知|不足|无法|未能|未报告|无相邻|不可',
        forbidden=(NR_GAP, LTE_GAP))
    table(browser, 'nrhist', r'窗口\s*[/·]?\s*ms|时长', r'窗.{0,5}(?:时长|长度)|持续', forbidden=(TEN_SEC, FIVE_MIN))
    table_source(browser, r'没有|不足|未知|无法|未报告|无[可有效记录]', forbidden=(TEN_SEC, FIVE_MIN))

    start_page(browser, reports['mixed'], 'wireless')
    failures = []
    for label, check, args in [('列说明', verify_column_help, ()), ('洞察来源覆盖', verify_module_help, ('wireless',)),
                               ('质量同毫秒检查', verify_module_help, ('diagnostics',))]:
        try:
            check(browser, *args)
        except AssertionError as error:
            failures.append(f'{label}：{error}')
    start_page(browser, reports['sim'], 'diagnostics')
    try:
        verify_sim_coverage(browser)
    except AssertionError as error:
        failures.append(f'质量跳转 SIM 覆盖：{error}')
    if failures:
        raise AssertionError('\n'.join(failures))
    print(f'p1_source_help: PASS ({coverage["tracks"]} tracks, {coverage["tables"]} detail tables)')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', help='Edge or Chromium executable')
    args = parser.parse_args()
    try:
        from websocket import create_connection
    except ImportError as error:
        raise SystemExit('Install websocket-client for local Edge input: python -m pip install websocket-client') from error

    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_source_help_', dir=target, ignore_cleanup_errors=True) as temp:
        work = Path(temp)
        reports = {}
        errors = "<script>addEventListener('error', e => document.documentElement.dataset.testError = e.error?.stack || e.message);</script>"
        for case in ('mixed', 'short', 'sparse', 'sim'):
            report = work / f'{case}.html'
            source = page(fixture(case)).replace('</head>', errors + '</head>', 1)
            source = source.replace('</body>', f'<script>{CHECKS}</script></body>', 1)
            report.write_text(source, encoding='utf-8')
            reports[case] = report
        profile = work / 'profile'
        with subprocess.Popen([
            args.browser or find_browser(), '--headless=new', '--disable-gpu', '--disable-background-networking',
            '--disable-component-update', '--host-resolver-rules=MAP * ~NOTFOUND', '--no-first-run',
            '--no-default-browser-check', '--remote-debugging-port=0', '--window-size=1360,980',
            f'--user-data-dir={profile}', reports['mixed'].as_uri() + '#wireless',
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
            try:
                socket = create_connection(debug_target(process, profile), timeout=30, suppress_origin=True)
                try:
                    verify(Browser(socket), reports)
                finally:
                    socket.close()
            finally:
                if process.poll() is None:
                    process.terminate()


if __name__ == '__main__':
    main()
