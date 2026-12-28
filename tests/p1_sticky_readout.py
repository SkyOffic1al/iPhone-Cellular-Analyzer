"""Check the standalone timeline readout with local Edge and synthetic data.

Usage: python -B tests/p1_sticky_readout.py [--browser PATH]
Requires websocket-client for trusted DevTools mouse and wheel input.

In wireless follow mode with all tracks enabled, lock the state band and the
snapshot connector at 1090×430; at 1090×500 wheel to the last SFA TCP track.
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
    return data


CHECKS = r"""
const p1 = (() => {
 const q = (selector, root = document) => root.querySelector(selector);
 const all = (selector, root = document) => [...root.querySelectorAll(selector)];
 const check = (ok, message) => { if (!ok) throw Error(`${location.hash}: ${message}`) };
 const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
 async function settle(count = 4) { while (count-- > 0) await frame() }
 const panel = () => q('#chart .inspector');
 const plots = () => q('#chart .plots');
 const rect = el => el.getBoundingClientRect();
 const text = selector => q(selector)?.textContent.trim();
 const tol = 2;
 const fixedBottom = () => Math.max(0, ...all('main > header, #chart .rail, #chart .axis').map(el => rect(el).bottom));
 const hit = (el, x, y) => !!el?.contains(document.elementFromPoint(x, y));
 const center = el => { const r = rect(el); return [(r.left + r.right) / 2, (r.top + r.bottom) / 2] };
 function point(el, label) {
   check(el && rect(el).width > 0 && rect(el).height > 0, `${label} has no visible box`);
   const xy = center(el);
   check(hit(el, ...xy), `${label} occluded at ${xy.map(n => n.toFixed(1))}; ` +
     `hit ${document.elementFromPoint(...xy)?.outerHTML.slice(0, 120) ?? '(outside viewport)'}`);
   return xy;
 }
 async function reveal(el, selector) {
   check(el, `missing control: ${selector}`);
   for (const block of ['center','end','nearest']) {
     if (hit(el, ...center(el))) break;
     el.scrollIntoView({block, inline:'nearest', behavior:'instant'});
     await settle();
   }
   return point(el, selector);
 }
 const control = selector => reveal(q(selector), selector);
 function at(selector) { return point(q(selector), selector) }
 function place(el, y) {
   scrollTo({top: scrollY + rect(el).top - y, behavior: 'instant'});
   return settle();
 }
 function chartBounds() {
   const p = rect(panel()), c = rect(q('#timeline'));
   check(p.top >= c.top - 2 && p.bottom <= c.bottom + 2, 'panel escapes the timeline card');
 }
 function side(label) {
   const p = rect(panel()), r = rect(plots());
   check(p.width > 0 && p.left >= r.right - 2 && p.right <= innerWidth + 2,
     `${label}: inspector is not in the right column (${Math.round(p.left)} vs ${Math.round(r.right)})`);
 }
 function inView(label) {
   side(label);
   chartBounds();
   const top = fixedBottom(), p = rect(panel());
   check(p.top >= top - 2 && p.top < innerHeight,
     `${label}: right panel top ${p.top.toFixed(1)} outside the available screen ${top.toFixed(1)}–${innerHeight}`);
   point(q('#readClock'), `${label}: synchronized timestamp`);
 }
 const plot = key => q(`#lane-${key} .plot`);
 const plotBoxes = () => all('.lane .plot', plots());
 const keyOf = el => el.closest('.lane').id.slice('lane-'.length);
 const reading = key => q(`.insList button[data-key="${key}"]`);
 const visiblePlots = () => plotBoxes().filter(el => {
   const r = rect(el);
   return Math.min(r.bottom, innerHeight) - Math.max(r.top, fixedBottom()) >= 18;
 });
 function noPlotOverlap() {
   const shown = visiblePlots();
   check(shown.length, 'fixture has no chart plot in the uncovered viewport');
   for (const el of shown) {
     const r = rect(el), y = (Math.min(r.bottom, innerHeight) + Math.max(r.top, fixedBottom())) / 2;
     for (const f of [.25,.5,.75]) {
       const x = r.left + f * r.width;
       check(hit(el, x, y), `${keyOf(el)} plot hidden under another element at ${x},${y}`);
     }
   }
   const p = rect(panel()), r = rect(plots());
   if (p.width && p.left < r.right - tol && p.right > r.left + tol) {
     check(p.bottom <= r.top + tol || p.top >= r.bottom - tol, 'inline readout overlays the plots');
   }
   fit();
 }
 function currentTrack(key) {
   const p = plot(key);
   check(visiblePlots().includes(p), `${key}: corresponding plot is not on screen`);
   const b = reading(key);
   point(b, `${key}: synchronized readout for the on-screen plot`);
   check(!!b.querySelector('b')?.textContent.trim(), `${key}: readout value is empty`);
 }
 function viewportTracks() {
   const complete = visiblePlots().filter(el => rect(el).top >= fixedBottom() && rect(el).bottom <= innerHeight);
   check(complete.length >= 2, 'fixture must leave at least two complete visible plots');
   return complete.map(keyOf);
 }
 const scrollable = (overflow, scroll, client) => ['auto','scroll'].includes(overflow) && scroll > client + tol;
 function readoutScroller() {
   const scrollers = [panel(), ...all('*', panel())].filter(el => {
     const {overflowY, overflowX} = getComputedStyle(el);
     check(!scrollable(overflowX, el.scrollWidth, el.clientWidth), 'readout contains a horizontal scrollbar');
     return scrollable(overflowY, el.scrollHeight, el.clientHeight);
   });
   check(scrollers.length <= 1, 'nested or multiple readout scroll areas');
   return scrollers[0];
 }
 function noInternalScroll() {
   check(!readoutScroller(), 'readout scrolls internally despite fitting or being in the narrow layout');
 }
 function scrollport() {
   const el = readoutScroller();
   check(el, 'oversized desktop readout has no usable internal scroll area');
   const r = rect(el), top = Math.max(r.top, fixedBottom()), bottom = Math.min(r.bottom, innerHeight);
   check(bottom - top >= 12, `readout scroll area is not visible: ${top.toFixed(1)}–${bottom.toFixed(1)}`);
   const xy = [r.left + r.width / 2, (top + bottom) / 2];
   check(hit(el, ...xy), 'readout scroll area does not receive input');
   return {xy, offset:el.scrollTop, remaining:el.scrollHeight - el.clientHeight - el.scrollTop, height:bottom - top};
 }
 function readoutHeader() {
   const time = q('#readClock');
   point(time, 'readout timestamp during inner scroll');
   if (!q('#unlock').hidden) point(q('#unlock'), 'unlock during inner scroll');
   return {y:rect(time).top, text:time.textContent, rail:fixedBottom()};
 }
 function sameHeader(before) {
   const after = readoutHeader();
   check(Math.abs(before.y - after.y) <= tol && Math.abs(before.rail - after.rail) <= tol &&
     before.text === after.text, 'readout header or timeline tools moved during inner scroll');
 }
 const modeControl = () => all('#chart :is(button, summary, [role="button"])').find(el =>
   el.getClientRects().length && /全部读数|当前可见|跟随当前/.test([el.textContent, el.title, el.getAttribute('aria-label')].join(' ')));
 function modePoint(label) {
   const el = modeControl();
   check(el && el.textContent.includes(label), `missing ${label} control`);
   return point(el, label);
 }
 const readingKeys = () => plotBoxes().map(keyOf);
 function hitReadings() {
   return readingKeys().filter(key => {
     const el = reading(key);
     check(el, `full readouts missing ${key}`);
     return rect(el).height > 0 && hit(el, ...center(el)) && !!el.querySelector('b')?.textContent.trim();
   });
 }
 function readoutTarget(key) {
   const el = reading(key);
   check(el && rect(el).height > 0 && getComputedStyle(el).visibility === 'visible' &&
     !!el.querySelector('b')?.textContent.trim(), `${key}: matching readout missing for the visible track`);
   return {hit:hit(el, ...center(el)), y:center(el)[1]};
 }
 function lastReading() {
   const key = keyOf(plotBoxes().at(-1));
   const el = reading(key);
   return {xy:point(el, 'last row in all readouts'), name:el.querySelector('span').textContent};
 }
 async function chartEnd() {
   const card = q('#timeline'), next = card.nextElementSibling;
   await place(plotBoxes().at(-1), fixedBottom() + 54);
   chartBounds();
   noPlotOverlap();
   fit();
   await place(next, rect(q('main > header')).bottom + 18);
   const p = rect(panel()), r = rect(next);
   check(p.bottom <= r.top + tol, 'readout overlaps the next report section');
   check(hit(next, p.left + Math.max(1, p.width / 2), r.top + 12), 'next section is not reachable below the chart');
 }
 let scrollTrace = [];
 addEventListener('scroll', () => scrollTrace.push(scrollY), {passive: true});
 async function scrolled(start, delta) {
   const end = scrollY;
   const trace = [start, ...scrollTrace, end];
   check(Math.abs(end - start - delta) <= 3,
     `page scroll should follow the wheel by ${delta}px, changed ${end - start}px`);
   check(trace.every((y, i) => !i || (y - trace[i-1]) * Math.sign(delta) >= -1),
     `scroll rebounded during the wheel gesture: ${trace.join(', ')}`);
   const panelTop = rect(panel()).top;
   await settle(10);
   check(Math.abs(scrollY - end) <= 1 && Math.abs(rect(panel()).top - panelTop) <= 1,
     'page position or panel drifts after scrolling stops');
 }
 function beginScroll() { scrollTrace = []; return scrollY }
 function unmoved(y, action) { check(Math.abs(scrollY - y) <= 2, `${action} moved the page ${scrollY-y}px`) }
 async function laneInView(key) {
   await place(plot(key), fixedBottom() + Math.min(50, (innerHeight - fixedBottom()) / 4));
   noPlotOverlap();
 }
 function markPoint(key, at, span = false) {
   // Canvas supplies the glyph coordinate; DevTools must hit it in the current viewport.
   const row = view.rows.find(r => r.key === key);
   const mark = row.marks.find(m => {
     const interval = m.stateSpan ?? m.snapshotSpan;
     return span ? interval?.start < BASE + at && BASE + at < interval.end
       : m.record?.t === BASE + at && !interval;
   });
   check(mark, `${key}: fixture mark missing at ${at}ms`);
   const r = rect(plot(key));
   const xy = [r.left + (span ? view.x(BASE + at) : (mark.x1 + mark.x2) / 2), r.top + (mark.y1 + mark.y2) / 2];
   check(hit(plot(key), ...xy), `${key}: glyph cannot be hit at ${xy.map(n => n.toFixed(1))}`);
   return xy;
 }
 let trustedPlot;
 for (const kind of ['pointermove', 'pointerup']) addEventListener(kind, e => {
   const el = e.target.closest('.plot');
   if (!el) return;
   const fraction = (e.clientX - rect(el).left) / rect(el).width;
   trustedPlot = {kind, key:keyOf(el), trusted:e.isTrusted, time:Math.round(view.a + fraction * (view.b - view.a))};
 }, true);
 function readingAt(key, value, locked, at = null) {
   check(trustedPlot?.trusted && trustedPlot.key === key && trustedPlot.kind === (locked ? 'pointerup' : 'pointermove'),
     `${key}: no trusted ${locked ? 'click' : 'hover'} in the plot`);
   const t = at == null ? trustedPlot.time : BASE + at;
   check([t-1,t,t+1].some(ms => text('#readClock') === clock(ms) && text('#timeTag') === stampShort(ms)),
     `${key}: wrong synchronized time: ${text('#readClock')} versus ${clock(t)}`);
   check(reading(key)?.querySelector('b')?.textContent.includes(value), `${key}: wrong synchronized value: ${reading(key)?.textContent}`);
   const selected = text('#selectedItem strong');
   check(selected?.includes(value), `${key}: wrong selection ${selected}`);
   check(q('#unlock').hidden !== locked && q('#focusTime').disabled !== locked, 'toolbar / readout lock states disagree');
 }
 function cleared() {
   check(q('#unlock').hidden && q('#focusTime').disabled && q('#timeTag').hidden && text('#readClock') === '等待定位',
     'unlock did not clear time and guide');
 }
 function lockedTime() {
   point(q('#readClock'), 'locked timestamp');
   point(q('#unlock'), 'unlock');
   check(!q('#focusTime').disabled, 'toolbar lost the lock');
   return text('#readClock');
 }
 function lockedShortcut(name, value) {
   lockedTime();
   const button = q('.inspector .readoutCurrent button');
   check(button && !button.disabled && button.querySelector('span')?.textContent.trim() === name &&
     button.querySelector('b')?.textContent.trim() === value, `wrong locked shortcut: ${button?.textContent}`);
   check(!readoutScroller()?.contains(button), 'locked shortcut is inside the scrolling list');
   point(button.querySelector('span'), 'locked track name');
   point(button.querySelector('b'), 'locked track value');
   return point(button, 'locked track details shortcut');
 }
 function focusedDetails() {
   const detail = q('#selectedItem .readoutDetails');
   check(detail && document.activeElement === detail, 'locked shortcut did not focus the selection details');
   return point(detail, 'selection details revealed by locked shortcut');
 }
 function intervalLocked(key) {
   check(trustedPlot?.trusted && trustedPlot.kind === 'pointerup' && trustedPlot.key === key &&
     !q('#focusTime').disabled, `${key}: interval was not locked by the plot click`);
 }
 function original(at, label) {
   check(q('#dialog').open && text('#dialog .detailHero span') === clock(BASE + at) && text('#dialog .facts')?.includes(label),
     `wrong original record: ${text('#dialog .detailHero')} / ${text('#dialog .facts')}`);
 }
 function originalTransition(at, before, after) {
   original(at, before);
   const facts = Object.fromEntries(all('#dialog .facts > div').map(el =>
     [q('span', el).textContent.trim(), q('b', el).textContent.trim()]));
   check(facts['原制式'] === before && facts['新制式'] === after,
     `wrong endpoint transition: ${facts['原制式']} → ${facts['新制式']}`);
 }
 function regularFollow(height) {
   check(innerWidth === 1090 && innerHeight === height && rect(q('main > header')).height > 0,
     `expected the ordinary 1090×${height} report viewport`);
   modePoint('全部读数');
 }
 function intervalEndpoint(side, start, end) {
   const dialog = q('#dialog');
   const detail = dialog.textContent;
   check(dialog.open && detail.includes(clock(BASE + start)) && detail.includes(clock(BASE + end)),
     'details did not open the selected interval with both original timestamps');
   const endpoint = q(`[data-state-endpoint="${side}"], [data-snapshot-endpoint="${side}"]`, dialog) ??
     all('button, a, [role="button"]', dialog).find(el =>
       el.textContent.includes(side === 'start' ? '开始原始记录' : '结束原始记录'));
   return point(endpoint, `${side} original record in interval details`);
 }
 async function approachLastTrack(key, distance) {
   const p = plot(key);
   check(p === plotBoxes().at(-1), `${key} must be the last plot in this fixture`);
   await place(p, fixedBottom() + (innerHeight - fixedBottom()) / 4 + distance);
 }
 async function bottomReading(key) {
   await settle(8);
   const p = plot(key), lane = rect(p.closest('.lane'));
   check(lane.top >= fixedBottom() && lane.bottom <= innerHeight && hit(p, ...center(p)),
     `1090×500: ${key} is not fully unobscured at the bottom (${lane.top.toFixed(1)}–${lane.bottom.toFixed(1)})`);
   noPlotOverlap();
   readoutScroller();
   chartBounds();
   return point(reading(key), `1090×500: ${key} readout for the fully visible last track`);
 }
 function stateControls() {
   const detail = q('#selectedItem [data-state-selection]');
   check(detail?.textContent.includes('两次通知间隔') && detail.textContent.includes(clock(BASE + 1200)) &&
     detail.textContent.includes(clock(BASE + 5600)), 'missing long state selection with original timestamps');
 }
 function shortPanel() {
   const p = rect(panel());
   check(p.bottom <= innerHeight + tol, 'short readout should fit as a whole');
   for (const el of plotBoxes()) point(reading(keyOf(el)), `short panel includes ${keyOf(el)}`);
   noInternalScroll();
 }
 function panelShown(shown) {
   check((rect(panel()).width > 0) === shown, `expected readout ${shown ? 'expanded' : 'collapsed'}`);
   noPlotOverlap();
 }
 function fit() {
   const card = q('#timeline');
   check(card.scrollWidth <= card.clientWidth + tol, 'chart has horizontal overflow');
 }
 function configure(keys) {
   // Keep mass track setup deterministic; repeated rebuilds also use the visible picker.
   switchKeys(keys === 'all' ? app().groups.flatMap(keysFor).filter(Boolean) : keys);
   view.set([BASE, BASE + 7000]);
   return settle();
 }
 async function openPage(name) {
   if (location.hash !== '#' + name) {
     const changed = new Promise(resolve => addEventListener('hashchange', resolve, {once: true}));
     location.hash = name;
     await changed;
   }
   await settle();
   check(name === 'summary' ? !plots() : !!plots(), `unexpected timeline mount on ${name}`);
 }
 const gutter = () => [innerWidth - 6, Math.round(innerHeight * .65)];
 async function startOfChart() {
   await place(plots(), 0);
   await place(plots(), fixedBottom() + 28);
   check(rect(plots()).top >= fixedBottom() - tol && rect(plots()).top < innerHeight - 42,
     'first tracks have entered the viewport just below the tools');
 }
 return {settle, openPage, configure, startOfChart, inView, noPlotOverlap, currentTrack, viewportTracks,
   noInternalScroll, readoutScroller, scrollport, readoutHeader, sameHeader, readingKeys, hitReadings, readoutTarget, chartBounds,
   modePoint, lastReading, chartEnd, scrolled, beginScroll, laneInView, markPoint,
    unmoved, readingAt, cleared, lockedTime, lockedShortcut, focusedDetails, original, originalTransition,
    stateControls, shortPanel, panelShown,
    regularFollow, intervalLocked, intervalEndpoint, approachLastTrack, bottomReading, fit, control, at,
   gutter, check};
})();
"""


class Edge(Browser):
    def resize(self, width, height):
        self.call('Emulation.setDeviceMetricsOverride', mobile=False, width=width, height=height,
                  deviceScaleFactor=1)
        self.js('p1.settle()')

    def wheel(self, delta, xy=None):
        x, y = xy or self.js('p1.gutter()')
        self.call('Input.dispatchMouseEvent', type='mouseWheel', x=x, y=y, deltaX=0, deltaY=delta)
        self.js('p1.settle(12)')

    def click(self, selector, *, here=False):
        method = 'at' if here else 'control'
        self.click_at(self.js(f'p1.{method}({json.dumps(selector)})'))

    def click_at(self, xy, count=1):
        super().click_at(xy, count=count)
        self.js('p1.settle()')

    def scroll(self, delta, xy=None):
        start = self.js('p1.beginScroll()')
        self.wheel(delta, xy)
        self.js(f'p1.scrolled({start},{delta})')


def visit_every_reading(browser):
    js = browser.js
    page_y = js('scrollY')
    header = js('p1.readoutHeader()')
    expected = set(js('p1.readingKeys()'))
    seen = set(js('p1.hitReadings()'))
    port = js('p1.scrollport()')
    if port['offset'] > 1:
        browser.wheel(-port['offset'], port['xy'])
        port = js('p1.scrollport()')
        js(f"p1.unmoved({page_y}, 'returning to the first readout'); p1.sameHeader({json.dumps(header)})")
    while True:
        seen.update(js('p1.hitReadings()'))
        if port['remaining'] <= 1:
            break
        delta = min(port['remaining'], max(12, int(port['height'] / 2)))
        browser.wheel(delta, port['xy'])
        after = js('p1.scrollport()')
        if after['offset'] <= port['offset']:
            raise AssertionError('trusted wheel did not advance the desktop readout')
        js(f"p1.unmoved({page_y}, 'scrolling all readouts'); p1.sameHeader({json.dumps(header)})")
        port = after
    if missing := expected - seen:
        raise AssertionError(f'All readouts must be reachable inside the desktop panel: {", ".join(sorted(missing))}')
    js('p1.chartBounds()')


def reveal_track_reading(browser, key, *, require_wheel=False):
    js = browser.js
    query = f'p1.readoutTarget({json.dumps(key)})'
    target = js(query)
    if target['hit'] and not require_wheel:
        js(f'p1.currentTrack({json.dumps(key)})')
        return
    page_y = js('scrollY')
    header = js('p1.readoutHeader()')
    port = js('p1.scrollport()')
    if target['hit']:
        delta = max(-port['offset'], -2 * port['height'])
        if not delta:
            delta = min(port['remaining'], 2 * port['height'])
        browser.wheel(delta, port['xy'])
        after = js('p1.scrollport()')
        if after['offset'] == port['offset']:
            raise AssertionError(f'{key}: trusted wheel did not move the readout list')
        port = after
        target = js(query)
    if not target['hit']:
        delta = round(target['y'] - port['xy'][1])
        delta = max(-port['offset'], min(port['remaining'], delta))
        browser.wheel(delta, port['xy'])
        after = js('p1.scrollport()')
        if after['offset'] == port['offset']:
            raise AssertionError(f'{key}: trusted wheel did not move the readout list')
    js(f"p1.unmoved({page_y}, 'revealing a track readout'); p1.sameHeader({json.dumps(header)})")
    js(f'p1.currentTrack({json.dumps(key)})')


def verify_viewport_tracks(browser):
    for key in browser.js('p1.viewportTracks()'):
        reveal_track_reading(browser, key)


def verify(browser):
    js = browser.js
    browser.resize(1360, 820)
    js("p1.configure(['rs','sn','rq','histnr','changes','rx','tx','rtt','state'])")
    js('p1.startOfChart()')
    js("p1.inView('chart start')")
    browser.scroll(480)
    js("p1.inView('after a real wheel scroll into the middle of the chart')")
    js('p1.noPlotOverlap(); p1.noInternalScroll()')
    verify_viewport_tracks(browser)
    browser.scroll(-185)
    js("p1.inView('after wheel scroll back up')")
    verify_viewport_tracks(browser)

    js("p1.configure(['rs','sn','rq','changes','state']); p1.startOfChart()")
    js("p1.inView('short panel at chart start'); p1.shortPanel()")
    browser.scroll(125)
    js("p1.inView('short panel after wheel scroll'); p1.shortPanel()")
    js('p1.chartEnd()')

    js("p1.configure('all'); p1.startOfChart()")
    xy = js("p1.markPoint('rs', 1400)")
    browser.hover(xy)
    js("p1.readingAt('rs','91 dBm',false,1400); p1.currentTrack('rs')")
    browser.click_at(xy)
    js("p1.readingAt('rs','91 dBm',true,1400); p1.at('#unlock')")
    browser.click('#selectedItem button', here=True)
    js("p1.original(1400, '91')")
    browser.click('#dialog button[aria-label="关闭"]')
    browser.click('#unlock', here=True)
    js('p1.cleared()')

    browser.resize(1080, 635)
    js("p1.laneInView('changes')")
    xy = js("p1.markPoint('changes',3000,true)")
    browser.hover(xy)
    js("p1.inView('long state readout on the shorter screen'); p1.readingAt('changes','NR',false)")
    browser.click_at(xy)
    js("p1.readingAt('changes','NR',true)")
    locked = js('p1.lockedTime()')
    shortcut = "p1.lockedShortcut('制式切换','NR')"
    js(shortcut)
    reveal_track_reading(browser, 'changes', require_wheel=True)
    js(shortcut)
    for page_delta, side, at, before, after in [(0, 'start', 1200, 'LTE', 'NR'), (45, 'end', 5600, 'NR', 'LTE')]:
        if page_delta:
            browser.scroll(page_delta, js("p1.at('#readClock')"))
        js(f"p1.check(p1.lockedTime() === {json.dumps(locked)}, 'scroll changed the locked timestamp')")
        y = js('scrollY')
        browser.click_at(js(shortcut))
        js(f"p1.unmoved({y}, 'locating locked state details'); p1.focusedDetails(); p1.stateControls()")
        browser.click(f'#selectedItem [data-state-endpoint="{side}"]', here=True)
        js(f'p1.originalTransition({at}, {json.dumps(before)}, {json.dumps(after)})')
        browser.click('#dialog button[aria-label="关闭"]')
    browser.click('#unlock', here=True)
    js('p1.cleared(); p1.noPlotOverlap()')

    for width, height in [(1024, 560), (1360, 895)]:
        browser.resize(width, height)
        js(f"p1.inView('while resizing to {width}×{height}'); p1.noPlotOverlap()")
        browser.scroll(90)
        js("p1.inView('after resize and scroll')")
        verify_viewport_tracks(browser)

    browser.resize(1090, 500)
    y = js('scrollY')
    browser.click_at(js("p1.modePoint('全部读数')"))
    js(f"p1.unmoved({y}, 'expanding all readouts'); p1.noPlotOverlap()")
    js("p1.modePoint('跟随当前')")
    visit_every_reading(browser)
    last = js('p1.lastReading()')
    browser.click_at(last['xy'])
    js(f"p1.check(document.querySelector('#dialog').open && document.querySelector('#dialog h3').textContent.includes({json.dumps(last['name'])}), 'last reading opens its track details')")
    browser.click('#dialog button[aria-label="关闭"]')
    y = js('scrollY')
    browser.click_at(js("p1.modePoint('跟随当前')"))
    js(f"p1.unmoved({y}, 'restoring follow mode'); p1.modePoint('全部读数'); p1.inView('after restoring follow mode')")
    browser.scroll(90)
    js("p1.inView('follow mode keeps the clock visible after another scroll')")
    verify_viewport_tracks(browser)
    js('p1.chartEnd()')

    browser.resize(1360, 895)
    for name, key in [('performance', 'rtt'), ('diagnostics', 'failures'), ('wireless', 'changes')]:
        js(f'p1.openPage({json.dumps(name)})')
        js("p1.configure('all'); p1.startOfChart()")
        js("p1.inView('after page navigation and rebuilding tracks')")
        js(f'p1.laneInView({json.dumps(key)})')
        js(f'p1.currentTrack({json.dumps(key)})')
        browser.click('#chart .rail .title button.plain', here=True)
        browser.click('#apply')
        js(f"p1.inView('after applying tracks again'); p1.currentTrack({json.dumps(key)})")
        for _ in range(2):
            browser.click('#panelBtn', here=True)
            js('p1.panelShown(false)')
            browser.click('#panelBtn', here=True)
            js("p1.panelShown(true); p1.inView('expanded again'); p1.readoutScroller()")
        browser.scroll(65)
        js("p1.inView('after wheel scroll on rebuilt chart')")
        verify_viewport_tracks(browser)
        js('p1.chartEnd()')

    browser.resize(420, 400)
    initial_theme = js("document.documentElement.classList.contains('dark')")
    for expected_dark in (not initial_theme, initial_theme):
        browser.click('#theme')
        js(f"p1.check(document.documentElement.classList.contains('dark') === {json.dumps(expected_dark)}, 'theme control changed the appearance')")
        js('p1.startOfChart().then(() => { p1.panelShown(true); p1.fit() })')
        js("p1.laneInView('changes')")
        browser.click_at(js("p1.markPoint('changes',3000,true)"))
        js("p1.readingAt('changes','NR',true); p1.noPlotOverlap()")
        browser.click('#selectedItem [data-state-endpoint="end"]')
        js("p1.originalTransition(5600,'NR','LTE')")
        browser.click('#dialog button[aria-label="关闭"]')
        browser.click('#unlock')
        js('p1.cleared(); p1.noInternalScroll(); p1.fit()')
        js('p1.startOfChart().then(p1.noPlotOverlap)')
    js("p1.check(!document.documentElement.dataset.testError, document.documentElement.dataset.testError)")


def verify_short_interval(browser, key, middle, start, end, original_checks):
    js = browser.js
    browser.resize(1090, 430)
    js("p1.configure('all')")
    js('p1.startOfChart()')
    js(f"p1.laneInView('{key}')")
    js('p1.regularFollow(430)')
    xy = js(f"p1.markPoint('{key}', {middle}, true)")
    browser.hover(xy)
    browser.click_at(xy)
    js(f"p1.intervalLocked('{key}'); p1.noPlotOverlap(); p1.readoutScroller()")
    name, value = ('制式切换', 'NR') if key == 'changes' else ('小区组合', 'X01')
    for side, original in zip(('start', 'end'), original_checks):
        browser.click_at(js(f'p1.lockedShortcut({json.dumps(name)}, {json.dumps(value)})'))
        browser.click_at(js('p1.focusedDetails()'))
        browser.click_at(js(f"p1.intervalEndpoint('{side}', {start}, {end})"))
        js(original)
        browser.click('#dialog button[aria-label="关闭"]')
    browser.click('#unlock', here=True)
    js('p1.cleared()')


def verify_bottom_readout(browser):
    js = browser.js
    browser.resize(1090, 500)
    js("p1.configure('all')")
    browser.key('Escape', 27)
    js('p1.settle().then(p1.cleared)')
    js('p1.startOfChart()')
    js("p1.approachLastTrack('sfar', 240)")
    browser.scroll(240)
    js('p1.regularFollow(500)')
    browser.click_at(js("p1.bottomReading('sfar')"))
    js("p1.original(3000,'37')")
    browser.click('#dialog button[aria-label="关闭"]')
    js('p1.chartEnd()')


def verify_short_viewports(browser):
    cases = (
        ('1090×430 state interval', verify_short_interval, (
            'changes', 3000, 1200, 5600,
            ("p1.originalTransition(1200,'LTE','NR')", "p1.originalTransition(5600,'NR','LTE')"),
        )),
        ('1090×430 snapshot connector', verify_short_interval, (
            'cell', 3600, 2200, 5100,
            ("p1.original(2200,'X01')", "p1.original(5100,'X01')"),
        )),
        ('1090×500 last track', verify_bottom_readout, ()),
    )
    failures = []
    for label, run, args in cases:
        # Each case starts from a newly mounted normal wireless page, even after another fails.
        browser.js("p1.openPage('summary')")
        browser.js("p1.openPage('wireless')")
        try:
            run(browser, *args)
        except AssertionError as error:
            failures.append(f'{label}: {str(error).splitlines()[0]}')
    if failures:
        raise AssertionError('\n'.join(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', help='Edge or Chromium executable')
    args = parser.parse_args()
    try:
        from websocket import create_connection
    except ImportError as error:
        raise SystemExit('Install websocket-client to drive local Edge (python -m pip install websocket-client).') from error

    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_sticky_readout_', dir=target, ignore_cleanup_errors=True) as temp:
        work = Path(temp)
        profile = work / 'profile'
        report = work / 'report.html'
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
                    verify(browser)
                    verify_short_viewports(browser)
            finally:
                if process.poll() is None:
                    process.terminate()
    print('p1_sticky_readout: PASS')


if __name__ == '__main__':
    main()
