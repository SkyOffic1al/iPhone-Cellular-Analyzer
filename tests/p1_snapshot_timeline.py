"""Exercise repeated snapshot evidence with real input in local Edge/Chromium.

Usage: python -B tests/p1_snapshot_timeline.py [--browser PATH]
Requires websocket-client for the local DevTools connection. Synthetic data only.
"""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from p0_metrics import ROOT, find_browser
from p1_state_timeline import Browser, debug_target, ready
from report_assets import page


T = 1_700_000_000_000
END = 150_000
FIRST, LAST = 4_003, 21_863
LTE_FIRST, LTE_LAST = 106_013, 115_067
SHORT_START, SHORT_END = 30_017, 31_763
SHORT_MIDDLE = (SHORT_START + SHORT_END) // 2


def fixture(dense=False):
    def snap(at, sim, cell, rat='NR', band=78, channel=626666, trigger='kBaseband',
             gscn=7742, scs=1, bwp=0):
        if sim == 2:
            scs, bwp = 0, 3
        if rat != 'NR':
            scs = gscn = bwp = None
        return [T + int(at), sim, cell, rat, band, channel, None, scs, gscn, '001-01',
                bwp, None, T + at, trigger, None]

    def config(at):
        return [T + at, 'LTE', 829, 10, 874, 10]

    # NR RSRP supplies the full real Overview domain, including both ends of
    # the independent LTE evidence. The tightly spaced points test grouping.
    signal = [[T + at, 1, 'NR', -100, 6, -11, None] for at in [0, END]]
    signal += [[T + 16000 + 17 * i, 1, 'NR', -113 + i, 6, -11, None] for i in range(14)]
    data = {
        'info': {'capture': T + END, '时区偏移分钟': 0, 'dataSim': 1},
        'signal': sorted(signal),
        'snap': [
            snap(FIRST, 1, 'X01'), snap(6013, 2, 'X02', band=41, channel=519000),
            snap(19061, 2, 'X02', band=41, channel=519000),
            snap(LAST, 1, 'X01', trigger='kClientRefresh'),
            # First change only the cell; then change the channel on the same band.
            snap(30029, 1, 'X03'), snap(34981, 1, 'X03'),
            snap(42513, 1, 'X04', channel=627000),
            snap(48973, 1, 'X04', channel=627000),
            # Same values on either side of an explicit NR -> LTE -> NR excursion.
            snap(56683, 1, 'X04', channel=627000),
            # A conflicting <=1 ms batch, followed by one different intervening value.
            snap(63773, 1, 'X04', channel=627000),
            snap(63773.5, 1, 'X05', band=77, channel=635000, scs=2, bwp=2),
            snap(71423, 1, 'X04', channel=627000),
            snap(78271, 1, 'X05', band=77, channel=635000),
            snap(84919, 1, 'X04', channel=627000),
            # Values and cell agree here, but a different or missing GSCN cannot
            # confirm configuration on the same synchronization context.
            snap(87491, 1, 'X04', channel=627000, gscn=7743),
            snap(89953, 1, 'X04', channel=627000, gscn=None),
            snap(92651, None, 'U01', channel=627000), snap(99631, None, 'U01', channel=627000),
            # Even nearby LTE observations cannot assign a serving cell or SIM to
            # PCC or periodic carrier rows. Keep all original configuration rows.
            snap(LTE_FIRST, 1, 'X06', 'LTE', 5, 2450), snap(LTE_LAST, 1, 'X06', 'LTE', 5, 2450),
            snap(125019, 1, 'X06', 'LTE', 5, 2450), snap(125019, 2, 'X07', 'LTE', 5, 2450),
            snap(134083, 1, 'X06', 'LTE', 5, 2450), snap(134083, 2, 'X07', 'LTE', 5, 2450),
        ],
        'changes': [[T + 52603, 'NR', 'LTE', 1], [T + 54877, 'LTE', 'NR', 1]],
        'event': [[T + 52603, '制式切换', 'LTE', 'NR → LTE', 'sig.1'],
                  [T + 54877, '制式切换', 'NR', 'LTE → NR', 'sig.1']],
        'pcc': [config(at) for at in [LTE_FIRST, LTE_LAST, 125019, 134083]],
        'carrier': [[T + at, 816654, 'LTE', 5, 2450, 100, 1] for at in [LTE_FIRST, LTE_LAST, 125019, 134083]],
    }
    if dense:
        # Same display millisecond: these may overpaint a square, but must both
        # remain individually accessible. Also add distinct times falling in
        # one measurement bucket to exercise coarse and fixed grouping modes.
        data['snap'] += [snap(42513.5, 1, 'X04', channel=627000, trigger='kClientRefresh'),
                         snap(4673, 1, 'X01', trigger='kClientRefresh')]
        data['snap'].sort(key=lambda row: row[12])
    return data


def short_fixture():
    data = fixture()
    # Two named originals on one category row. At full scale 1.746 s across a
    # 150 s source maps to about 7.68 CSS pixels on the normal desktop plot.
    left, right = data['snap'][0].copy(), data['snap'][3].copy()
    for record, at in [(left, SHORT_START), (right, SHORT_END)]:
        record[0] = record[12] = T + at
    return {key: data[key] for key in ['info', 'signal']} | {'snap': [left, right]}


CHECKS = r"""
const p1 = (() => {
 const check = (ok, message) => { if (!ok) throw Error(message) };
 const equal = (actual, expected, message) => check(JSON.stringify(actual) === JSON.stringify(expected),
  `${message}: got ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
 const T0 = offset => T + offset;
 const q = selector => document.querySelector(selector);
 const text = selector => q(selector)?.textContent.trim() ?? '';
 const selection = '#selectedItem [data-snapshot-selection]';
 const modeledKeys = ['cell','channel','band','scs','bwp'];
 const unscopedKeys = ['bw','freq','upbw','upfreq','cc'];
 const read = key => text(`.insList button[data-key="${key}"] b`);
 const row = key => view.rows.find(r => r.key === key);
 const settle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
 const y = mark => (mark.y1 + mark.y2) / 2;
 function point(key, at, sim) {
  const mark = row(key).marks.find(m => !m.snapshotSpan && m.record?.t === T0(at) &&
   (sim === undefined || m.record.r[13] === sim));
  check(mark, `${key}: original glyph missing at ${clock(T0(at))}, SIM ${sim}`);
  return mark;
 }
 function spansAt(key, at) {
  return (snapshotTimelines[key]?.spans ?? []).filter(s => s.start < T0(at) && T0(at) < s.end);
 }
 function span(key, at, sim = 1) {
  const found = spansAt(key, at).filter(s => s.sim === sim);
  check(found.length === 1, `${key}: expected one SIM ${sim} span at ${clock(T0(at))}, found ${found.length}`);
  const mark = row(key).marks.find(m => m.snapshotSpan === found[0]);
  check(mark, `${key}: matching visible SIM ${sim} span missing at ${clock(T0(at))}`);
  return mark;
 }
 async function location(el, xy, blocks = ['center', 'end', 'nearest', 'start']) {
  check(el, 'control is missing');
  for (const block of blocks) {
   el.scrollIntoView({block, inline:'nearest', behavior:'instant'});
   await settle();
   const box = el.getBoundingClientRect();
   const [dx, dy] = xy ?? [box.width / 2, box.height / 2];
   const x = box.left + dx, y = box.top + dy;
   if (el.contains(document.elementFromPoint(x, y))) return [x, y];
  }
  throw Error(`control ${el.outerHTML.slice(0,160)} is obscured at ${innerWidth}×${innerHeight}`);
 }
 function control(selector, block) { return location(q(selector), undefined, block ? [block] : undefined) }
 function plot(key, at, mark) { return location(row(key).plot, [view.x(T0(at)), y(mark)]) }
 const plotCenter = mark => (mark.x1 + mark.x2) / 2;
 let pointer;
 for (const type of ['pointermove', 'pointerup']) document.addEventListener(type, event => {
  const plot = event.target.closest('.plot');
  if (!plot) return;
  const width = view.ticks.getBoundingClientRect().width;
  const x = event.clientX - plot.getBoundingClientRect().left;
  pointer = {x:event.clientX, time:Math.round(view.a + x / width * (view.b - view.a)), trusted:event.isTrusted};
 }, true);
 function cursor(at) {
  check(!$('timeTag').hidden && !view.line.hidden, 'synchronous cursor and time tag are visible');
  check([at-1, at, at+1].some(t => text('#readClock') === clock(t) && text('#timeTag') === stampShort(t)),
   `expected cursor ${clock(at)}: ${text('#readClock')} / ${text('#timeTag')}`);
 }
 function bracket(selector, mark) {
  const {start,end} = mark.snapshotSpan, line = text(selector);
  for (const at of [start,end]) check(line.includes(clock(at)) || line.includes(stampShort(at)),
   `complete original endpoint ${clock(at)} missing: ${line}`);
  check(/两端(?:观测)?一致/.test(line) && line.includes('间隔') && line.includes('2 条观测') &&
   /不(?:表示|代表|证明)[^。]*驻留/.test(line), `snapshot observation wording: ${line}`);
 }
 function selectionFor(key, at, label, sim, locked) {
  const mark = span(key, at, sim), {start,end,rat} = mark.snapshotSpan, output = text(selection);
  check(q(selection)?.querySelector('strong')?.textContent.includes(label) && read(key).includes(label) &&
   output.includes(`SIM ${sim}`) && output.includes(rat), `synchronized snapshot evidence: ${output} / ${read(key)}`);
  bracket(selection, mark);
  check(!$('unlock').hidden === locked && $('focusTime').disabled !== locked, 'pin state is visible');
  return {start,end};
 }
 function segment(key, at, label, sim, locked, afterRedraw = false) {
  const {start,end} = selectionFor(key,at,label,sim,locked);
  check(pointer?.trusted && start < pointer.time && pointer.time < end, 'trusted pointer inside snapshot span');
  cursor(pointer.time);
  if (!afterRedraw) check(Math.abs(view.line.getBoundingClientRect().left - pointer.x) <= 1.5, 'guide stays at the click');
 }
 function keyboardSpan(key, at, label, sim = 1) {
  const {start,end} = selectionFor(key,at,label,sim,true);
  check(document.activeElement === row(key).plot, 'plot retains keyboard focus');
  cursor(Math.floor((Math.max(view.a,start) + Math.min(view.b,end))/2));
 }
 function original(key, at, label, viaPointer = true) {
  check((!viaPointer || pointer?.trusted) && !q(selection) && text('#selectedItem strong').includes(label),
   `original point selected instead of a span: ${text('#selectedItem')}`);
  cursor(T0(at));
  check(!$('unlock').hidden && !q('#selectedItem [data-snapshot-endpoint]'), 'original point has ordinary details');
 }
 function originalDetail(at, expected, outside) {
  check(dlg.open && text('#dialog .detailHero span') === clock(T0(at)) &&
   expected.every(value => text('#dialog .facts').includes(value)),
   `wrong source record: ${text('#dialog .detailHero')} / ${text('#dialog .facts')}`);
  check(text('#dialog [role="status"]').includes('当前选区外') === outside, 'original endpoint shows its range status');
 }
 function gap(key, at) {
  check(pointer?.trusted && Math.abs(pointer.time - T0(at)) <= Math.ceil(view.w / view.px), 'trusted pointer in gap');
  cursor(pointer.time);
  check(read(key) === '—' && !q('#selectedItem strong'), `unsupported ${key} time borrows evidence: ${read(key)} / ${text('#selectedItem')}`);
 }
 function clear() {
  check($('unlock').hidden && $('focusTime').disabled && view.line.hidden && text('#readClock') === '等待定位' &&
   !q('#selectedItem strong'), 'unlock clears visible cursor and selected evidence');
 }
 function full() { equal([view.a,view.b], [T,T0(END)], 'selection uses the real NR Overview bounds') }

 function trackChecks(key) {
  const r = row(key), model = snapshotTimelines[key]?.spans ?? [];
  const painted = r.marks.filter(m => m.snapshotSpan);
  check(model.length > 0 && painted.length === model.length && painted.every(m => model.includes(m.snapshotSpan)),
   `${key}: every modeled span has one geometry in the full domain`);
  const originals = r.marks.filter(m => !m.snapshotSpan);
  const missing = r.show.filter(p => !originals.some(m => m.record === p && !m.group));
  check(originals.length === r.show.length && !missing.length,
   `${key}: each original record retains its own glyph/hit target; missing ${missing.map(p => clock(p.t)).join(', ')}`);
  for (const mark of painted) {
   const {start,end,from,to,value,label,sim,rat,count} = mark.snapshotSpan;
   check(start < end && count >= 2 && sim != null && rat && value != null && label != null &&
    from.t === start && to.t === end && r.byRow.get(from.r) === from && r.byRow.get(to.r) === to,
    `${key}: malformed snapshot model or substituted endpoint at ${clock(start)}`);
   check(Math.abs(mark.x1 - view.x(start)) < 1 && Math.abs(mark.x2 - view.x(end)) < 1,
    `${key}: geometry begins and ends at the original snapshot times`);
  }
 }
 function modelChecks() {
  for (const key of modeledKeys) trackChecks(key);
  const main = span('cell', 15557).snapshotSpan;
  equal([main.start,main.end,main.sim,main.rat,main.count,main.value],
   [T0(FIRST),T0(LAST),1,'NR',2,'X01'], 'main run preserves original SIM 1 evidence');
  const other = span('cell', 15557, 2).snapshotSpan;
  equal([other.start,other.end,other.rat,other.count,other.value],
   [T0(6013),T0(19061),'NR',2,'X02'], 'overlapping SIM 2 evidence stays separate');
  check(y(span('cell', 15557)) !== y(span('cell', 15557, 2)), 'separate combinations remain visibly distinct');
  for (const [key,at,value] of [['channel',26217,626666],['band',26217,'n78'],['band',38801,'n78']])
   equal(span(key, at).snapshotSpan.value, value, `${key} still has evidence across the lower-level change`);
  for (const [at,keys] of [[26217,['cell']], [38801,['cell','channel']],
   ...[52903,60417,67501,75073,81419,96189].map(at => [at,modeledKeys])]) {
   for (const key of keys) equal(spansAt(key,at).length, 0, `${key}: no invented span at ${clock(T0(at))}`);
  }
  for (const [key,value,label] of [['scs',30,'30 kHz'],['bwp',0,'原码 0']]) {
   for (const [at,start,end] of [[15557,FIRST,LAST],[32519,30029,34981]]) {
    const config = span(key,at).snapshotSpan;
    equal([config.start,config.end,config.sim,config.rat,config.value,config.label],
     [T0(start),T0(end),1,'NR',value,label], `${key}: repeated configuration on the same serving cell`);
   }
   for (const at of [26217,38801]) equal(spansAt(key,at).length,0,`${key}: same value cannot cross a cell change`);
   for (const at of [86203,88603]) {
    equal(spansAt(key,at).length,0,`${key}: different or missing GSCN breaks the configuration connector`);
    equal(span('cell',at).snapshotSpan.value,'X04','the same cell remains supported across a reported GSCN change');
   }
   equal(spansAt(key,110433).length,0,`${key}: the NR-only field is not invented from LTE records`);
  }
  for (const key of unscopedKeys) {
   check(!snapshotTimelines[key]?.spans.length && row(key).marks.every(m => !m.snapshotSpan),
    `${key}: original configuration cannot inherit snapshot subscription or cell`);
   point(key,LTE_FIRST);
   point(key,LTE_LAST);
  }
 }

 // Read actual RGBA pixels. Compare against the same lane and y position in
 // an empty tail so category rules and horizontal grids cannot pass as ink.
 function pixels(key, mark, offsets) {
  const cv = row(key).cv, sx = cv.width / cv.clientWidth, sy = cv.height / cv.clientHeight;
  const top = Math.floor(y(mark) * sy) - Math.round(2 * sy), height = 2 * Math.round(2 * sy) + 1;
  const ctx = cv.getContext('2d');
  let el = cv, background;
  while (el) {
   background = getComputedStyle(el).backgroundColor;
   if (background.startsWith('rgb(')) break;
   el = el.parentElement;
  }
  check(el, `${key}: find the opaque background behind the canvas`);
  const surface = background.match(/\d+/g).map(Number);
  const compose = rgba => rgba.flatMap((value,i) => {
   const channel = i % 4, alpha = rgba[i + 3 - channel] / 255;
   return channel === 3 ? [] : [value * alpha + surface[channel] * (1-alpha)];
  });
  const get = x => Array.from(ctx.getImageData(x, top, 1, height).data);
  const start = Math.ceil(view.x(T0(offsets[0])) * sx), end = Math.floor(view.x(T0(offsets[1])) * sx);
  const grid = view.cuts.map(t => Math.round(view.x(t)) * sx);
  const clean = x => grid.every(cut => Math.abs(x - cut) > 1.5 * sx);
  const blank = [];
  for (let x = Math.ceil(view.x(T0(140000)) * sx); x < view.x(T0(148000)) * sx; x++) {
   if (clean(x)) blank.push(get(x));
  }
  check(blank.length > 2, `${key}: usable blank tail for canvas comparison`);
  const base = blank.find(value => blank.filter(other => String(value) === String(other)).length > blank.length / 2);
  check(base, `${key}: consistent canvas background in empty tail`);
  const backdrop = compose(base);
  const contrast = rgba => Math.max(...compose(rgba).map((v,i) => Math.abs(v - backdrop[i])));
  const differences = [];
  for (let x = start; x <= end; x++) if (clean(x)) {
   differences.push(contrast(get(x)));
  }
  const originalX = Math.floor(plotCenter(point(key, offsets[2] ?? FIRST)) * sx);
  const original = get(originalX);
  return {differences, original, strength:contrast(original)};
 }
 function painted(key, at, sample, original = FIRST) {
  const {differences, original:solid, strength} = pixels(key, span(key,at), [...sample,original]);
  const dashes = differences.map(ink => ink > 6);
  const transitions = dashes.slice(1).filter((value,i) => value !== dashes[i]).length;
  check(transitions >= 4 && dashes.filter(Boolean).length >= 4,
   `${key}: pale connector must have alternating painted and blank columns (${differences})`);
  check(Math.max(...differences) < strength, `${key}: original glyph is stronger than the connector`);
  const opaqueRows = solid.filter((v,i) => i % 4 === 3 && v >= 240).length;
  check(opaqueRows >= Math.ceil(solid.length / 8), `${key}: original solid glyph remains painted`);
  return differences;
 }
 function square(key) {
  const mark = point(key,FIRST), cv = row(key).cv, ctx = cv.getContext('2d');
  const sx = cv.width / cv.clientWidth, sy = cv.height / cv.clientHeight;
  for (const dx of [-.8,.8]) for (const dy of [-2.5,2.5]) {
   const x = Math.floor((plotCenter(mark) + dx) * sx), py = Math.floor((y(mark) + dy) * sy);
   check(ctx.getImageData(x,py,1,1).data[3] >= 145, `${key}: corners of the original square remain painted`);
  }
 }
 function blankPaint(key, target, at, record = FIRST) {
  const {differences} = pixels(key, target, [at-350, at+350, record]);
  check(differences.length && differences.every(ink => ink <= 6), `${key}: unexpected ink in gap at ${clock(T0(at))}`);
 }
 function drawings() {
  for (const key of modeledKeys) {
   painted(key,15557,[8003,17627]);
   square(key);
  }
  for (const key of ['scs','bwp']) blankPaint(key,point(key,FIRST),26217);
  blankPaint('cell',point('cell',FIRST),26217);
  blankPaint('channel',point('channel',FIRST),38801);
  blankPaint('band',point('band',FIRST),52903);
  blankPaint('cell',point('cell',42513),67501);
  blankPaint('cell',point('cell',92651,null),96189);
  for (const key of unscopedKeys) blankPaint(key,point(key,LTE_FIRST),110433,LTE_FIRST);
 }
 function clipped() {
  const mark = span('cell',16341), {start,end} = mark.snapshotSpan;
  check(start < view.a && view.b < end && view.w < 8000, 'trusted Shift drag put both original endpoints offscreen');
  check(Math.abs(mark.x1) < 1 && Math.abs(mark.x2 - view.px) < 1, 'connector is clipped at both plot edges');
  equal([start,end], [T0(FIRST),T0(LAST)], 'clipping preserves original endpoints');
 }
 function signature() {
  return JSON.stringify(modeledKeys.map(key => row(key).marks.map(m =>
   [m.x1,m.x2,m.y1,m.y2,m.record?.r,m.snapshotSpan?.start,m.snapshotSpan?.end])));
 }
 function denseOriginals() {
  const losses = [];
  for (const key of modeledKeys) {
   const {show,marks} = row(key);
   const originals = show.filter(p => [FIRST,4673,42513].includes(p.t-T));
   check(originals.length === 4, `${key}: dense fixture exposes all four originals`);
   const missing = originals.filter(p => !marks.some(mark => !mark.snapshotSpan && !mark.group && mark.record === p));
   if (missing.length) losses.push(`${key}: ${missing.map(p => `${clock(p.t)} ${p.r[11]}`).join(', ')}`);
  }
  return losses;
 }
 function denseTarget(key, at) {
  const mark = row(key).marks.find(m => !m.snapshotSpan && (m.record?.t === T0(at) || m.records?.some(p => p.t === T0(at))));
  check(mark, `${key}: no painted hit target near dense original ${clock(T0(at))}`);
  return mark;
 }
 function shortWidth(start,end) {
  const left = point('cell',start), right = point('cell',end), mark = span('cell',(start+end)/2);
  const width = plotCenter(right)-plotCenter(left);
  check(width >= 7.2 && width <= 8.2, `short regression must use a real 7.68 px gap, got ${width.toFixed(2)} px`);
  check(Math.abs(mark.x1-plotCenter(left)) < .01 && Math.abs(mark.x2-plotCenter(right)) < .01 &&
   y(left) === y(right) && y(left) === y(mark), 'short connector meets both original squares on the same row');
  return width;
 }
 function rawUnchanged() {
  const report = JSON.parse(q('#report').textContent);
  for (const key of ['snap','pcc','carrier','changes','event','signal']) equal(raw[key],report[key],`${key}: raw rows untouched`);
 }
 return {check,equal,control,settle,plot,point,span,segment,keyboardSpan,original,originalDetail,gap,clear,full,bracket,
  modelChecks,drawings,clipped,signature,denseOriginals,denseTarget,shortWidth,rawUnchanged};
})();
"""


def verify(browser):
    js = browser.js
    js("switchKeys(['rs','cell','channel','band','bw','freq','upbw','upfreq','cc']); p1.settle()")
    browser.click('#chart .rail .title button.plain')
    for key in ['scs', 'bwp']:
        browser.click(f'#dialog label:has(input[value="{key}"])')
    browser.click('#apply')
    browser.click('#chart .allBtn')
    js('p1.full(); p1.modelChecks(); p1.drawings()')

    close = '#dialog [aria-label="关闭"]'
    open_selection = '#selectedItem button:not([data-snapshot-endpoint])'

    def xy(key, at, mark):
        return js(f'p1.plot({key!r},{at},{mark})')

    def shift_arrow(key):
        for kind in ['rawKeyDown', 'keyUp']:
            browser.call('Input.dispatchKeyEvent', type=kind, key=key, code=key, modifiers=8,
                         windowsVirtualKeyCode={'ArrowLeft': 37, 'ArrowRight': 39}[key])

    cell = "p1.span('cell',15557)"
    middle = xy('cell', 15557, cell)
    browser.hover(middle)
    js("p1.segment('cell',15557,'X01',1,false)")
    browser.click_at(middle)
    js("p1.segment('cell',15557,'X01',1,true)")
    browser.hover(xy('cell', 15557, "p1.span('cell',15557,2)"))
    js("p1.segment('cell',15557,'X01',1,true)")
    for key, at, label, sim in [('ArrowRight', 15557, 'X02', 2), ('ArrowRight', 32519, 'X03', 1),
                                ('ArrowLeft', 15557, 'X02', 2), ('ArrowLeft', 15557, 'X01', 1)]:
        shift_arrow(key)
        js(f"p1.keyboardSpan('cell',{at},{label!r},{sim})")
    browser.key('ArrowRight', 39)
    js("p1.original('cell',19061,'X02',false)")
    browser.key('ArrowLeft', 37)
    js("p1.original('cell',6013,'X02',false)")
    browser.click('#unlock')
    js('p1.clear()')
    browser.click_at(xy('cell', 15557, "p1.span('cell',15557,2)"))
    js("p1.segment('cell',15557,'X02',2,true)")
    browser.key('Escape', 27)
    js('p1.clear()')

    for at, trigger in [(FIRST, 'kBaseband'), (LAST, 'kClientRefresh')]:
        browser.click_at(xy('cell', at, f"p1.point('cell',{at},1)"))
        js(f"p1.original('cell',{at},'X01')")
        browser.click(open_selection)
        js(f"p1.originalDetail({at},['X01','626666',{trigger!r}],false)")
        browser.click(close)
        browser.click('#unlock')

    # 50763 is just outside the last X04 observation and still within the
    # old ±2 s nearest-snapshot window. A gap must not offer that record.
    for key, at, reference in [('cell', 26217, FIRST), ('channel', 38801, FIRST), ('band', 52903, FIRST),
                               ('cell', 50763, 48973), ('cell', 67501, 42513), ('cell', 75073, 42513),
                               ('cell', 96189, 92651), ('scs', 26217, FIRST), ('bwp', 26217, FIRST)]:
        browser.hover(xy(key, at, f'p1.point({key!r},{reference})'))
        js(f'p1.gap({key!r},{at})')
    for key, at, label in [('channel', 26217, '626666'), ('band', 38801, 'n78'),
                           ('scs', 15557, '30 kHz'), ('bwp', 15557, '原码 0')]:
        browser.click_at(xy(key, at, f'p1.span({key!r},{at})'))
        js(f'p1.segment({key!r},{at},{label!r},1,true)')
        browser.click('#unlock')
    for key, value in [('bw', '10'), ('freq', '874'), ('upbw', '10'), ('upfreq', '829'), ('cc', '2450')]:
        browser.click_at(xy(key, LTE_FIRST, f'p1.point({key!r},{LTE_FIRST})'))
        js(f'p1.original({key!r},{LTE_FIRST},{value!r})')
        browser.click(open_selection)
        js(f"p1.originalDetail({LTE_FIRST},['LTE',{value!r}],false)")
        browser.click(close)
        browser.click('#unlock')

    # Zoom in on the GSCN changes so the gap falls outside both endpoint
    # glyphs' click slop; the model also checks both gaps at full extent.
    start, end = [xy('scs', offset, 'p1.point("scs",84919)') for offset in [82517, 91703]]
    browser.mouse('mousePressed', start, modifiers=8)
    browser.mouse('mouseMoved', end, held=True, modifiers=8)
    browser.mouse('mouseReleased', end, modifiers=8)
    for key, at in [('scs', 86203), ('bwp', 88603)]:
        browser.hover(xy(key, at, f'p1.point({key!r},84919)'))
        js(f'p1.gap({key!r},{at})')
    browser.click('#chart .allBtn')
    js('p1.full()')

    baseline = js('p1.signature()')
    js("$('pointGroup').focus({preventScroll:true})")
    for key, code, mode in [('ArrowDown', 40, '-1'), ('ArrowDown', 40, '1000'), ('Home', 36, '0')]:
        browser.key(key, code)
        js(f"p1.check($('pointGroup').value === {mode!r}, 'measurement grouping changed through the control'); "
           f"p1.check(view.rows.find(r => r.key === 'rs').marks.some(m => m.group) === {json.dumps(mode != '-1')}, 'measurement drawing follows grouping'); "
           f'p1.equal(p1.signature(),{json.dumps(baseline)},"grouping leaves snapshot geometry and originals untouched")')
        js('p1.drawings()')

    start, end = [xy('cell', offset, cell) for offset in [13319, 19597]]
    browser.mouse('mousePressed', start, modifiers=8)
    browser.mouse('mouseMoved', end, held=True, modifiers=8)
    browser.mouse('mouseReleased', end, modifiers=8)
    js('p1.clipped()')
    browser.click_at(xy('cell', 16341, "p1.span('cell',16341)"))
    js("p1.segment('cell',16341,'X01',1,true)")
    for key, label, sim in [('ArrowRight', 'X02', 2), ('ArrowRight', 'X02', 2),
                            ('ArrowLeft', 'X01', 1), ('ArrowLeft', 'X01', 1)]:
        shift_arrow(key)
        js(f"p1.clipped(); p1.keyboardSpan('cell',16341,{label!r},{sim})")
    browser.key('Escape', 27)
    browser.click_at(xy('cell', 16341, "p1.span('cell',16341)"))
    js("p1.segment('cell',16341,'X01',1,true)")
    browser.click(open_selection)
    js("p1.check(dlg.open && document.querySelector('#dialog .detailHero strong')?.textContent.includes('X01'), 'segment detail shows original value'); "
       "p1.bracket('#dialog',p1.span('cell',16341))")
    for side, at, trigger in [('start', FIRST, 'kBaseband'), ('end', LAST, 'kClientRefresh')]:
        browser.click(f'#dialog [data-snapshot-endpoint="{side}"]')
        js(f"p1.originalDetail({at},['X01','626666',{trigger!r}],true)")
        browser.click(close)
        js("p1.clipped(); p1.segment('cell',16341,'X01',1,true)")
        if side == 'start':
            browser.click(open_selection)
    browser.click('#chart .allBtn')
    js('p1.full()')
    if not js("$('unlock').hidden"):
        browser.click('#unlock')

    browser.click('#theme')
    js('p1.settle().then(() => p1.drawings())')
    browser.call('Emulation.setDeviceMetricsOverride', mobile=False, width=420, height=600, deviceScaleFactor=1)
    js("p1.settle().then(() => p1.check(innerWidth === 420 && $('chart').scrollWidth <= $('chart').clientWidth + 1, 'narrow chart stays within its card'))")
    if not js("!!document.querySelector('.inspector').getClientRects().length"):
        browser.click('#panelBtn')
    browser.click_at(xy('cell', 15557, cell))
    js("p1.segment('cell',15557,'X01',1,true)")
    browser.click('#theme')
    js("p1.settle().then(() => p1.segment('cell',15557,'X01',1,true,true))")
    browser.click('#unlock')
    js('p1.clear(); p1.rawUnchanged()')


def verify_dense_originals(browser):
    js = browser.js
    js("switchKeys(['rs','cell','channel','band','scs','bwp']); p1.settle()")
    browser.click('#chart .allBtn')
    js('p1.full()')
    baseline = js('p1.signature()')
    losses = [f'automatic: {problem}' for problem in js('p1.denseOriginals()')]
    js("$('pointGroup').focus({preventScroll:true})")
    for mode in ['-1', '1000']:
        browser.key('ArrowDown', 40)
        js(f"p1.check($('pointGroup').value === {mode!r}, 'measurement grouping changed through the control')")
        losses += [f'{mode}: {problem}' for problem in js('p1.denseOriginals()')]
        if js('p1.signature()') != baseline:
            losses.append(f'{mode}: measurement grouping changed dense snapshot geometry')
    # This is observable via real input: clicking the later distinct original
    # must open its details, even when both times fall within a single bucket.
    at = 4673
    browser.click_at(js(f"p1.plot('scs',{at},p1.denseTarget('scs',{at}))"))
    try:
        js(f"p1.original('scs',{at},'30 kHz')")
        browser.click('#selectedItem button:not([data-snapshot-endpoint])')
        js(f"p1.originalDetail({at},['X01','kClientRefresh'],false)")
    except AssertionError as error:
        losses.append(f'1000: clicking the later SCS square did not locate its original: {str(error).splitlines()[0]}')
    if losses:
        raise AssertionError('Dense snapshots lost separate original glyphs/hit targets:\n' + '\n'.join(losses))


def verify_short_connector(browser):
    js = browser.js
    js("switchKeys(['rs','cell']); p1.settle()")
    browser.click('#chart .allBtn')
    js('p1.full()')
    width = js(f'p1.shortWidth({SHORT_START},{SHORT_END})')

    def xy(at, mark):
        return js(f"p1.plot('cell',{at},{mark})")

    for at, trigger in [(SHORT_START, 'kBaseband'), (SHORT_END, 'kClientRefresh')]:
        browser.click_at(xy(at, f"p1.point('cell',{at},1)"))
        js(f"p1.original('cell',{at},'X01')")
        browser.click('#selectedItem button:not([data-snapshot-endpoint])')
        js(f"p1.originalDetail({at},['X01','626666',{trigger!r}],false)")
        browser.click('#dialog [aria-label="关闭"]')
        browser.click('#unlock')

    # Points just beyond the wide hit slop are within ±2 s of an endpoint.
    # Neither side may borrow the endpoint's value at an unsupported time.
    for at, endpoint in [(SHORT_START - 1800, SHORT_START), (SHORT_END + 1800, SHORT_END)]:
        place = xy(at, f"p1.point('cell',{endpoint},1)")
        browser.hover(place)
        js(f"p1.gap('cell',{at})")
        browser.click_at(place)
        js(f"p1.gap('cell',{at})")
        browser.click('#unlock')

    middle = xy(SHORT_MIDDLE, f"p1.span('cell',{SHORT_MIDDLE})")
    browser.hover(middle)
    browser.click_at(middle)
    try:
        js(f"p1.segment('cell',{SHORT_MIDDLE},'X01',1,true)")
    except AssertionError as error:
        selection = js("$('selectedItem').textContent")
        raise AssertionError(f'{width:.2f} px connector midpoint locked {selection!r}: {error}') from error
    browser.click('#unlock')
    js('p1.clear()')


def run(browser_path, work, data, verify_case, connect):
    profile = work / 'profile'
    report = work / 'report.html'
    errors = "<script>addEventListener('error', e => document.documentElement.dataset.testError = e.error?.stack || e.message);</script>"
    constants = f'const T={T},END={END},FIRST={FIRST},LAST={LAST},LTE_FIRST={LTE_FIRST},LTE_LAST={LTE_LAST};'
    html = page(data).replace('</head>', errors + '</head>', 1)
    report.write_text(html.replace('</body>', f'<script>{constants}\n{CHECKS}</script></body>', 1), encoding='utf-8')
    with subprocess.Popen([
        browser_path, '--headless=new', '--disable-gpu', '--disable-background-networking',
        '--disable-component-update', '--host-resolver-rules=MAP * ~NOTFOUND', '--no-first-run',
        '--no-default-browser-check', '--remote-debugging-port=0', '--window-size=1440,980',
        f'--user-data-dir={profile}', report.as_uri() + '#wireless',
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
        try:
            socket = connect(debug_target(process, profile), timeout=10, suppress_origin=True)
            try:
                browser = Browser(socket)
                ready(browser)
                verify_case(browser)
            finally:
                socket.close()
        finally:
            if process.poll() is None:
                process.terminate()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', help='Edge or Chromium executable')
    args = parser.parse_args()
    try:
        from websocket import create_connection as connect
    except ImportError as error:
        raise SystemExit('Install websocket-client for the local Edge test (python -m pip install websocket-client).') from error

    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    browser_path = args.browser or find_browser()
    failures = []
    with tempfile.TemporaryDirectory(prefix='p1_snapshot_timeline_', dir=target, ignore_cleanup_errors=True) as temp:
        for name, data, verify_case in [('interaction', fixture(), verify),
                                        ('dense-originals', fixture(dense=True), verify_dense_originals),
                                        ('short-connector', short_fixture(), verify_short_connector)]:
            work = Path(temp) / name
            work.mkdir()
            try:
                run(browser_path, work, data, verify_case, connect)
            except AssertionError as error:
                failures.append(f'p1_snapshot_timeline {name}: FAIL: {error}')
            else:
                print(f'p1_snapshot_timeline {name}: PASS', flush=True)
    if failures:
        raise SystemExit('\n'.join(failures))


if __name__ == '__main__':
    main()
