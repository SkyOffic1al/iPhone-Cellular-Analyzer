"""Run synthetic Overview bound/interaction regressions in local Edge/Chromium.

Usage: python -B tests/p1_overview_bounds.py [--browser PATH] [--case CASE ...]
"""

import argparse
from html import unescape
import json
from pathlib import Path
import re
import subprocess
import tempfile

from p0_metrics import BASE, ROOT, find_browser
from report_assets import page


HOUR = 3_600_000
NR = (600_137, 1_110_693)
IDLE = (300_107, NR[1])
CONNECTED = (NR[0], 1_380_751)
LTE = (2_100_181, 2_655_219)
COUNTERS = (7_500_123, 8_100_521)
RTT = (9_100_157, 9_200_321)
SPEED_AT_COUNTER = (COUNTERS[0] - 10_000, COUNTERS[0] + 10_000)
WIRELESS_GAP = (60_000, 360_000)
GAP_SIGNAL = (0, 390_000)
DAY = (15_200_451, 16_235_769)
HOURLY = (18_615_243, 19_453_821)
SPEED_FALLBACK = (-9 * HOUR + 143, 10 * HOUR + 2000)
POWER_FALLBACK = (-4 * HOUR + 311, 7 * HOUR + 647)
EDGE_POINT = 2_113_117

CASES = {
    'nr': 'wireless', 'counters': 'performance', 'energy': 'diagnostics',
    'single': 'wireless', 'simultaneous': 'wireless', 'short': 'wireless',
    'fallback': 'wireless', 'empty-mode': 'wireless', 'no-records': 'wireless',
    'rtt-detail': 'performance', 'quality-gap': 'diagnostics', 'counter-instant': 'performance',
}


def signal(at, power, sim=1):
    return [BASE + at, sim, 'LTE', power, 6, -11, -75]


def history(start, end, idle, connected):
    return [BASE + end, 816707, end - start, *idle, *connected]


def mixed_fixture(data):
    idle = [31, 0, 0, 0, 0, 0]
    connected = [0, 0, 0, 0, 0, 61]
    missing = [None] * 6
    zeros = [0] * 6
    data['nrhist'] = [
        history(-8 * HOUR, -7 * HOUR, zeros, zeros),
        history(IDLE[0], 390_339, idle, missing),
        history(NR[0], 660_419, idle, connected),
        history(1_050_127, NR[1], connected, idle),
        history(1_290_883, CONNECTED[1], missing, connected),
        history(8 * HOUR, 9 * HOUR, zeros, zeros),
    ]
    data['signal'] = [signal(-6 * HOUR, 0), signal(LTE[0], -111), signal(LTE[1], -73, 2),
                      signal(6 * HOUR, -32768), [BASE + 7 * HOUR, 1, 'NR', -92, 8, -11, None]]
    data['usage'] = [[BASE + at, interface, rx, tx] for at, interface, rx, tx in [
        (-7 * HOUR, 'pdp_ip4', None, None), (-5 * HOUR, 'pdp_ip0', 80_000_000, 90_000_000),
        (COUNTERS[0], 'pdp_ip4', 4_000_000, None), (COUNTERS[1], 'pdp_ip4', None, 9_000_000),
        (7 * HOUR, 'pdp_ip0', 91_000_000, 92_000_000), (9 * HOUR, 'pdp_ip4', None, None),
    ]]
    data['energy'] = [[BASE + at, period, node, 0, 0, value * 1000 if value is not None else None, value, '原始']
                      for at, period, node, value in [
        (-7 * HOUR, 86400, 'BB', None), (-6 * HOUR, 86400, 'BB-Pssi', 87),
        (DAY[0], 86400, 'BB', 2), (DAY[1], 86400, 'BB', 7),
        (HOURLY[0], 3600, 'BB', 3), (HOURLY[1], 3600, 'BB', 8),
        (7 * HOUR, 3600, 'BB-Pssi', 83), (8 * HOUR, 3600, 'BB', None),
    ]]
    data['power'] = [[BASE - 5 * HOUR, 'BB', 5000, 5], [BASE + 10 * HOUR, 'BB', 7000, 7]]
    data['detail'] = [[BASE - 4 * HOUR, 7, 331, 1, 5, 1], [BASE + 11 * HOUR, 5, 800, 1, 6, 2]]
    data['speed'].insert(1, [BASE + 653_173, 2, 100, 100, 9, 4])
    return data


def network_fixture(data, single_counter):
    data['usage'] = [[BASE + at, 'pdp_ip4', 4_000_000 + i * 1000, 8_000_000 + i * 1000]
                     for i, at in enumerate(COUNTERS[:1] if single_counter else COUNTERS)]
    data['flow'] = [[BASE + at, 'nr_sa_sub6', 'TCP', 'good', rtt, dns, 0, 11, 123,
                     0, 0, 0, 0, 0, 0, None, None, None, None, None, None, 'A001', None, None]
                    for at, rtt, dns in [(RTT[0], 41, 7), (RTT[1], 97, 22)]]
    data['speed'] = [[BASE + SPEED_AT_COUNTER[0], 20, 3000, 800, 15, 4]]
    return data


def quality_gap_fixture(data):
    left, right = WIRELESS_GAP
    data['signal'] = [signal(GAP_SIGNAL[0], -98), signal(left, -104), signal(100_000, -77, 2),
                      [BASE + right, 1, 'NR', -89, 8, -10, None], signal(GAP_SIGNAL[1], -94)]
    # The gap mostly lies beyond the default NR history, and its two anchors
    # are on different RATs. The neighbouring gaps are not longer than 60 s.
    data['nrhist'] = [history(-35_000, 65_000, [10, 0, 0, 0, 0, 0], [0] * 6)]
    data['reporting'] = [[BASE + at, sim, on] for at, sim, on in [
        (70_000, 1, False), (80_000, 2, False), (300_000, 2, True), (330_000, 1, True),
    ]]
    data['screen'] = [[BASE + 90_000, True, '合成活动'], [BASE + 310_000, False, '合成非活动']]
    data['snap'] = [[BASE + at, sim, name, 'NR', 78, channel, None, None, None, '001-01',
                     None, None, BASE + at, 'kBaseband', None] for at, sim, name, channel in [
        (91_000, 2, 'XOther', 625000), (95_000, 1, 'XFirst', 626000), (320_000, 1, 'XLast', 627000),
    ]]
    data['speed'] = [[BASE + 250_000, 5, 71, 13, 1, 1], [BASE + 350_000, 20, 93, 17, 2, 2]]
    return data


def fixture(case):
    data = {'info': {'capture': BASE + 12 * HOUR + 491, '时区偏移分钟': 330, 'internet': 'pdp_ip4'}}
    if case == 'no-records':
        return data
    if case in ('rtt-detail', 'counter-instant'):
        return network_fixture(data, case == 'counter-instant')
    if case == 'quality-gap':
        return quality_gap_fixture(data)
    data['speed'] = [[BASE + SPEED_FALLBACK[0], 2, 100, 100, 1, 1],
                     [BASE + 10 * HOUR, 2, 100, 100, 2, 1]]
    if case in ('nr', 'counters', 'energy'):
        return mixed_fixture(data)
    if case == 'empty-mode':
        data['nrhist'] = [history(NR[0], NR[1], [0, 0, 5, 0, 0, 0], [None] * 6)]
    elif case == 'fallback':
        data['power'] = [[BASE + POWER_FALLBACK[0], 'BB', 5000, 5],
                         [BASE + POWER_FALLBACK[1], 'BB', 7000, 7]]
    else:
        data['signal'] = [signal(EDGE_POINT, -111)]
        if case in ('short', 'simultaneous'):
            data['signal'].append(signal(EDGE_POINT + (7 if case == 'short' else 0), -73, 2))
    return data


# Read millisecond-precise selections through the public custom-date dialog.
# Synthetic PointerEvents have no browser pointer to capture; bypass only capture,
# so the actual installed pointer listeners and draw/selection paths still run.
CHECKS = r"""
(async () => {
const query = selector => document.querySelector(selector);
const nav = () => query('#navBox');
const rightEdge = () => (nav().clientWidth-.35)/nav().getBoundingClientRect().width;
const assert = (test, label) => { if (!test) throw Error(label); };
const equal = (actual, expected, label) => assert(JSON.stringify(actual) === JSON.stringify(expected),
  `${label}: got ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
const span = ([a, b]) => b-a;
const at = ([a, b], fraction) => Math.round(a+(b-a)*fraction);
const archiveOffset = 330*60000;
const localTime = t => new Date(t+archiveOffset).toISOString().slice(0,-1);
const clockLabel = t => localTime(t).slice(5).replace('T', ' ');
const currentBounds = () => {
  query('#bounds').click();
  const inputs = ['#dt0', '#dt1'].map(query);
  assert(inputs.every(Boolean), 'custom date controls are available for a range with records');
  const result = inputs.map(input => Date.parse(input.value+'Z')-archiveOffset);
  query('#dialog [aria-label="关闭"]').click();
  return result;
};
const activeBounds = (scope, label) => {
  const result = currentBounds();
  assert(result.every(Number.isFinite) && span(result)>0, `${label}: positive finite range: ${result}`);
  assert(result[0]>=scope[0] && result[1]<=scope[1], `${label}: ${result} outside ${scope}`);
  return result;
};
const frame = (range, scope, label) => {
  const box = nav().getBoundingClientRect(), selected = nav().querySelector('.frame').getBoundingClientRect();
  const left = (range[0]-scope[0])/span(scope)*box.width;
  const right = (range[1]-scope[0])/span(scope)*box.width;
  assert(box.width>100 && Math.abs(selected.left-box.left-left)<=2 && Math.abs(selected.right-box.left-right)<=2,
    `${label}: frame ${selected.left-box.left}–${selected.right-box.left}px, expected ${left}–${right}px`);
};
const axis = (scope, label) => {
  const labels = [...query('#overview .fullTicks').children].map(el => el.textContent);
  for (const time of new Set(scope)) {
    assert(labels.includes(clockLabel(time)), `${label}: Overview axis shows exact ${clockLabel(time)}; got ${labels}`);
  }
};
const all = (scope, label) => {
  query('#chart .allBtn').click();
  equal(currentBounds(), scope, `${label}: 全时段 uses exact bounds`);
  axis(scope, label);
  if (span(scope)) frame(scope, scope, label);
};
const select = (id, value) => {
  const input = query('#'+id);
  assert(input && [...input.options].some(option => option.value===value), `${id}: option ${value} is available`);
  input.value = value;
  input.dispatchEvent(new Event('change', {bubbles:true}));
};
const routeTo = name => new Promise(resolve => {
  addEventListener('hashchange', resolve, {once:true});
  query(`#side a[href="#${name}"]`).click();
});
const pointer = (target, type, x, y, shiftKey=false, plot=nav()) => {
  const box = plot.getBoundingClientRect();
  target.dispatchEvent(new PointerEvent(type, {bubbles:true, cancelable:true, pointerId:1, pointerType:'mouse',
    button:0, buttons:type==='pointerup'?0:1, clientX:box.left+x*box.width, clientY:box.top+y, shiftKey}));
};
const drag = (start, end, {shift=false, plot=nav(), target=plot}={}) => {
  pointer(target, 'pointerdown', start, 26, shift, plot);
  pointer(plot, 'pointermove', end, 26, shift, plot);
  pointer(plot, 'pointerup', end, 26, shift, plot);
};
const tip = (x,y) => {
  pointer(nav(), 'pointermove', x, y);
  const output = nav().querySelector('.navTip');
  return output.hidden?'':output.textContent;
};
const hit = (x, text, label, time) => {
  // Percentage bars and numeric points have different y scales. Search only
  // the main chart, stopping at the first labeled coverage strip underneath.
  const firstStrip = [...query('#overview .leftAxis').children].at(-4);
  const limit = parseFloat(firstStrip.style.top)-12;
  for (let y=4; y<limit; y+=3) {
    const hover = tip(x,y);
    if (!hover.includes(text) || (time!==undefined && !hover.includes(clockLabel(time)))) continue;
    pointer(nav(), 'pointerdown', x, y);
    pointer(nav(), 'pointerup', x, y);
    assert(query('#selectedItem').textContent.includes(text) && query('#selectedItem strong'), `${label}: click pins original evidence`);
    return;
  }
  throw Error(`${label}: no selectable ${text} at ${(100*x).toFixed(2)}% of the axis`);
};
const gap = (x, label) => assert(tip(x, 35).includes('附近无有效记录'), `${label}: true gap has no record`);
const pixel = (x, y) => {
  const canvas = nav().querySelector('canvas'), scale = canvas.height/canvas.clientHeight;
  return String(canvas.getContext('2d').getImageData(Math.floor(x*canvas.width),Math.floor(y*scale),1,1).data);
};
const brush = (scope, left, right, label) => {
  const range = activeBounds(scope, label);
  // PointerEvent coordinates can be quantized to a CSS pixel. The actual
  // axis endpoints are checked separately, exactly, via the date controls.
  const tolerance = span(scope)/nav().clientWidth+2;
  assert(Math.abs(range[0]-at(scope,left))<=tolerance && Math.abs(range[1]-at(scope,right))<=tolerance,
    `${label}: selection ${range} does not map to ${left}–${right} of ${scope}`);
  frame(range, scope, label);
  return range;
};
const doubleClick = target => target.dispatchEvent(new MouseEvent('dblclick', {bubbles:true, cancelable:true}));
const wheel = (delta, x) => {
  const box = nav().getBoundingClientRect();
  const request = window.requestAnimationFrame;
  let nextFrame;
  try {
    // Flush the frame requested by the real wheel listener. Headless Edge
    // can dump the DOM before its compositor produces another frame.
    window.requestAnimationFrame = callback => { nextFrame = callback; return -1; };
    nav().dispatchEvent(new WheelEvent('wheel', {bubbles:true, cancelable:true, deltaY:delta,
      clientX:box.left+x*box.width, clientY:box.top+26}));
  } finally {
    window.requestAnimationFrame = request;
  }
  nextFrame?.(performance.now());
};

function gestures(scope, label) {
  const initial = activeBounds(scope, `${label}: initial`);
  axis(scope, `${label}: initial`);
  frame(initial, scope, `${label}: initial`);
  all(scope, label);
  drag(.21,.54,{shift:true});
  const selection = brush(scope,.21,.54,`${label}: Shift drag in Overview`);
  drag(.33,1.3);
  let moved = activeBounds(scope, `${label}: pan right outside plot`);
  equal(moved[1], scope[1], `${label}: right pan clamps exactly`);
  assert(Math.abs(span(moved)-span(selection))<=1, `${label}: pan preserves width`);
  drag(.85,-.3);
  moved = activeBounds(scope, `${label}: pan left outside plot`);
  equal(moved[0], scope[0], `${label}: left pan clamps exactly`);
  assert(Math.abs(span(moved)-span(selection))<=1, `${label}: pan preserves width at left edge`);
  drag((moved[1]-scope[0])/span(scope),1.3,{target:nav().querySelector('[data-act="b"]')});
  equal(currentBounds(),scope,`${label}: right handle clamps at real end`);
  for (const anchor of [0,1]) {
    const outside = anchor===0?-.02:1.02;
    wheel(-250, outside);
    const zoomed = activeBounds(scope, `${label}: wheel zoom in at ${anchor}`);
    assert(span(zoomed)<span(scope), `${label}: wheel shrinks the range`);
    equal(zoomed[anchor],scope[anchor],`${label}: wheel respects the anchored endpoint`);
    wheel(250, outside);
    wheel(250, outside);
    equal(currentBounds(),scope,`${label}: wheel out cannot grow past Overview`);
  }
  const plot = query('#chart .plot');
  drag(.23,.76,{shift:true,plot});
  brush(scope,.23,.76,`${label}: Shift box selection in timeline`);
  query('#chart button[aria-label="缩小"]').click();
  activeBounds(scope, `${label}: zoom preset inside scope`);
  doubleClick(nav());
  equal(currentBounds(),initial,`${label}: Overview double-click restores initial range`);
  drag(.34,.65,{shift:true,plot});
  doubleClick(plot);
  equal(currentBounds(),initial,`${label}: timeline double-click restores initial range`);
  all(scope, label);
}

function outsideDates(scope, proposed=[scope[0]-60000,scope[1]+60000]) {
  const before = currentBounds();
  query('#bounds').click();
  query('#dt0').value = localTime(proposed[0]);
  query('#dt1').value = localTime(proposed[1]);
  query('#dialog .primary').click();
  const dialog = query('#dialog');
  if (dialog.open) {
    assert(query('#error').textContent, 'out-of-domain input reports the valid range');
    query('#dialog [aria-label="关闭"]').click();
    equal(currentBounds(),before,'rejected input preserves selection');
  } else {
    equal(currentBounds(),scope,'out-of-domain input clamps to the Overview bounds');
  }
}

async function checkNR() {
  gestures(SCOPES.nr, 'NR all modes');
  equal(query('#overview .badge').textContent,'RSRP · 2 有效窗','NR top includes only valid full windows');
  gap(.5,'NR gap between windows');
  assert(pixel(.05,35)!==pixel(.497,35) && pixel(.95,35)!==pixel(.497,35), 'NR paints both edge windows and leaves the gap unpainted');
  hit(.001,'NR 分档占比','first NR window starts at left edge',SCOPES.nr[0]);
  hit(.999,'NR 分档占比','last NR window extends to right edge',BASE+1_050_127);
  assert(query('#selectedItem .binValues').textContent.includes('66.3%'), 'clipping uses the original whole-window weights');
  all(SCOPES.nr,'before testing overlapping selections');
  drag(.2,.5,{shift:true});
  const retained = currentBounds();
  select('binMode','idle');
  equal(currentBounds(),retained,'switch preserves an existing range inside the new bounds');
  axis(SCOPES.idle,'idle switch with a retained selection');
  all(SCOPES.idle,'switch to idle');
  gap(.5,'idle retains gaps between valid windows');
  for (const [mode, key] of [['conn','connected'],['all','nr']]) {
    select('binMode',mode);
    activeBounds(SCOPES[key],`switch to ${mode}`);
    all(SCOPES[key],`switch to ${mode}`);
    gap(.5,`${mode} retains the gap between valid windows`);
  }
  select('moments','peak');
  const preset = activeBounds(SCOPES.nr,'downlink peak preset stays within NR extent');
  assert(preset[0]<=BASE+653_173 && preset[1]>=BASE+655_173,'peak preset reveals the original speed interval');
  outsideDates(SCOPES.nr);
  select('overviewRat','LTE');
  activeBounds(SCOPES.lte,'switch to LTE');
  all(SCOPES.lte,'LTE only uses valid sparse RSRP points');
  gap(.5,'LTE preserves the gap between points');
  hit(.001,'-111 dBm','first LTE point selectable',SCOPES.lte[0]);
  hit(rightEdge(),'-73 dBm','last LTE point selectable',SCOPES.lte[1]);
  await routeTo('performance');
  activeBounds(SCOPES.counters,'performance after visiting LTE');
  await routeTo('diagnostics');
  activeBounds(SCOPES.day,'diagnostics after visiting performance');
  await routeTo('wireless');
  equal(query('#overviewRat').value,'LTE','returning to wireless preserves selected RAT');
  activeBounds(SCOPES.lte,'return to LTE extent');
  all(SCOPES.lte,'return to LTE extent');
  select('overviewRat','NR');
  all(SCOPES.nr,'return to exact NR extent');
}

function checkCounters() {
  gestures(SCOPES.counters,'network counters');
  gap(.5,'counters are sparse');
  hit(.001,'累计接收','downlink-only first counter',SCOPES.counters[0]);
  hit(.999,'累计发送','uplink-only last counter',SCOPES.counters[1]);
  all(SCOPES.counters,'counter points stay selectable after pinning both edges');
}

function checkEnergy() {
  gestures(SCOPES.day,'daily BB energy');
  hit(.001,'BB 日能量','first daily energy bucket',SCOPES.day[0]);
  hit(.999,'BB 日能量','last daily energy bucket',SCOPES.day[1]);
  select('energyMode','bbHour');
  activeBounds(SCOPES.hourly,'switch to BB hourly energy');
  all(SCOPES.hourly,'BB hourly energy excludes daily, Pssi and other BB sources');
  gap(.5,'hourly BB energy retains real gaps');
  hit(.001,'BB 小时能量','first hourly energy bucket',SCOPES.hourly[0]);
  hit(.999,'BB 小时能量','last hourly energy bucket',SCOPES.hourly[1]);
  select('energyMode','bbDay');
  activeBounds(SCOPES.day,'switch back to BB daily energy');
  all(SCOPES.day,'daily domain restored');
}

function checkSmall() {
  const scope = SCOPES.point, instant = scope[0];
  if (CASE==='short') {
    const scope = [instant,instant+7];
    activeBounds(scope,'7 ms initial range');
    all(scope,'7 ms is not rounded or padded');
    hit(.001,'-111 dBm','7 ms first point',instant);
    hit(rightEdge(),'-73 dBm','7 ms last point',scope[1]);
    wheel(250,.5);
    equal(currentBounds(),scope,'wheel cannot expand 7 ms');
    return;
  }
  equal(currentBounds(),scope,`${CASE}: initial selection stays at original timestamp`);
  all(scope,CASE);
  const count = CASE==='single'?1:2;
  const middle = (nav().clientWidth/2+.5)/nav().getBoundingClientRect().width;
  assert(tip(middle,35).includes(`${count} 个有效测量点`),`${CASE}: coincident measurements retain their real denominator`);
  hit(middle,'dBm',`${CASE}: original record reachable`,instant);
  equal(query('#readClock').textContent,clockLabel(instant),`${CASE}: point time unchanged by display fallback`);
  wheel(250, .5);
  equal(currentBounds(),scope,`${CASE}: wheel stays within the finite display fallback`);
}

async function checkFallback() {
  if (CASE==='no-records') {
    for (const name of ['wireless','performance','diagnostics']) {
      if (name!=='wireless') await routeTo(name);
      const box = nav();
      assert(box.querySelector('.frame').hidden && !query('#overview .fullTicks span'), `${name}: no fabricated axis or selection`);
      query('#bounds').click();
      assert(!query('#dialog').open, `${name}: no date controls without a range`);
      drag(.25,.65,{shift:true});
      doubleClick(box);
      assert(box.querySelector('.frame').hidden, `${name}: gestures cannot create coverage`);
    }
    return;
  }
  const scope = SCOPES.speedFallback;
  activeBounds(scope,`${CASE}: initial fallback`);
  all(scope,`${CASE}: usable fallback`);
  gap(.5,`${CASE}: no phantom top records`);
  if (CASE==='empty-mode') {
    select('binMode','idle');
    all(SCOPES.nr,'valid idle source replaces fallback extent');
    select('binMode','conn');
    all(scope,'empty connection mode returns to fallback');
  } else {
    assert(query('#overview .overviewName').textContent.includes('覆盖'), `${CASE}: neutral coverage title`);
    await routeTo('performance');
    all(scope,'no counters: fall back to valid throughput intervals');
    await routeTo('diagnostics');
    all(SCOPES.powerFallback,'no energy buckets: fall back to valid BB evidence');
  }
}

function restoreDefault(scope) {
  const status = query('#coverageStatus');
  const back = status.querySelector('button');
  assert(!status.hidden && back.textContent.includes('返回默认首图'), 'alternate coverage exposes a return to default');
  back.click();
  equal(query('#overviewScope').value,'','return restores default coverage');
  equal(currentBounds(),scope,'return restores the original counter extent');
  axis(scope,'returned to original counter axis');
  assert(query('#coverageStatus').hidden,'alternate coverage notice clears');
}

function checkRTTDetail() {
  const scope = SCOPES.counters, rtt = SCOPES.rtt;
  all(scope,'default counter range with RTT outside');
  drag(.2,.55,{shift:true});
  drag(.4,1.5);
  equal(currentBounds()[1],scope[1],'ordinary Overview pan clamps at the counter end');
  const plot = query('#chart .plot');
  drag(.5,-.5,{plot});
  equal(currentBounds()[1],scope[1],'ordinary timeline pan cannot reach the RTT source');
  outsideDates(scope,rtt);
  equal(query('#overviewScope').value,'','ordinary pan and out-of-bounds dates do not switch source');
  axis(scope,'axis stays on counters after rejected expansion');

  select('which','flow');
  const records = [...document.querySelectorAll('#grid tbody .stamp')];
  equal(records.map(button=>button.textContent),rtt.map(clockLabel),'both off-Overview RTT rows are available in record details');
  records[1].click();
  equal(query('#overviewScope').value,'rtt','explicit record location opens RTT coverage');
  axis(rtt,'record jumps to the actual RTT axis');
  const selection = activeBounds(rtt,'RTT location selection');
  equal(selection[1],rtt[1],'location includes the selected RTT endpoint');
  equal(query('#readClock').textContent,clockLabel(rtt[1]),'RTT cursor is at the original timestamp');
  assert(query('#focusTime').textContent.includes('已固定'),'record location locks the RTT cursor');
  equal(query('#selectedItem strong').textContent,'97 ms','selected original RTT');
  equal(query('#chart [data-key="dns"] b').textContent,'22 ms','selected RTT uses DNS from the same row');
  query('#selectedItem button').click();
  const dialog = query('#dialog');
  assert(dialog.open && dialog.querySelector('.detailHero').textContent.includes(clockLabel(rtt[1])),
    'locked RTT opens the original record detail');
  query('#dialog [aria-label="关闭"]').click();
  outsideDates(rtt,scope);
  equal(query('#overviewScope').value,'rtt','out-of-bounds dates cannot change RTT back to counters');
  restoreDefault(scope);
  assert(query('#focusTime').disabled && !query('#selectedItem strong'),'return clears the out-of-scope lock');
}

async function checkQualityGap() {
  const scope = SCOPES.wirelessGap, signalScope = SCOPES.gapSignal;
  const link = query('#quality table[aria-label="长空档明细"] tbody button');
  assert(link && link.closest('tr').textContent.includes('SIM 1'),'quality panel links to the same-SIM gap');
  const details = link.closest('details'), outer = details.parentElement.closest('details');
  outer.querySelector(':scope > summary').click();
  details.querySelector(':scope > summary').click();
  assert(link.getClientRects().length>0,'the gap link is visible after expanding the quality disclosures');
  link.click();
  await new Promise(resolve => addEventListener('hashchange',resolve,{once:true}));
  equal(location.hash,'#wireless','quality link opens wireless diagnostics');
  equal(query('#overviewScope').value,'sim:1','quality link selects the correct SIM coverage');
  axis(signalScope,'SIM axis includes all of its actual signal points');
  equal(currentBounds(),scope,'quality link selects the full 60–360 s gap');
  const gap = query('#insights table[aria-label="精细信号空档"] tbody tr');
  assert(gap,'the full gap is listed after following the link');
  const anchors = [...gap.cells[1].querySelectorAll('button')];
  equal(anchors.map(button=>button.textContent),scope.map(clockLabel),'both original signal anchors are reachable');
  equal(gap.cells[2].textContent,'300 秒 / 300 秒','the original gap is not clipped');
  equal([...gap.cells].slice(4).map(cell=>cell.textContent),['1 / 1','2','2 / 1 / 1'],
    'whole-gap screen, same-SIM snapshot and throughput counts');

  const evidence = '#ins-gap-evidence';
  assert(query(`${evidence} h4`)?.textContent.includes('SIM 1'),'quality link opens the exact gap evidence panel');
  const source = `${evidence} [data-ins-select="gapSource"]`;
  const options = [...query(source).options].map(option=>option.textContent);
  equal(options,['停启配对（1）','屏幕通知（2）','同 SIM 快照（2）','接口吞吐区间（2）'],
    'all four original evidence sources remain available');
  const tableRows = () => [...document.querySelectorAll(`${evidence} tbody tr`)];
  equal([...tableRows()[0].querySelectorAll('button')].map(button=>button.textContent),
    [`停 ${clockLabel(BASE+70000)}`,`启 ${clockLabel(BASE+330000)}`],'original same-SIM stop and start both remain visible');
  for (const [value, cells, wanted] of [
    ['1',[1,2],[['活动','合成活动'],['非活动','合成非活动']]],
    ['2',[1],[['NR / n78'],['NR / n78']]],
    ['3',[2,3],[['完整且有收发','71 / 13'],['部分相交','93 / 17']]],
  ]) {
    const input = query(source);
    input.value = value;
    input.dispatchEvent(new Event('change',{bubbles:true}));
    equal(tableRows().map(row=>cells.map(i=>row.cells[i].textContent)),wanted,`${options[value]} exposed in full`);
    if (value==='2') equal(tableRows().map(row=>row.querySelector('button').textContent),
      [95000,320000].map(offset=>clockLabel(BASE+offset)),'evidence excludes the other SIM snapshot');
  }
  query('#insights table[aria-label="精细信号空档"] tbody tr').cells[1].querySelectorAll('button')[1].click();
  assert(query('#dialog').open && query('#dialog .detailHero').textContent.includes('-89 dBm'),
    'the right anchor opens the original NR measurement detail');
  equal(query('#readClock').textContent,clockLabel(scope[1]),'the right anchor locks at the exact original timestamp');
}

async function checkCounterInstant() {
  const t = SCOPES.counters[0], scope = [t,t];
  all(scope,'one timestamp for both interface counters');
  // A selection change schedules the statistics refresh after the chart redraw.
  await new Promise(resolve=>setTimeout(resolve,120));
  assert(query('#metrics').textContent.includes('当前选区没有有效记录；整包此指标有 2 条'),
    'empty RTT selection is distinguished from an empty report');
  select('statKey','rx');
  select('speedWeight','duration');
  const metrics = () => query('#metrics').textContent;
  assert(metrics().includes('0 条贡献有效时长的区间记录') &&
    metrics().includes('选区 0 秒 · 观测区间并集 0 秒 · 有效且无重叠 0 秒'),
    'the throughput interval crossing the counter timestamp gets no weight');
  const quantiles = () => [...document.querySelectorAll('#metrics .vitals strong')].map(el=>el.textContent);
  equal(quantiles(),Array(5).fill('—'),'zero duration does not synthesize a rate quantile');
  select('overviewScope','rx');
  all(SCOPES.speedAtCounter,'explicit throughput coverage');
  select('speedWeight','duration');
  assert(metrics().includes('1 条贡献有效时长的区间记录') && metrics().includes('有效且无重叠 20 秒'),
    'the same original interval contributes once when the selection has duration');
  restoreDefault(scope);
  select('overviewScope','rtt');
  all(SCOPES.rtt,'explicit RTT coverage from a single counter point');
  equal(query('#statKey').value,'rtt','choosing RTT coverage selects RTT statistics');
  assert(metrics().includes('2 条有效记录'),'both real RTT points contribute after switching coverage');
  equal(quantiles(),['41','41','69','97','97'],'RTT statistics use the original points');
}

  const capture = Element.prototype.setPointerCapture;
  try {
    Element.prototype.setPointerCapture = () => {};
    const checks = {nr:checkNR,counters:checkCounters,energy:checkEnergy,single:checkSmall,
      simultaneous:checkSmall,short:checkSmall,fallback:checkFallback,'empty-mode':checkFallback,'no-records':checkFallback,
      'rtt-detail':checkRTTDetail,'quality-gap':checkQualityGap,'counter-instant':checkCounterInstant};
    await checks[CASE]();
    const original = JSON.parse(query('#report').textContent);
    for (const [key, records] of Object.entries(original)) {
      if (Array.isArray(records)) equal(raw[key],records,`${key}: original rows and order unchanged`);
    }
    document.documentElement.dataset.overviewBoundsResult = 'pass';
  } catch (error) {
    document.documentElement.dataset.overviewBoundsError ||= error.stack;
  } finally {
    Element.prototype.setPointerCapture = capture;
  }
})();
"""


def run(browser, work, case):
    scopes = {name: [BASE + start, BASE + end] for name, (start, end) in {
        'nr': NR, 'idle': IDLE, 'connected': CONNECTED, 'lte': LTE, 'counters': COUNTERS,
        'day': DAY, 'hourly': HOURLY, 'speedFallback': SPEED_FALLBACK, 'powerFallback': POWER_FALLBACK,
        'point': (EDGE_POINT, EDGE_POINT),
        'rtt': RTT, 'speedAtCounter': SPEED_AT_COUNTER, 'wirelessGap': WIRELESS_GAP, 'gapSignal': GAP_SIGNAL,
    }.items()}
    hook = ('<script>window.onerror=(_,s,l,c,e)=>'
            'document.documentElement.dataset.overviewBoundsError=e?.stack||String(_);</script>')
    checks = f'<script>const CASE={json.dumps(case)},BASE={BASE},SCOPES={json.dumps(scopes)};{CHECKS}</script>'
    report = work / f'{case}.html'
    report.write_text(page(fixture(case))
                      .replace('<script type="application/json"', hook + '<script type="application/json"', 1)
                      .replace('</body>', checks + '</body>', 1), encoding='utf-8')
    cmd = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking',
           '--disable-component-update', '--disable-sync', '--no-first-run', '--host-resolver-rules=MAP * ~NOTFOUND',
           '--window-size=1280,920', '--virtual-time-budget=5000',
           f'--user-data-dir={work / ("edge-" + case)}',
           '--dump-dom', report.as_uri() + '#' + CASES[case]]
    result = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    error = re.search(r'data-overview-bounds-error="([^"]*)"', result.stdout)
    if error:
        return unescape(error[1])
    if result.returncode or 'data-overview-bounds-result="pass"' not in result.stdout:
        return f'Edge did not report a result (exit {result.returncode}): {result.stderr[-1000:]}'
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    parser.add_argument('--case', choices=CASES, action='append')
    args = parser.parse_args()
    browser = args.browser or find_browser()
    failures = 0
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_overview_bounds_', dir=target, ignore_cleanup_errors=True) as temp:
        for case in args.case or CASES:
            error = run(browser, Path(temp), case)
            if error:
                print(f'p1_overview_bounds {case}: FAIL: {error}')
                failures += 1
            else:
                print(f'p1_overview_bounds {case}: PASS')
    if failures:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
