"""Drive the synthetic timeline readout in local Edge/Chromium over CDP.

Usage: python -B tests/p1_readout_inner_scroll.py [--browser PATH]
Requires websocket-client.
"""

import argparse
from contextlib import closing
import json
from pathlib import Path
import subprocess
import tempfile

from p0_metrics import BASE, ROOT, find_browser
from p1_state_timeline import Browser, debug_target, ready
from p1_timeline import fixture as timeline_fixture
from report_assets import page


def fixture():
    data = timeline_fixture()
    data['info']['时区偏移分钟'] = 0
    data['changes'] = [[BASE + 1200, 'LTE', 'NR', 1], [BASE + 5600, 'NR', 'LTE', 1]]
    data['event'] = [[t, '制式切换', after, f'{before} → {after}', f'sig.{sim}']
                     for t, before, after, sim in data['changes']]
    data['snap'] = [[BASE + at, 1, 'X01', 'NR', 78, 626666, None, 1, 7742,
                     '001-01', 0, None, BASE + at, trigger, None]
                    for at, trigger in [(2200, 'kBaseband'), (5100, 'kClientRefresh')]]
    data['failures'] = [[BASE + 3000, 1, '路径受限', '受限', 'NWPath', None]]
    data['sfar'] = [[BASE + 3000, 37, 32, 29, 4, 100, 35, 0, 0, 4096, 512, *([0] * 6)]]
    data['signal'] = [[BASE + at, 1, 'NR', power, 4, -9, None]
                      for at, power in [(0, -103), (1400, -91), (4700, -96), (7000, -99)]]
    # A seven-second Overview. The constant cell and single-SIM RAT span have
    # their connectors at the vertical center of their plots.
    data['nrhist'] = [[BASE + 7000, 816707, 7000, 10, *([0] * 11)]]
    return data


CHECKS = r"""
const p1 = (() => {
  const q = (s, root = document) => root?.querySelector(s);
  const all = (s, root = document) => root ? [...root.querySelectorAll(s)] : [];
  const panel = () => q('#chart .inspector');
  const lanes = () => all('#chart .plots .lane');
  const readings = () => all('.insList button[data-key]', panel());
  const r = el => el.getBoundingClientRect();
  const css = el => getComputedStyle(el);
  const text = el => el?.textContent.trim() ?? '';
  const clockAt = ms => new Date(BASE + ms).toISOString().slice(5, 23).replace('T', ' ');
  const tol = 2;
  const check = (ok, label) => { if (!ok) throw Error(`${innerWidth}×${innerHeight} ${location.hash}: ${label}`) };
  const equal = (actual, wanted, label) => check(JSON.stringify(actual) === JSON.stringify(wanted),
    `${label}: got ${JSON.stringify(actual)}, wanted ${JSON.stringify(wanted)}`);
  const near = (actual, wanted, label, tolerance = tol) => check(Math.abs(actual - wanted) <= tolerance,
    `${label}: got ${actual}, wanted ${wanted} ± ${tolerance}`);
  async function settle(frames = 3) {
    while (frames-- > 0) await new Promise(resolve => requestAnimationFrame(resolve));
  }
  const shown = el => !!el?.checkVisibility({visibilityProperty: true, opacityProperty: true}) &&
    r(el).width > 0 && r(el).height > 0;
  const covers = (el, x, y) => el?.contains(document.elementFromPoint(x, y));
  const center = el => { const b = r(el); return [b.left + b.width / 2, b.top + b.height / 2] };
  const hittable = el => shown(el) && covers(el, ...center(el));
  function hit(el, name) {
    check(shown(el), `${name} has no visible box`);
    const xy = center(el);
    check(covers(el, ...xy), `${name} is obscured at ${xy.map(v => v.toFixed(1))} by ` +
      `${document.elementFromPoint(...xy)?.outerHTML.slice(0, 110) ?? '(outside viewport)'}`);
    return xy;
  }
  const top = () => Math.max(0, ...all('main > header, #chart .rail, #chart .axis')
    .filter(shown).map(el => r(el).bottom));
  async function place(el, y, offset = 0) {
    check(el, 'missing positioning target');
    scrollTo({top: scrollY + r(el).top + offset - y, behavior: 'instant'});
    await settle();
  }
  async function control(selector, reveal = false) {
    const el = q(selector);
    if (reveal && !hittable(el)) {
      check(el, `missing ${selector}`);
      el.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'});
      await settle();
    }
    return hit(el, selector);
  }
  async function chartStart() {
    const plot = q('#chart .plot');
    await place(plot, 0);
    await place(plot, top() + 30);
    hit(plot, 'first plot');
  }
  const plot = key => q(`#lane-${key} .plot`);
  const label = key => text(q(`#lane-${key} .laneName b`));
  const reading = key => q(`.insList button[data-key="${key}"]`, panel());
  async function plotBand(key, offset) {
    const el = plot(key);
    await place(el, 0);
    await place(el, top() + (innerHeight - top()) * .42, r(el).height / 2);
    const b = r(el);
    const xy = [b.left + b.width * offset / 7000, b.top + b.height / 2];
    check(covers(el, ...xy), `${key} connector is not hittable`);
    return xy;
  }
  async function plotPoint(key, offset) {
    const el = plot(key);
    await place(el, 0);
    await place(el, top() + 45);
    const box = r(el);
    const mark = view.rows.find(row => row.key === key).marks.find(mark => mark.record?.t === BASE + offset);
    check(mark, `${key} has no individual mark at ${offset} ms`);
    const xy = [box.left + (mark.x1 + mark.x2) / 2, box.top + (mark.y1 + mark.y2) / 2];
    check(covers(el, ...xy), `${key} mark is not hittable`);
    return xy;
  }
  function pointReading(key, offset, value, locked) {
    equal(text(q('#readClock')), clockAt(offset), 'readout follows the selected point');
    check(text(q('b', reading(key))).includes(value), `${key} has the wrong reading`);
    equal(!q('#unlock').hidden, locked, 'readout lock');
    equal(!q('#focusTime').disabled, locked, 'timeline lock');
  }
  function tracks() {
    return lanes().map(el => el.id.slice(5));
  }
  function panelBounds() {
    const b = r(panel()), card = r(q('#timeline')), plots = r(q('#chart .plots'));
    check(b.top >= card.top - tol && b.bottom <= card.bottom + tol, 'readout escapes the timeline');
    check(b.top >= top() - tol && b.bottom <= innerHeight + tol,
      `panel spans ${b.top.toFixed(1)}–${b.bottom.toFixed(1)} outside available ${top().toFixed(1)}–${innerHeight}`);
    check(b.left >= plots.right - tol && b.right <= innerWidth + tol,
      'desktop readout must stay beside the plots and fit the viewport');
  }
  function scrollBoxes() {
    return [panel(), ...all('*', panel())].filter(shown).filter(el =>
      ['auto', 'scroll'].includes(css(el).overflowY) && el.scrollHeight - el.clientHeight > 1);
  }
  function scroller() {
    const boxes = scrollBoxes();
    equal(boxes.length, 1, 'insufficient available height must produce one real vertical readout scroller');
    const el = boxes[0], bar = getComputedStyle(el, '::-webkit-scrollbar');
    check(el.clientHeight > 20 && el.scrollWidth <= el.clientWidth + tol,
      'readout viewport is too small or has horizontal overflow');
    check(css(el).scrollbarWidth !== 'none' && bar.display !== 'none' && bar.width !== '0px',
      'vertical scrollbar is hidden by CSS');
    return el;
  }
  const max = el => el.scrollHeight - el.clientHeight;
  function scrollState() { const el = scroller(); return {page: scrollY, y: el.scrollTop, max: max(el)} }
  function noInner() {
    equal(scrollBoxes().length, 0, 'readout that fits must not scroll internally');
    check(![panel(), ...all('*', panel())].filter(shown).some(el => css(el).overflowY === 'scroll'),
      'readout that fits must not force an empty vertical scrollbar');
  }
  function clip(el, b) {
    for (let a = el; a && a !== document.body; a = a.parentElement) {
      const box = r(a), style = css(a);
      if (style.display === 'contents' || style.display === 'inline') continue;
      const x = box.left + a.clientLeft, y = box.top + a.clientTop;
      if (style.overflowX !== 'visible' && !(b.left >= x - tol && b.right <= x + a.clientWidth + tol)) return true;
      if (style.overflowY !== 'visible' && !(b.top >= y - tol && b.bottom <= y + a.clientHeight + tol)) return true;
    }
    return false;
  }
  function fragments(el) {
    const nodes = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), boxes = [];
    for (let node; (node = nodes.nextNode()); ) {
      if (!node.data.trim()) continue;
      const parent = node.parentElement, visibility = css(parent);
      if (visibility.visibility !== 'visible' || parent.closest('[hidden]')) continue;
      const range = new Range();
      range.selectNodeContents(node);
      for (const box of range.getClientRects()) if (box.width > 0 && box.height > 0) boxes.push([parent, box]);
    }
    return boxes;
  }
  function legible(el, name) {
    hit(el, name);
    const boxes = fragments(el);
    check(boxes.length, `${name} has no rendered text`);
    for (const [parent, b] of boxes) {
      const y = b.top + b.height / 2;
      check(b.left >= -tol && b.right <= innerWidth + tol && b.top >= -tol && b.bottom <= innerHeight + tol &&
        !clip(parent, b) && covers(el, b.left + Math.min(2, b.width / 2), y) &&
        covers(el, b.right - Math.min(2, b.width / 2), y), `${name} clips or covers ${text(parent)}`);
    }
  }
  function checkRow(el, name) {
    check(el && text(q('span', el)) && text(q('b', el)), `${name} is missing its track label or reading`);
    legible(el, name);
  }
  function allRows() {
    equal(readings().map(el => el.dataset.key), tracks(), 'readings match the plotted track order');
    const hidden = readings().filter(el => !shown(el) || el.closest('[aria-hidden="true"]') ||
      ['absolute', 'fixed'].includes(css(el).position));
    check(!hidden.length, `${hidden.length} selected readouts are hidden or detached: ${hidden.slice(0, 8).map(el => el.dataset.key).join(', ')}`);
  }
  function fits() {
    panelBounds(); noInner(); allRows();
    for (const el of readings()) checkRow(el, el.dataset.key);
  }
  function compact() { const state = scrollState(); panelBounds(); allRows(); return state }
  function currentLabel(key) {
    const name = label(key);
    const walker = document.createTreeWalker(panel(), NodeFilter.SHOW_TEXT);
    const scroll = scrollBoxes()[0];
    let flowing;
    for (let node; name && (node = walker.nextNode()); ) {
      const el = node.parentElement;
      const value = node.textContent.trim();
      if (!(value === name || value.endsWith(`· ${name}`)) || !shown(el)) continue;
      const range = new Range();
      range.selectNodeContents(node);
      const box = range.getBoundingClientRect();
      if (clip(el, box) || !covers(el, (box.left + box.right) / 2, (box.top + box.bottom) / 2)) continue;
      if (!scroll?.contains(el) || scroll === panel()) return box.top;
      flowing ??= box.top;
    }
    if (flowing !== undefined) return flowing;
    check(false, `current track ${name || key} has no visible readout label`);
  }
  function head(key) {
    const el = q('#readClock'), unlock = q('#unlock'), mode = q('#readoutMode');
    check(!unlock?.hidden && !q('#focusTime')?.disabled && text(el) !== '等待定位', 'lock is not active');
    for (const [node, name] of [[el, 'locked time'], [unlock, 'unlock'], [mode, 'mode control']]) legible(node, name);
    return {time: text(el), y: r(el).top, unlock: r(unlock).top, mode: r(mode).top, track: currentLabel(key)};
  }
  function keepHead(key, before) {
    const now = head(key);
    equal(now.time, before.time, 'scroll changed the locked timestamp');
    for (const field of ['y', 'unlock', 'mode', 'track']) near(now[field], before[field], `${field} moved with the scroll area`);
  }
  function mode(wantsAll) {
    const el = q('#readoutMode');
    check(text(el).includes(wantsAll ? '跟随当前' : '全部读数'), `incorrect mode button: ${text(el)}`);
    return hit(el, 'mode button');
  }
  function follow() {
    panelBounds();
    legible(q('#readClock'), 'follow timestamp');
    const visible = lanes().filter(lane => {
      const box = r(q('.plot', lane));
      return box.top >= top() - tol && box.bottom <= innerHeight + tol;
    });
    check(visible.length, 'fixture has no completely visible plot');
    check(visible.some(lane => hittable(reading(lane.id.slice(5)))), 'follow has no visible reading for the visible plots');
    for (const lane of visible) {
      const el = q('.plot', lane), b = r(el);
      check(covers(el, b.left + b.width * .7, b.top + b.height / 2), `${lane.id} is covered by the readout`);
    }
    return visible.map(el => el.id.slice(5));
  }
  function followedTracks() {
    return follow().filter(key => hittable(reading(key)));
  }
  function offscreenTrack(key) {
    const b = r(plot(key));
    check(b.bottom < top() || b.top > innerHeight, `${key} plot must be offscreen for this scenario`);
    check(!hittable(reading(key)), `${key} reading must start outside the readout viewport`);
  }
  function wheelPoint() {
    const el = scroller(), b = r(el);
    const x = b.left + el.clientLeft + el.clientWidth * .52;
    const y = Math.max(b.top + el.clientTop, top()) + (Math.min(b.bottom, innerHeight) - Math.max(b.top, top())) * .5;
    check(covers(el, x, y), 'scroll viewport is not a hit target');
    return [x, y];
  }
  function gutter() {
    const x = Math.min(innerWidth, document.documentElement.clientWidth) - 5;
    const y = Math.round(Math.max(top() + 5, innerHeight * .64));
    const el = document.elementFromPoint(x, y);
    check(el && !el.closest('.inspector, .plot, .ticks, .navigator'), 'page wheel point is intercepted by chart controls');
    return [x, y];
  }
  function distance(key) { return Math.round(r(plot(key)).top + r(plot(key)).height / 2 - (top() + innerHeight) / 2) }
  function exitDistance() { return Math.ceil(r(q('#timeline')).bottom - r(q('main > header')).bottom + 28) }
  function outside() {
    const card = r(q('#timeline')), next = q('#timeline').nextElementSibling, b = r(panel());
    check(card.bottom <= r(q('main > header')).bottom + tol && !hittable(q('#readClock')) && b.bottom <= r(next).top + tol,
      'readout did not leave with the timeline');
  }
  function edge(which) {
    const el = scroller();
    near(el.scrollTop, which === 'first' ? 0 : max(el), `${which} inner boundary`);
    const rows = readings();
    const row = which === 'first' ? rows[0] : rows.at(-1);
    checkRow(row, `${which} reading (${row.dataset.key})`);
    return row.dataset.key;
  }
  function position() {
    const el = scroller(), first = readings().find(row => el.contains(row) && hittable(row));
    check(first, 'no reading at the saved inner position');
    return {offset: el.scrollTop, key: first.dataset.key};
  }
  function positionKept(before, action) {
    const now = position();
    near(now.offset, before.offset, `${action}: saved inner position`, 4);
    equal(now.key, before.key, `${action}: top visible reading`);
  }
  const fingerprint = () => [text(q('#bounds')), text(q('#span')), text(q('#scopeTotals')),
    text(q('#metrics')), q('#statKey')?.value, text(q('#readClock')), text(q('#timeTag')), text(q('#selectedItem'))];
  let watch, initial, mutations = 0;
  function observe() {
    watch?.disconnect();
    initial = fingerprint();
    // Count identical DOM rewrites as well as observable value changes.
    watch = new MutationObserver(records => { mutations += records.length });
    mutations = 0;
    for (const selector of ['#metrics', '#scopeTotals', '#bounds', '#span']) {
      watch.observe(q(selector), {subtree: true, attributes: true, childList: true, characterData: true});
    }
  }
  function unchanged(action) {
    equal(fingerprint(), initial, `${action} changed selection, lock, or statistics`);
    equal(mutations + watch.takeRecords().length, 0, `${action} rewrote the statistics or selection DOM`);
  }
  const counts = {};
  for (const kind of ['wheel', 'touchmove', 'keydown', 'click', 'pointermove']) {
    addEventListener(kind, e => {
      if (e.isTrusted && e.target.closest?.('#chart, #dialog')) counts[kind] = (counts[kind] ?? 0) + 1;
    }, {capture: true, passive: true});
  }
  function trusted(kind, before) { check((counts[kind] ?? 0) > before, `no trusted ${kind} reached the chart or dialog`) }
  let trace;
  addEventListener('scroll', () => trace?.push(scrollY), {passive: true});
  function traceStart() { trace = [scrollY] }
  async function traceEnd(delta) {
    const end = scrollY;
    const values = [...trace, end];
    trace = undefined;
    check(values.every((y, i) => !i || (y - values[i - 1]) * Math.sign(delta) >= -1),
      `page bounced at the inner boundary: ${values.join(', ')}`);
    await settle(4);
    near(scrollY, end, 'page drifted after the boundary wheel');
  }
  const picker = () => all('#dialog .choices section').map((el, i) => {
    const inputs = all('input[type="checkbox"]', el);
    return {i, available: inputs.map(input => input.value), checked: inputs.filter(input => input.checked).map(input => input.value)};
  });
  function readoutPart(selector, wording) {
    const root = q(selector, panel());
    const node = wording ? all('*', root ?? null).find(el => text(el).includes(wording) &&
      ![...el.children].some(child => text(child).includes(wording))) : root;
    check(shown(node) && fragments(node).length, `${wording ?? selector} is hidden or absent in the panel`);
    return node;
  }
  function revealDelta(selector, wording) {
    const node = readoutPart(selector, wording);
    const b = r(node);
    if (hittable(node) && !clip(node, b)) {
      legible(node, wording ?? selector);
      return 0;
    }
    const el = scroller();
    check(el.contains(node), `${wording ?? selector} is obscured outside the scroll viewport`);
    const viewport = r(el), y = viewport.top + el.clientTop;
    const delta = Math.round((b.top + b.bottom - 2 * y - el.clientHeight) / 2);
    // Clamp before dispatch so reaching an endpoint cannot overscroll the page.
    const available = Math.round(Math.max(-el.scrollTop, Math.min(delta, max(el) - el.scrollTop)));
    check(available !== 0, `${wording ?? selector} is clipped even at the nearest scroll position`);
    return available;
  }
  function phoneLayout() {
    const b = r(panel()), plots = r(q('#chart .plots'));
    check(shown(panel()) && b.top >= plots.bottom - tol && b.left >= -tol && b.right <= innerWidth + tol,
      'the phone readout must flow below its plots and fit the page width');
    check(document.documentElement.scrollWidth <= innerWidth + tol, 'phone report has horizontal overflow');
    noInner(); allRows();
    return {page: scrollY, panel: b.top, lock: text(q('#readClock'))};
  }
  async function phoneStart() {
    await place(panel(), 0);
    await place(panel(), top() + 12);
    phoneLayout();
    legible(q('#readClock'), 'phone readout time');
  }
  function phoneSwipe(distance) {
    const b = r(panel()), upper = Math.max(top() + 10, b.top + 8), lower = Math.min(innerHeight - 10, b.bottom - 8);
    const start = Math.min(lower, Math.max(upper, (upper + lower + distance) / 2));
    const x = b.left + b.width * .55;
    check(start > 0 && start < innerHeight && start - distance > 0 && start - distance < innerHeight &&
      covers(panel(), x, start), `touch must start inside the natural readout (${start} → ${start-distance})`);
    return [x, start];
  }
  function phoneDelta(selector, wording) {
    const node = readoutPart(selector, wording), b = r(node), upper = top();
    if (b.top >= upper && b.bottom <= innerHeight && hittable(node)) {
      legible(node, wording ?? selector);
      return 0;
    }
    let delta = Math.round((b.top + b.bottom - upper - innerHeight) / 2);
    if (Math.abs(delta) < 35) delta = (b.bottom > innerHeight ? 1 : -1) * 35;
    return Math.max(-125, Math.min(125, delta));
  }
  function original(at, expected) {
    const dlg = q('#dialog');
    check(dlg.open && text(q('.detailHero span', dlg)) === clockAt(at) &&
      expected.every(value => text(q('.facts', dlg)).includes(value)),
      `incorrect original endpoint: ${text(q('.detailHero', dlg))} / ${text(q('.facts', dlg))}`);
  }
  return {settle, check, equal, near, control, chartStart, tracks, plotBand, plotPoint, pointReading, fits, compact, noInner,
    scrollState, head, keepHead, mode, follow, followedTracks, offscreenTrack, wheelPoint, gutter, position, positionKept, distance, exitDistance,
    outside, edge, observe, unchanged, trusted, counts, picker, revealDelta, original, traceStart, traceEnd,
    phoneLayout, phoneStart, phoneSwipe, phoneDelta,
    clockAt, rowSelector: key => `.insList button[data-key="${key}"]`, legibleSelector: s => legible(q(s), s)};
})();
"""


class Edge(Browser):
    def resize(self, width, height, *, touch=False):
        self.call('Emulation.setDeviceMetricsOverride', mobile=touch, width=width, height=height,
                  deviceScaleFactor=1)
        self.call('Emulation.setTouchEmulationEnabled', enabled=touch)
        self.js(f'p1.settle(6).then(() => p1.equal([innerWidth,innerHeight], [{width},{height}], "viewport"))')

    def click(self, selector, *, reveal=False):
        self.click_at(self.js(f'p1.control({json.dumps(selector)}, {json.dumps(reveal)})'))

    def click_at(self, xy, count=1):
        super().click_at(xy, count=count)
        self.js('p1.settle()')

    def key(self, key, code):
        super().key(key, code)
        self.js('p1.settle(22)' if key in ('Home', 'End') else 'p1.settle()')

    def wheel(self, delta, *, inside=True):
        x, y = self.js('p1.wheelPoint()' if inside else 'p1.gutter()')
        self.call('Input.dispatchMouseEvent', type='mouseWheel', x=x, y=y, deltaX=0, deltaY=delta)
        self.js('p1.settle(10)')

    def swipe(self, distance, xy):
        x, y = xy
        self.call('Input.dispatchTouchEvent', type='touchStart', touchPoints=[{'x': x, 'y': y}])
        for step in range(1, 7):
            self.call('Input.dispatchTouchEvent', type='touchMove',
                      touchPoints=[{'x': x, 'y': y - distance * step / 6}])
            self.js('p1.settle(1)')
        self.js('p1.settle(6)')  # End the gesture without an uncontrolled fling.
        self.call('Input.dispatchTouchEvent', type='touchEnd', touchPoints=[])
        self.js('p1.settle(10)')

    def tap(self, xy):
        self.call('Input.dispatchTouchEvent', type='touchStart', touchPoints=[{'x': xy[0], 'y': xy[1]}])
        self.call('Input.dispatchTouchEvent', type='touchEnd', touchPoints=[])
        self.js('p1.settle(6)')


PICKER = '#chart .rail button[onclick="pick()"]'
CLOSE = '#dialog button[aria-label="关闭"]'
INTERVALS = (
    ('changes', 'state', 3500, '两次通知间隔', (1200, 5600), (('LTE', 'NR'), ('NR', 'LTE'))),
    ('cell', 'snapshot', 3800, '不代表连续驻留', (2200, 5100), (('X01', 'kBaseband'), ('X01', 'kClientRefresh'))),
)


def pick(browser, keys):
    browser.click(PICKER, reveal=True)
    for group in browser.js('p1.picker()'):
        available, checked = set(group['available']), set(group['checked'])
        wanted = available if keys == 'all' else available.intersection(keys)
        if wanted == checked:
            continue
        toggle = f'#dialog .choices section:nth-child({group["i"] + 1}) .title button'
        if wanted == available:
            browser.click(toggle, reveal=True)
            continue
        if not wanted and len(checked) > 2:
            if checked != available:
                browser.click(toggle, reveal=True)
            browser.click(toggle, reveal=True)
            continue
        for key in sorted(checked ^ wanted):
            browser.click(f'#dialog input[value="{key}"]', reveal=True)
    browser.click('#apply', reveal=True)
    actual = set(browser.js('p1.tracks()'))
    if keys == 'all':
        assert len(actual) >= 20, actual
    else:
        assert actual == set(keys), actual


def mode(browser, all_readings):
    if browser.js("document.querySelector('#readoutMode').textContent.includes('跟随当前')") != all_readings:
        browser.click('#readoutMode')
    browser.js(f'p1.mode({json.dumps(all_readings)})')


def lock(browser, key, offset):
    browser.click_at(browser.js(f'p1.plotBand({json.dumps(key)}, {offset})'))
    return browser.js(f'p1.head({json.dumps(key)})')


def verify_basic_readout(browser):
    js = browser.js
    browser.resize(1360, 850)
    pick(browser, ['rs', 'sn', 'rq', 'changes', 'cell'])
    browser.click('#chart .allBtn', reveal=True)
    js('p1.chartStart()')
    mode(browser, True)
    js('p1.fits()')
    mode(browser, False)
    js('p1.fits()')
    before = js('p1.follow()')
    browser.wheel(185, inside=False)
    after = js('p1.follow()')
    assert before != after, 'page wheel did not change the visible tracks'
    lock(browser, 'changes', 3500)
    browser.click('#selectedItem [data-state-endpoint="end"]')
    js('p1.original(5600, ["NR", "LTE"])')
    browser.click(CLOSE)
    browser.click('#unlock')
    js("p1.equal(document.querySelector('#readClock').textContent, '等待定位', 'unlock clears time')")

    # Also exercise an individual point through the browser's real mouse events.
    xy = js('p1.plotPoint("rs", 1400)')
    hover_count = js('p1.counts.pointermove ?? 0')
    browser.hover(xy)
    js(f'p1.trusted("pointermove", {hover_count}); p1.pointReading("rs", 1400, "91 dBm", false)')
    browser.click_at(xy)
    js('p1.pointReading("rs", 1400, "91 dBm", true)')
    browser.click('#selectedItem button')
    js('p1.original(1400, ["91"])')
    browser.click(CLOSE)
    browser.click('#unlock')


def inner_move(browser, delta, heading, key, action):
    js = browser.js
    before = js('p1.scrollState()')
    wheel_count = js('p1.counts.wheel ?? 0')
    browser.wheel(delta)
    after = js('p1.scrollState()')
    js(f'p1.trusted("wheel", {wheel_count}); p1.keepHead("{key}", {json.dumps(heading)}); '
       f'p1.unchanged({json.dumps(action)})')
    assert abs(after['page'] - before['page']) <= 2, f'{action} moved the page: {before} → {after}'
    assert (after['y'] - before['y']) * (1 if delta > 0 else -1) > 2, f'{action} did not move the readout: {before} → {after}'
    return after


def boundary(browser, delta):
    js = browser.js
    el = js('p1.scrollState()')
    # A fresh wheel at either exhausted edge must reach the page consistently.
    for _ in range(2):
        js('p1.traceStart()')
        browser.wheel(delta)
        now = js('p1.scrollState()')
        assert abs(now['page'] - el['page'] - delta) <= 3, f'wheel did not hand off {delta}px: {el} → {now}'
        assert abs(now['y'] - el['y']) <= 2, f'boundary rebounded: {el} → {now}'
        js(f'p1.traceEnd({delta}).then(() => p1.unchanged("readout boundary wheel"))')
        el = now


def verify_manual_follow(browser):
    js = browser.js
    browser.resize(1090, 430)
    pick(browser, 'all')
    browser.click('#chart .allBtn', reveal=True)
    js('p1.chartStart()')
    js('p1.mode(false)')  # Start and stay in the default follow mode.
    locked = lock(browser, 'changes', 3500)

    # Move well below the locked plot using the page wheel. The readout should
    # initially point at this part of the chart, while the lock stays on changes.
    browser.wheel(js('p1.distance("qBE")'), inside=False)
    state = js('p1.compact()')
    heading = js('p1.head("changes")')
    assert heading['time'] == locked['time'], 'external page wheel changed the locked time'
    middle = js('p1.followedTracks()')
    assert middle and 2 < state['y'] < state['max'] - 2, f'follow did not align to the middle-lower tracks: {middle}, {state}'
    js('p1.offscreenTrack("rs"); p1.offscreenTrack("sfar"); p1.observe()')

    inner_move(browser, -state['y'], heading, 'changes', 'manual follow scroll to the offscreen first track')
    js('p1.check(p1.edge("first") === "rs", "manual follow did not expose the first track"); p1.mode(false)')
    # A pointer move within the readout and idle frames must not snap it back.
    browser.hover(js('p1.wheelPoint()'))
    js('p1.settle(8).then(() => { p1.edge("first"); p1.unchanged("waiting after a manual scroll") })')
    state = js('p1.scrollState()')
    inner_move(browser, state['max'] - state['y'], heading, 'changes', 'manual follow scroll to the offscreen last track')
    js('p1.check(p1.edge("last") === "sfar", "manual follow did not expose the last track"); p1.mode(false)')

    # A new page wheel takes back control of alignment without changing the lock.
    browser.wheel(js('p1.distance("rtt")'), inside=False)
    state = js('p1.compact()')
    after = js('p1.followedTracks()')
    assert after and not set(after).intersection(middle) and state['y'] < state['max'] - 2, (
        f'outside wheel did not realign after manual scrolling: {middle} → {after}, {state}')
    js(f'p1.mode(false); p1.equal(p1.head("changes").time, {json.dumps(locked["time"])}, "realignment cleared the lock"); '
       'p1.unchanged("outside page wheel realignment")')
    browser.click('#unlock')


def verify_dense(browser):
    js = browser.js
    browser.resize(1090, 500)
    pick(browser, 'all')
    browser.click('#chart .allBtn', reveal=True)
    js('p1.chartStart()')
    mode(browser, True)
    js('p1.compact()')
    heading = lock(browser, 'changes', 3500)
    js('p1.compact(); p1.observe()')
    state = js('p1.scrollState()')
    if state['y'] > 2:
        inner_move(browser, -state['y'], heading, 'changes', 'wheel to the first reading')
    js('p1.edge("first")')
    boundary(browser, -34)
    heading = js('p1.head("changes")')
    state = inner_move(browser, 75, heading, 'changes', 'wheel inside the readout')
    inner_move(browser, state['max'] - state['y'], heading, 'changes', 'wheel to the last reading')
    last = js('p1.edge("last")')
    assert last == 'sfar', f'fixture lost the last SFA TCP track: {last}'
    boundary(browser, 34)

    # Focus setup does not scroll; the actual End/Home defaults and activation
    # go through DevTools keyboard events and must reach the panel, not the page.
    page_y = js('scrollY')
    heading = js('p1.head("changes")')
    js(f'document.querySelector(p1.rowSelector({json.dumps(last)})).focus({{preventScroll:true}})')
    key_count = js('p1.counts.keydown ?? 0')
    browser.key('Home', 36)
    js(f'p1.trusted("keydown", {key_count}); p1.edge("first"); p1.near(scrollY, {page_y}, "Home moved the page")')
    browser.key('End', 35)
    js(f'p1.edge("last"); p1.near(scrollY, {page_y}, "End moved the page"); '
       f'p1.keepHead("changes", {json.dumps(heading)}); p1.unchanged("readout keyboard scrolling")')
    browser.key('Enter', 13)
    js('p1.check(document.querySelector("#dialog").open && /SFA.*TCP/.test(document.querySelector("#dialog h3").textContent), "last reading did not open its track")')
    browser.click(CLOSE)
    browser.click('#unlock')
    mode(browser, False)
    before = js('p1.follow()')
    browser.wheel(js('p1.distance("sfar") - 220'), inside=False)
    after = js('p1.follow()')
    assert before != after, 'outside wheel did not make the readout follow new tracks'
    browser.wheel(js('p1.distance("sfar")'), inside=False)
    js('p1.check(p1.follow().includes("sfar"), "last plot is not visible before leaving the timeline"); p1.legibleSelector(p1.rowSelector("sfar"))')
    browser.wheel(js('p1.exitDistance()'), inside=False)
    js('p1.outside()')


def show_in_readout(browser, selector, wording=None):
    expression = f'p1.revealDelta({json.dumps(selector)}, {json.dumps(wording)})'
    for _ in range(3):
        if not (delta := browser.js(expression)):
            return
        browser.wheel(delta)
    assert not browser.js(expression), f'{wording or selector} did not scroll into the readout viewport'


def verify_intervals(browser):
    js = browser.js
    browser.resize(1090, 430)
    js('p1.chartStart()')
    mode(browser, False)
    for key, kind, at, wording, ends, expected in INTERVALS:
        heading = lock(browser, key, at)
        page_y = js('scrollY')
        js('p1.scrollState(); p1.observe()')
        selection = f'[data-{kind}-selection]'
        for detail in [wording, *js(f'{json.dumps(ends)}.map(p1.clockAt)')]:
            show_in_readout(browser, selection, detail)
            js(f'p1.keepHead("{key}", {json.dumps(heading)}); p1.near(scrollY, {page_y}, "interval text moved the page")')
        for side, original, facts in zip(('start', 'end'), ends, expected):
            selector = f'[data-{kind}-endpoint="{side}"]'
            show_in_readout(browser, selector)
            js(f'p1.keepHead("{key}", {json.dumps(heading)}); '
               f'p1.near(scrollY, {page_y}, "revealing {kind} endpoint moved the page"); p1.unchanged("endpoint scroll")')
            browser.click(f'.inspector {selector}')
            js(f'p1.original({original}, {json.dumps(facts)})')
            browser.click(CLOSE)
            js('p1.observe()')
        browser.click('#unlock')


def verify_transitions(browser):
    js = browser.js
    browser.resize(1090, 500)
    pick(browser, ['rs', 'sn', 'rq', 'bars', 'cell', 'channel', 'band', 'bw', 'changes', 'rx', 'rtt', 'sfar'])
    browser.click('#chart .allBtn', reveal=True)
    js('p1.chartStart()')
    mode(browser, True)
    js('p1.compact()')
    browser.wheel(125)
    saved = js('p1.position()')
    assert saved['offset'] > 6, f'position fixture did not advance: {saved}'
    page_y = js('scrollY')

    mode(browser, False)
    js('p1.follow(); p1.compact()')
    mode(browser, True)
    js(f'p1.positionKept({json.dumps(saved)}, "mode round trip")')

    browser.click('#panelBtn')
    js('p1.check(!document.querySelector(".inspector").checkVisibility(), "collapse left the panel visible"); p1.noInner()')
    browser.click('#panelBtn')
    js(f'p1.positionKept({json.dumps(saved)}, "expand after collapse"); '
       f'p1.near(scrollY, {page_y}, "mode or visibility controls moved the page")')

    browser.resize(1090, 1000)
    js('p1.fits()')
    browser.resize(1090, 500)
    js(f'p1.positionKept({json.dumps(saved)}, "resize tall and back")')
    for _ in range(2):
        dark = js('document.documentElement.classList.contains("dark")')
        browser.click('#theme')
        js(f'p1.equal(document.documentElement.classList.contains("dark"), {json.dumps(not dark)}, "theme switched"); '
           f'p1.positionKept({json.dumps(saved)}, "theme switch")')

    browser.click(PICKER)
    browser.click('#apply', reveal=True)
    js(f'p1.positionKept({json.dumps(saved)}, "rebuild the same tracks")')
    browser.click('#nav-summary')
    js('p1.check(location.hash === "#summary" && !document.querySelector("#readoutPanel"), "summary did not unmount the chart")')
    browser.click('#nav-wireless')
    js('p1.chartStart()')
    js(f'p1.mode(true); p1.positionKept({json.dumps(saved)}, "return to the wireless page")')


def verify_short_desktop(browser):
    js = browser.js
    browser.resize(1090, 320)
    js('p1.chartStart()')
    mode(browser, True)
    js('p1.compact()')
    heading = lock(browser, 'changes', 3500)
    js('p1.observe()')
    inner_move(browser, 45, heading, 'changes', 'wheel inside a 320px desktop readout')
    mode(browser, False)
    heading = js('p1.head("changes")')
    follow = js('p1.scrollState()')
    js('p1.observe()')
    delta = 30 if follow['max'] - follow['y'] > 30 else -30
    inner_move(browser, delta, heading, 'changes', 'wheel in a locked 320px follow readout')
    browser.click('#unlock')

    pick(browser, ['rs'])
    for height in (320, 430, 850, 320):
        browser.resize(1090, height)
        js('p1.chartStart().then(p1.fits)')
        mode(browser, True)
        js('p1.fits()')
        mode(browser, False)


def verify_readout_on_other_pages(browser):
    browser.resize(1360, 900)
    for route, key in [('performance', 'rtt'), ('diagnostics', 'failures')]:
        browser.click(f'#nav-{route}', reveal=True)
        browser.js('scrollTo(0, 0); p1.settle()')
        pick(browser, [key])
        browser.js(f'p1.fits(); p1.legibleSelector(p1.rowSelector("{key}"))')
    browser.click('#nav-wireless', reveal=True)


def phone_scroll_to(browser, selector, wording=None):
    js = browser.js
    target = f'p1.phoneDelta({json.dumps(selector)}, {json.dumps(wording)})'
    for _ in range(16):
        if not (delta := js(target)):
            return
        before = js('p1.phoneLayout()')
        count = js('p1.counts.touchmove ?? 0')
        browser.swipe(delta, js(f'p1.phoneSwipe({delta})'))
        after = js('p1.phoneLayout()')
        shift = after['page'] - before['page']
        assert shift * (1 if delta > 0 else -1) > 8, f'phone swipe did not scroll the page: {before} → {after}'
        assert abs((after['panel'] - before['panel']) + shift) <= 2, f'phone readout detached from the page: {before} → {after}'
        js(f'p1.trusted("touchmove", {count}); p1.unchanged("touch page scroll through readout")')
    assert not js(target), f'{wording or selector} is unreachable by phone swipes'


def verify_touch(browser):
    js = browser.js
    browser.resize(420, 540, touch=True)
    for key, kind, at, wording, ends, expected in INTERVALS:
        click_count = js('p1.counts.click ?? 0')
        browser.tap(js(f'p1.plotBand("{key}", {at})'))
        js(f'p1.trusted("click", {click_count}); p1.check(!document.querySelector("#focusTime").disabled, "touch did not lock the interval")')
        js('p1.phoneStart().then(p1.observe)')
        selection = f'[data-{kind}-selection]'
        for detail in [wording, *js(f'{json.dumps(ends)}.map(p1.clockAt)')]:
            phone_scroll_to(browser, selection, detail)
        for side, original, facts in zip(('start', 'end'), ends, expected):
            selector = f'.inspector [data-{kind}-endpoint="{side}"]'
            phone_scroll_to(browser, selector)
            browser.tap(js(f'p1.control({json.dumps(selector)})'))
            js(f'p1.original({original}, {json.dumps(facts)})')
            browser.tap(js(f'p1.control({json.dumps(CLOSE)}, true)'))
            js('p1.phoneLayout(); p1.observe()')

        for row in js('p1.tracks().map(p1.rowSelector)'):
            phone_scroll_to(browser, row)
        browser.tap(js(f'p1.control({json.dumps(row)})'))
        js('p1.original(3000, ["37"])')
        browser.tap(js(f'p1.control({json.dumps(CLOSE)}, true)'))
        before = js('p1.phoneLayout()')
        dark = js('document.documentElement.classList.contains("dark")')
        browser.tap(js('p1.control("#theme")'))
        js(f'p1.equal(document.documentElement.classList.contains("dark"), {json.dumps(not dark)}, "theme switched"); '
           f'p1.near(scrollY, {before["page"]}, "phone theme switch moved the page"); p1.phoneLayout()')
        js('p1.phoneStart()')
        browser.tap(js('p1.control("#unlock")'))
        js('p1.check(document.querySelector("#unlock").hidden, "phone unlock did not clear lock")')

    browser.resize(420, 400, touch=True)
    pick(browser, ['rs', 'sn'])
    js('p1.phoneStart().then(p1.observe)')
    phone_scroll_to(browser, '.insList button[data-key="sn"]')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', help='Edge or Chromium executable')
    args = parser.parse_args()
    try:
        from websocket import create_connection
    except ImportError as error:
        raise SystemExit('Install websocket-client for local Edge CDP (python -m pip install websocket-client).') from error

    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_readout_inner_scroll_', dir=target,
                                     ignore_cleanup_errors=True) as temp:
        work = Path(temp)
        profile, report = work / 'profile', work / 'report.html'
        errors = "<script>addEventListener('error', e => document.documentElement.dataset.testError = e.error?.stack || e.message);</script>"
        report.write_text(page(fixture(), f'const BASE = {BASE};\n{CHECKS}').replace('</head>', errors + '</head>', 1),
                          encoding='utf-8')
        with subprocess.Popen([
            args.browser or find_browser(), '--headless=new', '--disable-gpu', '--disable-background-networking',
            '--disable-component-update', '--host-resolver-rules=MAP * ~NOTFOUND', '--no-first-run',
            '--no-default-browser-check', '--remote-debugging-port=0', '--window-size=1360,980',
            f'--user-data-dir={profile}', report.as_uri() + '#wireless',
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
            try:
                with closing(create_connection(debug_target(process, profile), timeout=10, suppress_origin=True)) as socket:
                    browser = Edge(socket)
                    ready(browser)
                    verify_basic_readout(browser)
                    verify_manual_follow(browser)
                    verify_dense(browser)
                    verify_intervals(browser)
                    verify_short_desktop(browser)
                    verify_transitions(browser)
                    verify_touch(browser)
                    verify_readout_on_other_pages(browser)
                    browser.js('p1.check(!document.documentElement.dataset.testError, document.documentElement.dataset.testError)')
            finally:
                if process.poll() is None:
                    process.terminate()
    print('p1_readout_inner_scroll: PASS')


if __name__ == '__main__':
    main()
