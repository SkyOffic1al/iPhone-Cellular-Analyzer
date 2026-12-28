"""Exercise the standalone state timeline with real Edge mouse and keyboard input.

Usage: python -B tests/p1_state_timeline.py [--browser PATH]
Requires websocket-client for the local DevTools connection. Uses synthetic data only.
"""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.request import urlopen

from p0_metrics import ROOT, find_browser
from report_assets import page


T = 1_700_000_000_000


def fixture():
    # SIM 1's second transition ends in LTE; its third starts from WCDMA.
    # SIM 2 has a separate band that spans this discontinuity.
    changes = [(5317, 'LTE', 'WCDMA', 2), (8123, 'LTE', 'NR', 1),
               (28287, 'NR', 'LTE', 1), (43873, 'WCDMA', 'LTE', 2),
               (45111, 'WCDMA', 'NR', 1), (55291, 'NR', 'LTE', 1)]
    return {
        'info': {'capture': T + 64000, '时区偏移分钟': 0},
        'signal': [[T, 1, 'NR', -102, 4, -11, None]] + [
            [T + 18000 + 10 * i, 1, 'NR', -108 + i, 4, -11, None] for i in range(16)
        ] + [[T + offset, 1, 'NR', -101, 4, -11, None] for offset in [36667, 64000]],
        'changes': [[T + offset, before, after, sim] for offset, before, after, sim in changes],
        'event': [[T + offset, category, rat, text, source] for offset, category, rat, text, source in [
            (9117, '链路评分变化', '', '20 → 70', 'symptomsd netepochs iftype 5'),
            (12351, '信号等级变化', 'NR', '1 → 4', 'sig.nr.1'),
            (15077, '双工模式', 'LTE', 'FDD', '5wi.sd.1'),
            (16017, '语音注册', 'NR', 'VoNR', 'call.1'),
            (16017, 'IMS 注册快照', 'NR', 'Registered Voice', '5wi.ctr.1'),
            (21347, '信号等级变化', 'NR', '4 → 2', 'sig.nr.1'),
            (23029, '链路评分变化', '', '70 → 40', 'symptomsd netepochs iftype 5'),
            (24849, '信号等级变化', 'NR', '2 → 5', 'sig.nr.1'),
            (33457, '链路评分变化', '', '40 → 60', 'symptomsd netepochs iftype 5'),
            (47019, '语音注册', 'LTE', 'VoLTE', 'call.1'),
            (47019, 'IMS 注册快照', 'LTE', 'NotRegistered Voice', '5wi.ctr.1'),
            (49061, '双工模式', 'NR', 'TDD', '5wi.sd.1'),
        ]] + [[T + offset, '制式切换', after, f'{before} → {after}', f'sig.{sim}']
              for offset, before, after, sim in changes],
        'failures': [[T + 19399, 1, '路径受限', '受限', 'NWPath', None],
                     [T + 48003, 1, '连接超时', '超时', 'NWConnection', None]],
    }


CHECKS = r"""
const p1 = (() => {
 const check = (ok, message) => { if (!ok) throw Error(message) };
 const time = offset => T + offset;
 const row = key => view.rows.find(r => r.key === key);
 const text = selector => document.querySelector(selector)?.textContent.trim() ?? '';
 const selected = () => $('selectedItem').textContent;
 const readoutSelector = key => `.insList button[data-key="${key}"] b`;
 const readout = key => text(readoutSelector(key));
 const settle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
 function span(key, start) {
  const mark = row(key).marks.find(m => m.stateSpan?.start === time(start));
  check(mark, `${key}: no visible span beginning at ${clock(time(start))}`);
  return mark;
 }
 function point(key, at, original) {
  const mark = row(key).marks.find(m => m.record?.t === time(at) &&
   (!original || m.record.r.includes(original)) && !m.stateSpan);
  check(mark, `${key}: no visible original point at ${clock(time(at))} (${original ?? ''})`);
  return mark;
 }
 const middle = mark => (mark.y1 + mark.y2) / 2;
 async function location(el, xy, positions = ['center', 'end', 'nearest']) {
  check(el, 'control is missing');
  const describe = target => target ? `${target.tagName}#${target.id}.${target.getAttribute('class') ?? ''}` : '(none)';
  const attempts = [];
  // The sticky header and timeline toolbar can cover a target at some scroll positions.
  for (const block of positions) {
   el.scrollIntoView({block, inline:'nearest', behavior:'instant'});
   await settle();
   const box = el.getBoundingClientRect();
   const [dx, dy] = xy ?? [box.width / 2, box.height / 2];
   const x = box.left + dx, y = box.top + dy;
   const top = document.elementFromPoint(x, y);
   if (el.contains(top)) return [x, y];
   attempts.push(`${block}: ${x.toFixed(1)},${y.toFixed(1)} hit ${describe(top)}`);
  }
  throw Error(`target ${describe(el)} is obscured in ${innerWidth}×${innerHeight}: ${attempts.join('; ')}`);
 }
 function plot(key, at, mark) {
  return location(row(key).plot, [view.x(time(at)), middle(mark)]);
 }
 function control(selector, block) { return location(document.querySelector(selector), undefined, block ? [block] : undefined) }
 // Derive the expected time from the real browser event, without using Chart.point/from.
 let pointer;
 for (const type of ['pointermove', 'pointerup']) document.addEventListener(type, e => {
  const plot = e.target.closest('.plot');
  if (!plot) return;
  const width = view.ticks.getBoundingClientRect().width;
  const fraction = (e.clientX - plot.getBoundingClientRect().left) / width;
  pointer = {x:e.clientX, t:Math.round(view.a + fraction * (view.b - view.a)), trusted:e.isTrusted};
 }, true);
 function cursor(t, pointerRounding = false) {
  check(!$('timeTag').hidden && !view.line.hidden, 'synchronous guide and time tag visible');
  const times = pointerRounding ? [t-1, t, t+1] : [t];
  check(times.some(at => text('#readClock') === clock(at) && text('#timeTag') === stampShort(at)),
   `synchronous time must be ${clock(t)}, got ${text('#readClock')} / ${text('#timeTag')}`);
 }
 function segment(key, start, end, label) {
  check(pointer?.trusted && time(start) < pointer.t && pointer.t < time(end), 'trusted pointer inside span');
  cursor(pointer.t, true);
  check(Math.abs(view.line.getBoundingClientRect().left - pointer.x) <= 1.5, 'guide is at the pointer x');
  check(text('#selectedItem strong').includes(label) && readout(key).includes(label),
   `selected and synchronized lane show ${label}: ${selected()} / ${readout(key)}`);
 }
 function bounds(start, end) {
  const value = selected();
  const delta = end - start;
  const lengths = [`${delta} ms`, `${delta.toLocaleString('zh-CN')} ms`, `${delta / 1000} 秒`];
  check([start, end].every(offset => value.includes(stampShort(time(offset)))) &&
    value.includes('通知间隔') && lengths.some(length => value.includes(length)),
    `original millisecond endpoints and notice interval: ${value}`);
 }
 function details(at, value) {
  check(dlg.open && text('#dialog .detailHero span') === clock(time(at)) &&
   text('#dialog').includes(value) && dlg.querySelector('.facts') &&
   text('#dialog [role="status"]').includes('当前选区外'),
   `wrong original detail: ${text('#dialog .detailHero')} / ${text('#dialog .facts')}`);
 }
 function blank(key) {
  check(readout(key) === '—' && !document.querySelector(`${readoutSelector(key)} [data-state-readout]`),
   `${key} must have no state readout: ${readout(key)}`);
 }
 function gap(key, at) {
  check(pointer?.trusted && Math.abs(pointer.t - time(at)) <= Math.ceil(view.w / view.px),
   `trusted pointer at gap near ${clock(time(at))}, got ${pointer && clock(pointer.t)}`);
  cursor(pointer.t, true);
  blank(key);
  check(!$('selectedItem').querySelector('strong'), `gap at ${clock(pointer.t)} must not select evidence: ${selected()}`);
 }
 function subscription(sim, value) {
  const choice = document.querySelector('#selectedItem [data-state-selection]');
  const readings = [...document.querySelectorAll(`${readoutSelector('changes')} [data-state-readout]`)];
  check(choice?.textContent.includes(`SIM ${sim}`) && readings.length === 1 &&
   readings[0].dataset.stateReadout === choice.dataset.stateSelection && readings[0].textContent === value,
   `only SIM ${sim} may provide ${value}: ${selected()} / ${readout('changes')}`);
 }

 function pixel(r, x, y) {
  const cv = r.cv;
  return Array.from(cv.getContext('2d').getImageData(
   Math.floor(x * cv.width / cv.clientWidth), Math.floor(y * cv.height / cv.clientHeight), 1, 1).data);
 }
 function paint(key, at, mark) {
  const r = row(key), x = view.x(time(at)), y = middle(mark);
  const samples = [-3,-2,-1,0,1,2,3].map(dx => pixel(r, x + dx, y));
  // Use the most common pixel to avoid an occasional grid line at the sampled time.
  return samples.find(sample => samples.filter(other => String(other) === String(sample)).length >= 4) ?? samples[3];
 }
 function drawings() {
  const band = span('changes', 8123), node = point('changes', 8123);
  const inside = paint('changes', 18673, band), blank = paint('changes', 36667, band);
  const nodeAlpha = pixel(row('changes'), view.x(time(8123)), middle(node))[3];
  check(String(inside) !== String(blank) && inside[3] > 0 && inside[3] < nodeAlpha,
   `band is painted as a light fill; unsupported gap stays blank (${inside} / ${blank}; node alpha ${nodeAlpha})`);
  for (const [start, next, at, later, before] of [[9117,23029,17781,27651,6127], [12351,21347,18691,23721,6127]]) {
   const first = span('link', start), second = span('link', next);
   check(first.stateLane.kind === 'step' && first.stateLane.id === second.stateLane.id &&
     Math.abs(middle(first) - middle(second)) > 4, 'numeric state has distinct riser levels');
   check(first.x2 === second.x1 && first.y1 === first.y2 && second.y1 === second.y2,
    'consecutive step runs meet at the original time, with horizontal plateaus');
   check(String(paint('link', at, first)) !== String(paint('link', before, first)) &&
     String(paint('link', later, second)) !== String(paint('link', before, second)), 'both plateaus are painted');
   const y = (middle(first) + middle(second)) / 2;
   const r = row('link');
   check(String(pixel(r, second.x1, y)) !== String(pixel(r, second.x1 + 5, y)),
    'the connector is vertical at the original change, with no diagonal across the plateau');
  }
  const voice = point('voice', 16017, 'VoNR'), ims = point('voice', 16017, 'Registered Voice');
  check(Math.abs(middle(voice) - middle(ims)) > 8, 'same-time voice and IMS are on separate visible rows');
  for (const [key, samples] of [['voice', [voice, ims]], ['duplex', [point('duplex', 15077, 'FDD')]],
    ['failures', [point('failures', 19399, '路径受限')]]]) {
   const r = row(key);
   check(r.marks.every(m => !m.stateSpan && m.record && m.x2 - m.x1 <= 10), `${key}: only isolated point geometry`);
   for (const mark of samples) {
    const ink = pixel(r, view.x(mark.record.t), middle(mark));
    check(ink[3] > 0 && String(ink) !== String(paint(key, 37057, mark)),
     `${key}: point painted, with clear space between notices`);
   }
  }
 }
 function grouping() {
  const keys = ['changes','link','voice','duplex','failures'];
  const drawing = () => JSON.stringify(keys.map(key => row(key).marks.map(m =>
   [m.x1,m.x2,m.y1,m.y2,m.record?.r,m.stateSpan?.start,m.stateSpan?.end])));
  const before = drawing(), evidence = JSON.stringify(raw), nav = view.nav.marks;
  const control = $('pointGroup');
  for (const mode of ['1000', '-1', '0']) {
   control.value = mode;
   control.dispatchEvent(new Event('change', {bubbles:true}));
   if (mode !== '0') check(row('rs').marks.some(m => m.group) === (mode === '1000'), 'signal grouping still works');
   check(drawing() === before && JSON.stringify(raw) === evidence && view.nav.marks === nav,
    'changing measurement grouping leaves state, event, overview and raw evidence unchanged');
  }
 }
 function clipped() {
  const mark = span('changes', 8123);
  check(time(8123) < view.a && view.b < time(28287) && view.w < 10000, 'drag zoomed inside the original band');
  check(Math.abs(mark.x1) < 1 && Math.abs(mark.x2 - view.px) < 1, 'band geometry is clipped to both plot edges');
  check(mark.stateSpan.start === time(8123) && mark.stateSpan.end === time(28287), 'clipping keeps original bounds');
 }
 function clear() {
   check($('unlock').hidden && view.line.hidden && text('#readClock') === '等待定位' && !$('selectedItem').querySelector('strong'),
    'released state clears the guide, readout, and selection');
  check(!document.querySelector('#chart [data-state-selection], #chart [data-state-readout]'), 'released state leaves no stale readings');
 }
 return {check,time,selected,settle,span,point,plot,control,cursor,segment,bounds,details,gap,blank,subscription,
   paint,drawings,grouping,clipped,clear};
})();
"""


class Browser:
    def __init__(self, socket):
        self.socket = socket
        self.sequence = 0

    def call(self, method, **params):
        self.sequence += 1
        self.socket.send(json.dumps({'id': self.sequence, 'method': method, 'params': params}))
        while True:
            reply = json.loads(self.socket.recv())
            if reply.get('id') == self.sequence:
                if 'error' in reply:
                    raise AssertionError(f'{method}: {reply["error"]}')
                return reply['result']

    def js(self, expression):
        result = self.call('Runtime.evaluate', expression=expression, returnByValue=True, awaitPromise=True)
        if error := result.get('exceptionDetails'):
            raise AssertionError(error.get('exception', {}).get('description', error['text']))
        return result['result'].get('value')

    def mouse(self, kind, xy, *, held=False, modifiers=0, count=1):
        buttons = int(held or kind == 'mousePressed')
        self.call('Input.dispatchMouseEvent', type=kind, x=xy[0], y=xy[1], buttons=buttons,
                  button='none' if kind == 'mouseMoved' and not held else 'left',
                  modifiers=modifiers, clickCount=count)

    def click_at(self, xy, count=1):
        self.mouse('mousePressed', xy, count=count)
        self.mouse('mouseReleased', xy, count=count)

    def hover(self, xy):
        self.mouse('mouseMoved', xy)
        self.js('p1.settle()')

    def click(self, selector, *, block=None):
        self.click_at(self.js(f'p1.control({json.dumps(selector)}, {json.dumps(block)})'))

    def key(self, key, code):
        for kind in ['rawKeyDown', 'keyUp']:
            self.call('Input.dispatchKeyEvent', type=kind, key=key, code=key, windowsVirtualKeyCode=code)


def verify(browser):
    js = browser.js
    js("switchKeys(['rs','changes','link','voice','duplex','failures']); p1.settle()")
    browser.click('#chart .allBtn')
    js("p1.drawings(); p1.grouping()")

    band = "p1.span('changes',8123)"
    xy = js(f"p1.plot('changes',18673,{band})")
    browser.hover(xy)
    js("p1.segment('changes',8123,28287,'NR'); p1.bounds(8123,28287)")
    browser.click_at(xy)
    js("p1.segment('changes',8123,28287,'NR'); p1.check(!$('unlock').hidden, 'click pins the band')")

    browser.key('ArrowRight', 39)
    js("p1.cursor(p1.time(28287)); p1.check(p1.selected().includes('NR → LTE'), 'right arrow selects the next original node')")
    browser.key('ArrowLeft', 37)
    js("p1.cursor(p1.time(8123)); p1.check(p1.selected().includes('LTE → NR'), 'left arrow returns to the first original node')")
    browser.click('#unlock')
    js('p1.clear()')

    for sim, at, value in [(1, 8123, 'NR'), (2, 5317, 'WCDMA')]:
        browser.click_at(js(f"p1.plot('changes',18673,p1.span('changes',{at}))"))
        js(f"p1.subscription({sim},'{value}')")
    browser.click('#unlock')

    # A glyph at the shared edge must resolve to the point, not the preceding band.
    browser.click_at(js("p1.plot('changes',28287,p1.point('changes',28287))"))
    js("p1.cursor(p1.time(28287)); p1.check(p1.selected().includes('NR → LTE'), 'end glyph selects the exact transition')")
    browser.key('Escape', 27)
    js('p1.clear()')
    for offset in [3199, 36667, 59471]:
        browser.hover(js(f"p1.plot('changes',{offset},{band})"))
        js(f"p1.gap('changes',{offset})")

    # A same-time SIM 1 measurement must not borrow the active SIM 2 band.
    browser.click_at(js("p1.plot('rs',36667,p1.point('rs',36667))"))
    js("p1.cursor(p1.time(36667)); p1.blank('changes')")
    browser.click('#unlock')
    browser.click_at(js(f"p1.plot('changes',36667,{band})"))
    js("p1.gap('changes',36667)")
    browser.click('#theme')
    js("p1.gap('changes',36667)")
    for visible in [False, True]:
        browser.click('#chart .rail .title button.plain')
        browser.click('#dialog label:has(input[value="changes"])')
        browser.click('#apply')
        js(f"p1.check(!!$('lane-changes') === {json.dumps(visible)}, 'track visibility changed')")
    js("p1.gap('changes',36667)")
    browser.click('#unlock')

    for at, start, end, value in [(17781, 9117, 23029, '70'), (18691, 12351, 21347, '4')]:
        browser.click_at(js(f"p1.plot('link',{at},p1.span('link',{start}))"))
        js(f"p1.segment('link',{start},{end},'{value}'); p1.bounds({start},{end})")
        browser.click('#unlock')

    for key, at, value in [('voice', 16017, 'VoNR'), ('voice', 16017, 'Registered Voice'),
                           ('duplex', 15077, 'FDD'), ('failures', 19399, '路径受限')]:
        label = json.dumps(value)
        browser.click_at(js(f"p1.plot('{key}',{at},p1.point('{key}',{at},{label}))"))
        js(f"p1.cursor(p1.time({at})); p1.check(p1.selected().includes({label}), 'point selects its own original record')")
        browser.click('#unlock')

    start, end = [js(f"p1.plot('changes',{offset},{band})") for offset in [14317, 21983]]
    browser.mouse('mousePressed', start, modifiers=8)
    browser.mouse('mouseMoved', end, held=True, modifiers=8)
    browser.mouse('mouseReleased', end, modifiers=8)
    js('p1.clipped()')
    browser.click_at(js(f"p1.plot('changes',18673,{band})"))
    js("p1.segment('changes',8123,28287,'NR'); p1.bounds(8123,28287)")
    for side, at, value in [('start', 8123, 'LTE → NR'), ('end', 28287, 'NR → LTE')]:
        browser.click(f'#selectedItem [data-state-endpoint="{side}"]')
        js(f'p1.details({at},{json.dumps(value)})')
        browser.click('#dialog button[aria-label="关闭"]')
        js("p1.clipped(); p1.segment('changes',8123,28287,'NR')")
    browser.click('#chart button[aria-label="默认范围"]')
    js("p1.clear(); p1.check(view.a === T && view.b === T+64000, 'reset returns to the whole fixture range')")

    browser.call('Emulation.setDeviceMetricsOverride', mobile=False, width=420, height=400, deviceScaleFactor=1)
    js('p1.settle()')
    js("p1.check(innerWidth === 420 && innerHeight === 400 && $('chart').scrollWidth <= $('chart').clientWidth + 1, 'short, narrow chart stays within its card')")
    panel_visible = "!!document.querySelector('.inspector').getClientRects().length"
    if not js(panel_visible):
        browser.click('#panelBtn')
    js(f"p1.check({panel_visible}, 'readout panel is expanded at 420×400')")
    browser.click_at(js(f"p1.plot('changes',18673,{band})"))
    js("p1.segment('changes',8123,28287,'NR'); p1.bounds(8123,28287)")
    old_color = js(f"p1.paint('changes',18673,{band})")
    browser.click('#theme')
    js("p1.settle()")
    if js(f"p1.paint('changes',18673,{band})") == old_color:
        raise AssertionError('theme redraw did not recolor the band')
    js("p1.segment('changes',8123,28287,'NR'); p1.bounds(8123,28287)")
    # Scrolling directly to the open inspector's unlock must clear the sticky header and rail.
    browser.click('#unlock', block='start')
    js('p1.clear()')

    # The blanks immediately outside a span still lie within the old nearest-record window.
    for offset in [6127, 30121, 56621]:
        browser.hover(js(f"p1.plot('changes',{offset},{band})"))
        js(f"p1.gap('changes',{offset})")

    browser.click_at(js(f"p1.plot('changes',18673,{band})"))
    browser.click('#panelBtn')
    js(f"p1.check(!({panel_visible}) && !$('focusTime').disabled, 'collapsed panel keeps the toolbar unlock available')")
    browser.click('#focusTime')
    js('p1.clear()')


def debug_target(process, profile):
    deadline = time.monotonic() + 15
    while process.poll() is None and time.monotonic() < deadline:
        try:
            port = int((profile / 'DevToolsActivePort').read_text().splitlines()[0])
            with urlopen(f'http://127.0.0.1:{port}/json/list', timeout=1) as response:
                for target in json.load(response):
                    if target.get('type') == 'page' and target.get('url', '').startswith('file:'):
                        return target['webSocketDebuggerUrl']
        except (OSError, ValueError, IndexError):
            pass
        time.sleep(0.1)
    raise RuntimeError('Edge did not publish the local report debug target')


def ready(browser):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        status = browser.js("document.documentElement?.dataset.testError || (document.readyState === 'complete' && typeof p1)")
        if status == 'object':
            browser.js('p1.settle()')
            return
        if status and status != 'undefined':
            raise AssertionError(status)
        time.sleep(0.05)
    raise RuntimeError('Report failed to finish loading')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', help='Edge or Chromium executable')
    args = parser.parse_args()
    try:
        from websocket import create_connection
    except ImportError as error:
        raise SystemExit('Install websocket-client to send local Edge input (python -m pip install websocket-client).') from error

    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_state_timeline_', dir=target, ignore_cleanup_errors=True) as temp:
        work = Path(temp)
        profile = work / 'profile'
        report = work / 'report.html'
        errors = "<script>addEventListener('error', e => document.documentElement.dataset.testError = e.error?.stack || e.message);</script>"
        html = page(fixture()).replace('</head>', errors + '</head>', 1)
        html = html.replace('</body>', f'<script>const T = {T};\n{CHECKS}</script></body>', 1)
        report.write_text(html, encoding='utf-8')
        with subprocess.Popen([
            args.browser or find_browser(), '--headless=new', '--disable-gpu', '--disable-background-networking',
            '--disable-component-update', '--host-resolver-rules=MAP * ~NOTFOUND', '--no-first-run',
            '--no-default-browser-check', '--remote-debugging-port=0', '--window-size=1360,980',
            f'--user-data-dir={profile}', report.as_uri() + '#wireless',
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
            try:
                socket = create_connection(debug_target(process, profile), timeout=10, suppress_origin=True)
                try:
                    browser = Browser(socket)
                    ready(browser)
                    verify(browser)
                finally:
                    socket.close()
            finally:
                if process.poll() is None:
                    process.terminate()
    print('p1_state_timeline: PASS')


if __name__ == '__main__':
    main()
