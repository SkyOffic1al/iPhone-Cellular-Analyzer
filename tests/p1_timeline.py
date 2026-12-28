"""Run timeline drawing and selection regressions in local Edge/Chromium.

Usage: python -B tests/p1_timeline.py [--browser PATH] [--report HTML ...]
Defaults to the synthetic fixture and all legacy reports in dist/*.html.
"""

import argparse
from html import unescape
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from p0_metrics import BASE, ROOT, find_browser, fixture as p0_fixture
from report_assets import page


def fixture():
    t = BASE
    hour = 3600000
    data = p0_fixture()
    data['info'].update(capture=t + 7 * hour, internet='pdp_ip4')
    data['signal'] = sorted(data['signal'] + [
        [t + i * 30 + 300, 1, 'NR', -121 + i % 45, 0, -8, None]
        for i in range(240)
    ])
    data['speed'] = [[t, 1, 0, 0, 0, 0], [t + 800, 1, 123, 123, 91, 4],
                     [t + 3900, 1, 7003, 0, 3, 0], [t + 5000, 1, 0, 19, None, 2]]
    data['usage'] = [[t - 6 * hour, 'pdp_ip4', 1000000, 0],
                     [t, 'pdp_ip4', 1000000, 0], [t + 90, 'pdp_ip4', 100000, 900000],
                     [t + 300, 'pdp_ip4', 100000, 0], [t + 500, 'pdp_ip0', 990000, 0],
                     [t + 7 * hour, 'pdp_ip4', 110000, 1000]]
    data['nrhist'] = [[t - 5 * hour, 816707, hour, 10, *([0] * 11)],
                      [t - 4 * hour, 816707, hour, *([0] * 8 + [100, 0, 0, 0])],
                      [t - 3 * hour, 816707, 2 * hour, *([100] + [0] * 11)],
                      [t - 2 * hour, 816707, hour, *([0] * 12)],
                      [t + 7 * hour, 816707, hour, 10, *([0] * 11)]]
    data['detail'] = [[t - hour, 100, 160, 1, 3, 0], [t - 10000, 0, 3000, 1, -3, -2]]
    data['energy'] = [[t - 11000, 86400, 'BB', 0, 0, 2000, 2, '原始'],
                      [t - 500, 3600, 'BB', 0, 0, 0, 0, '近似'],
                      [t, 3600, 'BB', 0, 0, 5100, 5.1, '原始'],
                      [t + 1000, 86400, 'BB', 0, 0, 7000, 7, '原始']]
    return data


CHECKS = r"""
const check=(condition,label)=>{if(!condition)throw Error(label)};
const eq=(a,b,label)=>check(JSON.stringify(a)===JSON.stringify(b),`${label}: got ${JSON.stringify(a)}, wanted ${JSON.stringify(b)}`);
const page=name=>{history.replaceState(null,'','#'+name);render();if(name!=='summary')renderStats()};
const lane=key=>view.rows.find(r=>r.key===key);
const groupMark=(r,match=()=>true)=>r.marks.find(m=>m.group&&match(m));
const use=(...keys)=>switchKeys([...new Set([...current().keys,...keys])]);
const position=(r,x,y)=>{const box=r.plot.getBoundingClientRect();return {clientX:box.left+x,clientY:box.top+y,pointerId:1}};

function pure(){
 const grid=Timeline.grid(BASE,BASE+1000,100,0);
 eq(grid.step,50,'standard stable time grid');
 eq(Timeline.grid(BASE+10,BASE+1010,100,0).bounds(grid.index(BASE)),[BASE,BASE+50],'panning preserves grouping boundaries');
 eq(Timeline.grid(BASE,BASE+1000,500,0).step,10,'pixel budget changes time resolution');
 eq(Timeline.grid(BASE,BASE+30*86400000,700,0).step,21600000,'long views use whole clock units');
 const axis=Timeline.axis(0,91,{zero:true});eq(axis.ticks,[0,50,100],'numeric ticks stay round');
 const p=(t,end,v)=>({t:BASE+t,end:BASE+end,v}),short=p(1,10,0),high=p(31,35,91),wide=p(4,90,3),after=p(49,50,7);
 const plan=Timeline.intervals([short,wide,high,after],grid,100);
 const group=plan.bins[0];eq(group.records.map(p=>p.v),[0,3,91,7],'group contains overlapping original values once each');
 eq([group.low.v,group.high.v,group.covered],[0,91,49],'extremes and coverage union preserve zero and gaps');
 eq(plan.spans.map(s=>[s.start-BASE,s.end-BASE,s.p.v]),[[50,90,3]],'long span preserves exact part beyond coarse bucket');
 const edge=Timeline.intervals([p(49,50,7),p(50,51,11)],grid,100);
 eq(edge.bins.map(g=>g.records.map(p=>p.v)),[[7],[11]],'half-open interval edge cannot bleed into next bin');
}
function synthetic(){
 pure();page('performance');use('rx','tx','counter','out');
 eq(document.querySelector('#overview .quiet').textContent,'Powerlog · pdp_ip4','real interface name');
 const original=JSON.stringify(raw.speed);
 view.set([BASE-6*3600000,BASE+7*3600000]);
 const speed=lane('rx'), mark=groupMark(speed,m=>m.records.some(p=>p.v===91));
 check(mark&&mark.group.low.v===0&&mark.group.high.v===91,'interval range contains zero and original peak');
 const x=(mark.x1+mark.x2)/2,y=mark.y(mark.group.high),hit=view.point(speed,position(speed,x,y));
 check(hit.p===tracks.rx.pts[1]&&hit.t>=hit.p.t&&hit.t<hit.p.end,'coarse hit resolves to a real peak interval and covered time');
 view.drag={id:1};view.up(speed,position(speed,x,y));
 check(view.lock&&view.target===hit.p&&$('selectedItem').textContent.includes('条原记录'),'pointer click pins original evidence and explains group');
 view.set([BASE,BASE+3000]);check(view.target===hit.p,'range changes retain original pin');
 const fine=lane('rx');eq(fine.plot.dataset.scale,'raw','short intervals resolve to exact marks when zoomed');
 const zero=fine.marks.find(m=>m.record?.v===0);check(zero&&zero.x1===view.x(BASE)&&zero.x2===view.x(BASE+1000),'zero mapped across exact interval');
 check(!view.find(fine,view.x(BASE+2400),fine.y(hit.p)),'gap does not select nonexistent intervals');
 view.openSelected();check(dlg.textContent.includes('接收 / B')&&dlg.textContent.includes('123'),'original bytes retained only in details');dlg.close();
 check(JSON.stringify(raw.speed)===original,'timeline never alters original byte evidence');
 const counter=lane('counter'),out=lane('out');
 check(counter.marks.some(m=>m.record?.r[3]===1)&&out.marks.some(m=>m.record?.r[4]===1),'direction-specific reset glyphs survive drawing');
 const rollback=tracks.counter.pts.find(p=>p.t===BASE+90);
 view.pin(rollback.t,rollback);check($('selectedItem').textContent.includes('计数回退'),'rollbacks visible in readout');
 theme();check(counter.marks.length>0&&view.target===rollback,'dark-mode redraw preserves lock');

 page('wireless');use('bw','upbw','state','histnr');view.set([BASE-5*3600000,BASE+7*3600000]);
 const sig=lane('rs'),pcc=lane('bw'),history=lane('histnr');
 check(sig.plot.dataset.scale==='grouped'&&sig.marks.length<sig.show.length,'dense signal marks are reduced');
 for(const mark of sig.marks.filter(m=>m.group)){
  eq(new Set(mark.records.map(p=>p.r[1]+':'+p.r[6])).size,1,'separate subscription and RAT');
 }
 check(pcc.marks.every(m=>m.record||m.records.every(p=>p.v===m.records[0].v)),'PCC snapshots aggregate by discrete value');
  eq([...history.plot.querySelectorAll('.tickval')].map(el=>el.textContent),['0%','25%','50%','75%','100%'],'history uses a percentage axis');
  check(history.marks.every(m=>(m.record?[m.record]:m.records).every(p=>p.r[0]!==BASE-2*3600000)),'zero/absent weight excluded from history');
 $('binMode').value='idle';$('binMode').onchange({target:$('binMode')});
 check(history.marks.length>0&&history.plot.dataset.scale==='raw','changing bin mode recalculates valid windows');
 check(lane('state').marks.some(m=>m.group)&&lane('state').plot.textContent.includes('状态 2'),'state uses distinct categories at coarse scale');
 view.set([BASE-1000,BASE+1000]);
 check(lane('state').marks.every(m=>m.record&&m.record.t<m.record.end),'state resolves to original intervals');

 page('diagnostics');use('bbEnergy','bbHour');view.set([BASE-11000,BASE-7000]);
 const energy=lane('bbEnergy');check(energy.marks.length===1&&energy.marks[0].record.v===-2,'negative interval total retained on numeric axis');
 const record=energy.marks[0].record;view.pin(record.t,record);view.openSelected();
 check(dlg.textContent.includes('−')||dlg.textContent.includes('-2'),'original energy total in details');dlg.close();
 view.set([BASE-1000,BASE+1000]);check(lane('bbHour').marks.some(m=>m.record?.v===0),'zero energy bucket rendered');
}
function oldReport(){
 for(const name of ['summary','wireless','performance','diagnostics']){
  page(name);
  if(name==='summary'){eq(document.querySelectorAll('#side nav a').length,4,'four report pages');continue}
  document.querySelector('#chart .allBtn').click();
  check(view.nav.marks.length||view.rows.some(r=>r.marks.length),`${name} has drawable evidence`);
  check(view.cuts.every(t=>Number.isFinite(t)),`${name} standard time ticks`);
  for(const r of view.rows){
   check(!r.plot.querySelector('.tickval') || getComputedStyle(r.plot).overflowX==='visible',`${name}: y-axis labels outside canvas are visible`);
   check(r.marks.every(m=>[m.x1,m.x2,m.y1,m.y2].every(Number.isFinite)),`${name}: valid marks in ${r.key}`);
   for(const m of r.marks){
    if(m.record)check(tracks[r.key].byRow.get(m.record.r)===m.record,'exact mark references original record');
    else check(m.records.every(p=>tracks[r.key].byRow.get(p.r)===p),'coarse mark members reference original records');
   }
  }
  theme();theme();
 }
}
try{if(MODE==='synthetic')synthetic();else oldReport();document.documentElement.dataset.p1Result='pass'}
catch(e){document.documentElement.dataset.p1Error=e.stack}
"""


def run(browser, work, data, mode):
    hook = '<script>window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.p1Error=e?.stack||String(_);</script>'
    checks = f'<script>const MODE={json.dumps(mode)},BASE={BASE};{CHECKS}</script>'
    html = (page(data)
            .replace('<script type="application/json"', hook + '<script type="application/json"', 1)
            .replace('</body>', checks + '</body>', 1))
    path = work / f'{mode}.html'
    path.write_text(html, encoding='utf-8')
    cmd = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking',
           '--no-first-run', '--disable-sync', '--window-size=1280,920', '--virtual-time-budget=2000',
           f'--user-data-dir={work / ("edge-" + mode)}', '--dump-dom', path.as_uri()]
    completed = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    error = re.search(r'data-p1-error="([^"]*)"', completed.stdout)
    if error or 'data-p1-result="pass"' not in completed.stdout:
        raise SystemExit(f'{mode} failed: {unescape(error[1]) if error else completed.stderr[-2000:]}')
    print(f'p1_timeline {mode}: PASS')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    parser.add_argument('--report', type=Path, action='append')
    args = parser.parse_args()
    browser = args.browser or find_browser()
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_timeline_', dir=target, ignore_cleanup_errors=True) as work:
        run(browser, Path(work), fixture(), 'synthetic')
        for i, report in enumerate(args.report or sorted((ROOT / 'dist').glob('*.html')), 1):
            source = report.read_text(encoding='utf-8')
            raw = json.loads(re.search(r'<script[^>]+id="report"[^>]*>(.*?)</script>', source, re.S)[1])
            print(f'Checking {report.name}')
            run(browser, Path(work), raw, f'report-{i}')


if __name__ == '__main__':
    main()
