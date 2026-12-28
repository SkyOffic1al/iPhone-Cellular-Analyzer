"""Offline Edge association checks: python -B tests/p1_association.py [--browser PATH].

The synthetic report uses the live web assets. Legacy payloads from dist/*.html
(or explicit --report paths) are read into disposable pages under target/.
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


def fixture():
    t = BASE

    def snapshot(dt, sim, name, rat="NR", band=78, channel=626666, legacy=False):
        row = [t + int(dt), sim, name, rat, band, channel, None, None, None, "001-01", None, None]
        return row if legacy else row + [t + dt, "kBaseband", None]

    def signal(dt, sim, rat, power, snr):
        return [t + dt, sim, rat, power, snr, -10, None]

    def switch(dt, before, after, category):
        return [t + dt, "制式切换", after, f"{before} → {after}", category]

    def reg(dt, sim, code, precise=True):
        row = [t + int(dt), sim, code, "5G", None, "已校时"]
        return row + [t + dt] if precise else row

    def so(dt, sim, code, mode, flags, precise=True):
        row = [t + int(dt), sim, "0x0", code, mode, flags, "true"]
        return row + [t + dt] if precise else row

    return {
        "info": {"capture": t + 1_900_000, "时区偏移分钟": 0, "dataSim": 2},
        "signal": [signal(9999, 1, "NR", -92, 3), signal(10000, 1, "NR", -91, None),
                   signal(10000, 2, "NR", -70, 18), signal(10000, 1, "LTE", -85, 9),
                   signal(10000, None, "NR", -66, 8), signal(20000, 1, "NR", -93, 4),
                   signal(40000, 1, "NR", -97, 1), signal(50000, 1, "NR", -98, 1)],
        "extraSignal": [[t + 10000, -61, -8, 11]],
        "speed": [[t + 9000, 2, 100, 0, 1, 0]],
        "nrhist": [[t + 1851000, 816707, 1851000, 10, *([0] * 11)]],
        "snap": [snapshot(9900, 1, "XLte", "LTE", 5, 2450), snapshot(10000, 2, "XOther"),
                 snapshot(10000, None, "XUnknown"), snapshot(12000, 1, "XNear"),
                 snapshot(20000, 1, "XConflict"), snapshot(20000.5, 1, "XConflict", "LTE", 5, 2450),
                 snapshot(20100, 1, "XFarther"),
                 snapshot(29900, 1, "XSwitchLTE", "LTE", 5, 2450), snapshot(30100, 1, "XSwitchNR"),
                 snapshot(30100.25, 1, "XSwitchNR"), snapshot(30000, 2, "XSwitch2"),
                 snapshot(39000, 1, "XTieLeft"), snapshot(41000, 1, "XTieRight"),
                 snapshot(50000, 1, None), snapshot(50500, 1, "XAfterIncomplete"),
                 snapshot(84000, 1, "XMissingBand", band=None),
                 snapshot(150000, 2, "XLeftEdge"), snapshot(150000.25, 1, "XInside"),
                 snapshot(449990, 2, "XOtherRat", "LTE", 5, 2450),
                 snapshot(449999.5, 1, "XBand", band=77), snapshot(450000.25, 2, "XFuture"),
                 snapshot(700000, 2, "XSim2"), snapshot(799000, 1, "XSim1"),
                 snapshot(1100000, None, "XNoSim"), snapshot(1149000, 1, "XKnown"),
                 snapshot(1499999, 1, "XReuse"), snapshot(1499999.5, 1, "XReuse", band=77),
                 snapshot(1849999.75, 2, "XUnknownRat", "WCDMA", 5, 2450),
                 snapshot(1850000, 1, "XLegacy", legacy=True)],
        "changes": [[t + 30000, "LTE", "NR", 1], [t + 30000, "LTE", "NR", 2],
                    [t + 30000, "NR", "LTE", 1], [t + 30200, "LTE", "NR", 1],
                    [t + 30200, "LTE", "NR", 1], [t + 30300, "LTE", "NR", None],
                    [t + 34000, "LTE", "NR", 2], [t + 34000, "LTE", "NR", None],
                    [t + 34200, "LTE", "NR", 2],
                    [t + 34400, "LTE", "NR", None], [t + 34400, "LTE", "NR", 2]],
        "event": [switch(30000, "LTE", "NR", "sig.1"), switch(30000, "LTE", "NR", "sig.2"),
                  switch(30000, "NR", "LTE", "sig.1"), switch(30000, "LTE", "NR", "sig.nr.1"),
                  switch(30200, "LTE", "NR", "sig.1"), switch(30200, "LTE", "NR", "sig.mav5.2.1"),
                  switch(30300, "LTE", "NR", "sig.1.2"),
                  [t + 30400, "IMS 注册快照", "NR", "AMBIGUOUS IMS", "5wi.ctr.2.1"],
                  [t + 30400, "语音注册", "NR", "VoNR", "call.1"],
                  [t + 30400, "小区注册快照", "NR", "C10", "untrusted.1"],
                  switch(30400, "LTE", "NR", "sig.2"),
                  switch(34000, "LTE", "NR", "sig.1.2"), switch(34000, "LTE", "NR", "sig.2"),
                  switch(34200, "LTE", "NR", "sig.1.2"),
                  switch(34400, "LTE", "NR", "sig.1.2"), switch(34400, "LTE", "NR", "sig.2.3"),
                  [t + 100000, "双工模式", "NR", "TDD", "5wi.sd.1"],
                  [t + 100001, "双工模式", "LTE", "TDD", "5wi.sd.2"],
                  [t + 100002, "双工模式", "LTE", "TDD", "5wi.sd.2.1"],
                  [t + 100005, "双工模式", "LTE", "FDD", "5wi.sd.1"],
                  [t + 109990, "双工模式", "NR", "TDD", "5wi.sd.1"],
                  [t + 110010, "双工模式", "NR", "TDD", "5wi.sd.1"],
                  [t + 170000, "互联网数据状态", "NR", "same", "cm.mdl.1"],
                  [t + 170000, "互联网数据状态", "NR", "same", "cm.mdl.2"],
                  [t + 170001, "互联网数据状态", "NR", "same", "cm.mdl.1"],
                  [t + 215001, "双工模式", "NR", "TDD", "5wi.sd.1"],
                  [t + 215001, "双工模式", "NR", "FDD", "5wi.sd.1"]],
        "reg": [reg(100000, 1, 1, precise=False), reg(110000.5, 1, 38), reg(120000, None, 38),
                reg(130001, 1, 38), reg(140001, 2, 1), reg(140001, 2, 1),
                 reg(145000, 1, 38), reg(81000.5, 1, 36), reg(215000.75, 1, 36)],
        "so": [so(99900, 1, 1, "kLTE", "SIM1 LTE", precise=False), so(99999, 2, 1, "kLTE", "SIM2 LTE"),
               so(100000, 1, 38, "kNR", "wrong code"), so(109000.5, 1, 38, "kNR", "SIM1 NR"),
               so(110000.25, 1, 36, "kNR", "wrong NR code"), so(110000.75, 1, 38, "kNR", "future"),
               so(119999, None, 38, "kNR", "unknown"),
               so(130000, 1, 38, "kNR", "first"), so(130000, 1, 38, "kNR", "second"),
               so(140000, 2, 1, "kLTE", "contested"), so(144999, 1, 38, "kLTE", "wrong mode"),
               so(80000.25, 1, 36, "kNR", "just outside"),
               so(215000.25, 1, 36, "kNR", "earlier"), so(215000.5, 1, 36, "kNR", "precise nearest")][::-1],
        "pcc": [[t + 155000, "NR5G", None, None, 100, 10], [t + 155000, "LTE", 50, 5, 200, 20],
                [t + 165000, "LTE", 50, 5, 200, 20], [t + 160000, "NR5G", None, None, 100, 10],
                [t + 225000.25, "LTE", 50, 5, 200, 20], [t + 228000.25, "LTE", 50, 5, 200, 20]],
        "batches": [[t + 228005.5, 2, 1, "不同"], [t + 165006, 9, 0, "—"], [t + 160005, 7, 2, "相同"],
                    [t + 225005.25, 3, 0, "—"], [t + 155001, 2, 1, "不同"]],
        "carrier": [[t + dt, 816705, "NR", 78, 626666, 100, 7]
                    for dt in (450000, 800000, 1150000, 1500000, 1850000)],
    }


CHECKS = r"""
const assert = (condition, label) => { if (!condition) throw Error(label); };
const equal = (actual, expected, label) => assert(JSON.stringify(actual)===JSON.stringify(expected), `${label}: ${JSON.stringify(actual)}`);
const time = dt => BASE+dt;
const lane = key => view.rows.find(r=>r.key===key);
const read = key => lane(key).b.textContent;
const pin = (key, r) => view.pin(r[0],tracks[key].byRow.get(r));
const part = k => document.querySelector(`[data-ins-part="${k}"]`);
function range(a,b){view.release();view.set([time(a),time(b)]);renderStats()}

function inspector(){
  switchKeys(['rs','rq','sn','rssi','band','cell','rx','extraSignal','changes','voice','reg','sig','duplex']);
  range(8000,22000);
  const radio = rows('radio');
  view.pin(time(10000),null);
  assert(read('rs')==='—' && /4 条同(?:等|样)接近/.test(lane('rs').note.textContent), 'same-time unscoped SIM/RAT candidates stay distinct');
  pin('rs',radio[1]);
  equal(['rs','rq','sn','rssi','cell','extraSignal','rx'].map(read),['-91 dBm','-10 dB','—','—','XNear','—','1 Mbps'],'SIM/RAT evidence before distance, own row not filled, independent interface time');
  assert(lane('cell').active.r[13]===1 && lane('cell').note.textContent.includes('+2,000 ms'), 'exact +2 s accepted with signed offset');
  pin('rs',radio[0]);
  equal(read('cell'),'—','+2,001 ms rejected');
  pin('rs',radio[2]);
  equal([read('rs'),read('cell')],['-70 dBm','XOther'],'second SIM reads its own signal and snapshot');
  pin('rs',radio[3]);
  equal([read('rs'),read('cell')],['-85 dBm','XLte'],'same SIM but different RAT has a separate reading');
  pin('rs',radio[4]);
  equal([read('rs'),read('cell')],['-66 dBm','—'],'unknown primary row is still inspectable without cross-SIM linkage');
  pin('extraSignal',rows('extraSignal')[0]);
  equal([read('extraSignal'),read('rs'),read('cell')],['-61 dBm','—','—'],'isolated supplemental NR never populates main signal or cell');
  pin('rs',radio[5]);
  assert(read('cell')==='—' && lane('cell').note.textContent.includes('批次有冲突'), 'nearest conflicting batch blocks farther plausible snapshot');
  const conflict = rows('snap').find(r=>r[1]==='XConflict');
  pin('cell',conflict);
  equal([read('cell'),read('rs')],['XConflict','—'],'direct lock can inspect a conflicting row without relating it to signal');
  range(38000,42000);
  pin('rs',radio[6]);
  assert(read('cell')==='—' && /2 条同(?:等|样)接近/.test(lane('cell').note.textContent),'equal-distance different cells are never tie-broken by input order');
}

function events(){
  const matched = () => part('events').querySelector('p').textContent;
  range(28500,32000);
  equal(matched().match(/\d+ \/ \d+|\d+%/g),['7 / 7','100%','7 / 11'], 'exact switch mirrors collapse once, independent simultaneous and ambiguous events are retained');
  const links = [...part('events').querySelectorAll('tbody tr')].map(r=>[...r.cells].map(td=>td.textContent.trim()));
  equal(links.filter(r=>r[2]==='SIM 2').map(r=>r[3]),['n78 / XSwitch2','n78 / XSwitch2'],'same-time SIM 2 switch and orphan switch stay on SIM 2');
  assert(links.some(r=>r[3]==='B5 / XSwitchLTE') && links.filter(r=>r[3]==='n78 / XSwitchNR').length===4,'switch target RAT and same-combination repeats');
  const select = part('events').closest('#insights').querySelector('[data-ins-select="sim"]');
  select.value='2';select.dispatchEvent(new Event('change',{bubbles:true}));
  equal(matched().match(/\d+ \/ \d+|\d+%/g),['2 / 2','100%','2 / 2'],'SIM filter excludes all unresolved and other SIM notices');
  equal([...part('events').querySelectorAll('tbody tr')].map(r=>r.cells[2].textContent),['SIM 2','SIM 2'],'filtered matches retain only the two original SIM 2 notices');
  select.value='';select.dispatchEvent(new Event('change',{bubbles:true}));
  eventView(0);
  let reference = $('mobility').querySelector('tbody').textContent;
  assert(reference.includes('XSwitchLTE') && reference.includes('XSwitchNR') && !reference.includes('XSwitch2'),'switch shows both RATs on its own SIM');
  assert(reference.includes('订阅未标 · 仅时间对照 · AMBIGUOUS IMS'),'multi-suffix IMS stays separate time context');
  eventView(3);
  reference = $('mobility').querySelector('tbody').textContent;
  assert(!reference.includes('SIM ') && !$('eventWhich').selectedOptions[0].textContent.includes('SIM 1'),'ambiguous mirror cannot label a switch anchor or annex other SIMs');
  equal(rows('event').filter(r=>r[1]==='互联网数据状态').length,2,'repeated state is tracked independently per source');
  equal(rows('changes').length,raw.changes.length,'diagnostic de-duplication retains the raw switch table');
  const notices = rows('changes').slice(5);
  equal(notices.map(switchSubscription),[null,2,null,null,null,null],'new null, verified SIM, legacy suffix, and mixed generations stay distinct');
  equal(notices.map(r=>mirroredSwitchRows.has(r)),[true,false,true,true,true,true],'new and old representations collapse once, including simultaneous mixed-format mirrors');
  focusEvent(8);
  assert(view.target?.r===notices[3] && $('eventWhich').selectedOptions[0].textContent.includes('订阅未标') &&
    !$('selectedItem').textContent.includes('SIM 2'),'event navigation never displays the legacy suffix as an assigned SIM');
  range(18500,22000);
  assert(part('cells').textContent.includes('歧义 1') && !rows('hops').some(r=>r[1]==='XConflict'||r[2]==='XConflict'||r[1]==='XNear'&&r[2]==='XFarther'),'cell join and transitions do not bridge a conflicting batch');
  range(38000,52000);
  assert(part('cells').textContent.includes('歧义 2'),'equidistant different cells and incomplete nearest snapshots block the cell join');
}

function bearerAndCarrier(){
  const registration = rows('registration');
  equal(registration[0].slice(5),['SIM1 LTE',100,'FDD',5],'legacy timestamp fallback and strict subscription, code and duplex RAT');
  equal(registration[1].slice(5),['SIM1 NR',1000,undefined,null],'exact backward 1 s inclusive, future SO rejected, duplex tie stays blank');
  for(const row of registration.slice(2,-1))equal(row.slice(5),[undefined,null,undefined,null],'unknown, contested, contradictory or sub-millisecond out-of-window registration stays blank');
  equal(registration.at(-1).slice(5),['precise nearest',0.25,undefined,null],'same display millisecond uses original fractional SO time while duplicate duplex ties stay blank');
  equal(rows('registration').map(r=>r[0]),raw.reg.map(r=>r[0]),'registration table keeps input order despite sorted time indexes');
  equal(rows('config').map(r=>[r[2],r[7]]),[[undefined,null],[undefined,null],[undefined,null],[7,5],[3,5],[undefined,null]],'competing PCC claims, inclusive 5 ms with fractions, and just outside window');
  equal(rows('config').map(r=>r[0]),raw.pcc.map(r=>r[0]),'PCC table keeps input order');
  equal(rows('carrier').map(r=>[r[7],r[9],r[10],r[12],r[13]]),[
    [2,626666,'仅窗内出现',1,-0.5], [2,null,'末条不确定 · 窗内出现',2,null],
    [2,null,'末条不确定 · 窗内出现',1,null], [2,null,'末条不确定 · 窗内出现',1,null],
    [1,626666,'末条一致',1,0],
  ],'precise open/closed carrier boundaries, band/channel identity, SIM ambiguity, conflicted batch, legacy exact end');
  range(98000,102000);
  pin('reg',registration[0]);
  assert(lane('sig').active?.r[5]==='SIM1 LTE' && lane('duplex').active?.r[3]==='FDD','timeline registration filters cross-source bearer and duplex by SIM and RAT');
  range(109000,111000);
  pin('reg',registration[1]);
  assert(lane('sig').active?.r[3]===38,'timeline time comparison also distinguishes two bearer codes on the same SIM/RAT');
}

function unknownSnapshot(){
  const unknown = rows('snap').find(r=>r[1]==='XUnknownRat');
  equal(unknown.slice(2,6),['WCDMA',null,2450,null],'unknown RAT retains original label and channel with no inferred band or frequency');
  assert(rows('snap').find(r=>r[1]==='XMissingBand')[3]===null,'a missing NR band is never rendered as nnull');
  const channel = channelId(null,2450);
  assert(new Map(layers.channel).get(channel)==='频段未知 · 2450','unknown band has its own drawable channel axis label');
  switchKeys([...current().keys,'channel']);
  range(1848000,1851000);
  pin('channel',unknown);
  assert(lane('channel').active?.r===unknown && read('band')==='—','timeline retains the unknown-RAT observation without fabricating a band');
}

function indexedPairs(){
  const count = 12000;
  const before = Array.from({length:count},(_,i)=>[time((count-i)*6),i%4,i]);
  const after = before.map(([t,key,id])=>[t+0.5,key,id]).reverse();
  // Count every matching clock access once during indexing, including large
  // unsorted packs; neither lookup nor rendering rewrites the input arrays.
  let stampReads = 0;
  const index = list => timeGroups(list,r=>r[1],r=>{stampReads++;return r[0]});
  const pairs = pairedNearest(index(before),index(after),0.5);
  assert(pairs.length===count && pairs.every(([a,b])=>a[2]===b[2]),'all large-pack matches are mutually unique and stay in their group');
  equal([stampReads,before[0][2],after[0][2]],[count*2,0,count-1],'group sorting does not reread or reorder raw records');
}

function legacy(){
  equal(rows('snap').length,raw.snap.length,'legacy snapshots retained');
  equal(rows('carrier').length,(raw.carrier||[]).length,'legacy periodic observations retained');
  equal(rows('changes').length,(raw.changes||[]).length,'legacy raw notifications retained');
  if(rows('changes').length){
    eventView(0);
    assert($('mobility').querySelector('tbody tr.zero'), 'legacy event can be aligned');
  }
  range(view.a-BASE,view.b-BASE);
  assert(part('cells') && part('events'),'legacy diagnosis renders using current assets');
}

try{
  if(MODE==='synthetic'){inspector();events();bearerAndCarrier();unknownSnapshot();indexedPairs()}else legacy();
  const original = JSON.parse($('report').textContent);
  for(const key of Object.keys(original).filter(k=>k!=='info')){
    assert(JSON.stringify(raw[key])===JSON.stringify(original[key]),`raw ${key} records unchanged`);
  }
  document.documentElement.dataset.association='pass';
}catch(error){document.documentElement.dataset.associationError=error.stack}
"""


def run(browser, work, data, mode):
    hook = "<script>window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.associationError=e?.stack||String(_);</script>"
    script = f'<script>const MODE={json.dumps(mode)},BASE={BASE};{CHECKS}</script>'
    html = (page(data)
            .replace('<script type="application/json"', hook + '<script type="application/json"', 1)
            .replace('</body>', script + '</body>', 1))
    report = work / f'{mode}.html'
    report.write_text(html, encoding='utf-8')
    completed = subprocess.run([
        browser, '--headless=new', '--disable-gpu', '--disable-background-networking',
        '--disable-component-update', '--host-resolver-rules=MAP * ~NOTFOUND',
        '--no-first-run', '--window-size=1280,920', '--virtual-time-budget=2000',
        f'--user-data-dir={work / ("edge-" + mode)}', '--dump-dom', report.as_uri() + '#wireless',
    ], capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    error = re.search(r'data-association-error="([^"]*)"', completed.stdout)
    if error or 'data-association="pass"' not in completed.stdout:
        raise SystemExit(f'{mode} failed: {unescape(error[1]) if error else completed.stderr[-2000:]}')
    print(f'p1_association {mode}: PASS')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    parser.add_argument('--report', type=Path, action='append')
    args = parser.parse_args()
    browser = args.browser or find_browser()
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_association_', dir=target, ignore_cleanup_errors=True) as directory:
        work = Path(directory)
        run(browser, work, fixture(), 'synthetic')
        for i, report in enumerate(args.report or sorted((ROOT / 'dist').glob('*.html')), 1):
            original = report.read_bytes()
            html = original.decode('utf-8-sig')
            data = json.loads(re.search(r'<script[^>]+id="report"[^>]*>(.*?)</script>', html, re.S)[1])
            print(f'Checking {report.name}')
            run(browser, work, data, f'legacy-{i}')
            assert report.read_bytes() == original, f'{report} changed during the test'


if __name__ == '__main__':
    main()
