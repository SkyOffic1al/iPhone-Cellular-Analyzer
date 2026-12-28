"""Check manual timeline grouping in local Edge/Chromium with synthetic data."""

import argparse
from html import unescape
from pathlib import Path
import re
import subprocess
import tempfile

from p0_metrics import BASE, ROOT, find_browser
from p1_timeline import fixture as timeline_fixture
from report_assets import page


ANCHOR = BASE - BASE % 60000


def fixture():
    data = timeline_fixture()
    data['signal'] = [
        [ANCHOR + offset, sim, rat, value, 130 + value, -20 - value % 9,
         value + 15 if rat == 'LTE' else None]
        for offset, sim, rat, value in [
            (-1, 1, 'NR', -111), (100, 1, 'NR', -120), (200, 2, 'NR', -65),
            (250, 1, 'LTE', -98), (400, 2, 'NR', -63), (500, 1, 'NR', -102),
            (700, 1, 'LTE', -96), (999, 1, 'NR', -110), (1000, 1, 'NR', -81),
            (1550, 1, 'NR', -79), (2100, 1, 'NR', -77), (2600, 1, 'NR', -97),
            (5000, 1, 'NR', -90), (10000, 1, 'NR', -91), (30000, 1, 'NR', -92),
            (60000, 1, 'NR', -93), (3600123, 1, 'NR', -88), (3600123, 1, 'NR', -86),
            (7200123, 1, 'NR', -89),
        ]
    ]
    flow = data['flow'][0]
    data['flow'] = [
        [ANCHOR + offset, rat, *flow[2:4], value, *flow[5:]]
        for offset, rat, value in [
            (100, 'nr_sa_sub6', 18), (200, 'lte', 44), (300, 'gsm', 33),
            (400, 'wcdma', 55), (900, 'nr_sa_sub6', 66), (999, 'lte', 84),
            (1000, 'nr_sa_sub6', 0), (1100, 'nr_sa_sub6', 4294967295),
            (1200, 'nr_sa_sub6', 50),
        ]
    ]
    data['changes'] = [[ANCHOR + 100, 'LTE', 'NR', 1], [ANCHOR + 300, 'NR', 'LTE', 1]]
    data['usage'] = [[ANCHOR + offset, 'pdp_ip4', rx, tx] for offset, rx, tx in [
        (0, 2000000, 2000000), (100, 1000000, 1000000),
        (300, 2000000, 0), (300, 1000000, 0),
        (2 * 3600000, 1200000, 100000),
    ]]
    return data


CHECKS = r"""
const check=(ok,label)=>{if(!ok)throw Error(label)};
const eq=(actual,expected,label)=>check(JSON.stringify(actual)===JSON.stringify(expected),
 `${label}: got ${JSON.stringify(actual)}, wanted ${JSON.stringify(expected)}`);
const routeTo=name=>{history.replaceState(null,'','#'+name);render();renderStats()};
const lane=key=>view.rows.find(r=>r.key===key);
const groups=r=>r.marks.filter(m=>m.group);
const use=(...keys)=>switchKeys([...new Set([...current().keys,...keys])]);
const mode=value=>{const control=$('pointGroup');control.value=String(value);control.dispatchEvent(new Event('change'))};
const selected=()=>$('selectedItem').textContent;
const identity=p=>[p.t,p.end,p.v,p.r];
const signature=r=>r.marks.map(m=>[m.x1,m.x2,m.y1,m.y2,m.group?.start,m.group?.end,
 (m.record?[m.record]:m.records).map(identity)]);
const stats=()=>[$('scopeTotals').textContent,statData.values.slice()];
const groupAt=(r,offset)=>groups(r).find(m=>m.records.some(p=>p.t===ANCHOR+offset&&p.r[6]===1&&p.r[1]==='NR'));
const eventAt=(r,mark,p)=>{
 const box=r.plot.getBoundingClientRect();
 return {clientX:box.left+(mark.x1+mark.x2)/2,clientY:box.top+mark.y(p),pointerId:1};
};

function verify(r,step,scope){
 const expected=new Map(),drawn=new Set();
 for(const p of r.show){
  const bin=Math.floor((p.t+zone)/step)*step-zone,key=JSON.stringify([bin,scope(p)]);
  if(!expected.has(key))expected.set(key,{bin,records:[]});
  expected.get(key).records.push(p);
 }
 eq(r.marks.length,expected.size,`${r.key}: only populated ${step} ms groups`);
 for(const mark of r.marks){
  const records=mark.record?[mark.record]:mark.records,p=records[0];
  const key=JSON.stringify([Math.floor((p.t+zone)/step)*step-zone,scope(p)]);
  const {bin,records:wanted}=expected.get(key);
  check(wanted.length===records.length&&records.every((record,i)=>record===wanted[i]),'original group membership');
  check(!drawn.has(key),'one mark per populated group');drawn.add(key);
  if(records.length===1){
   check(mark.record===p&&mark.x1===view.x(p.t)&&mark.x2===mark.x1,'singleton stays at measured time');
  }else{
   eq([mark.group.start,mark.group.end],[Math.max(view.a,bin),Math.min(view.b,bin+step)],'only the group geometry is clipped');
   eq([mark.group.low.v,mark.group.high.v],[Math.min(...records.map(p=>p.v)),Math.max(...records.map(p=>p.v))],
    'group endpoints use measured values');
   check(mark.y1===r.y(mark.group.high)&&mark.y2===r.y(mark.group.low),'upper endpoint highest, lower endpoint lowest');
  }
 }
}

function rollbackPoints(){
 view.set([ANCHOR,ANCHOR+2*3600000]);
 const counter=lane('counter'),out=lane('out'),lanes=[counter,out],nav=view.nav.marks;
 const rewinds=counter.show.filter(p=>rollbackDot(counter,p));
 eq(rewinds.map(p=>p.t-ANCHOR),[100,300],'two original reception rollbacks');
 check(Math.round(view.x(rewinds[0].t)*2)===Math.round(view.x(rewinds[1].t)*2)&&
  counter.y(rewinds[0])===counter.y(rewinds[1]),'both rollbacks share a half-pixel cell');
 const drawnRollbacks=()=>counter.marks.filter(m=>m.record&&rollbackDot(counter,m.record)).length;
 mode(0);const automatic=lanes.map(signature);
 eq(drawnRollbacks(),1,'automatic mode still merges overlapping rollback glyphs');
 mode(1000);const fixed=lanes.map(signature);
 eq(drawnRollbacks(),1,'fixed mode still merges overlapping rollback glyphs');
  const verifyRaw=()=>{
   for(const r of lanes){
    eq(r.marks.filter(mark=>mark.record?.t<=ANCHOR+300).map(mark=>mark.record.t-ANCHOR),[0,100,300,300],
      `${r.key}: all four close counter points are drawn`);
    check(r.marks.length===r.show.length&&r.marks.every((mark,i)=>mark.record===r.show[i]),
      `${r.key}: every original point has its own drawing and hit mark`);
   }
 };
 mode(-1);verifyRaw();
 for(const p of rewinds)check(view.find(counter,view.x(p.t),counter.y(p))===p,'each rollback hits its original row');
 check(out.marks[2].x1===out.marks[3].x1&&out.marks[2].y1===out.marks[3].y1,'two transmission points fully overlap');
 view.pin(out.show[2].t,out.show[2]);
 out.plot.focus({preventScroll:true});
 check(document.activeElement===out.plot,'the transmission plot receives keyboard focus');
 out.plot.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',code:'ArrowRight',bubbles:true,cancelable:true}));
 check(view.target===out.show[3],'keyboard reaches the second fully overlapping row');
 out.plot.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',code:'Enter',bubbles:true,cancelable:true}));
 check(browsing.records[browsing.index]===out.show[3],'details open the exact overlapping row');
 step(-1);check(browsing.records[browsing.index]===out.show[2],'details can return to the first overlapping row');
 dlg.close();view.release();
 view.draw();verifyRaw();
 mode(1000);eq(lanes.map(signature),fixed,'fixed drawing survives raw-mode redraw');
 mode(0);eq(lanes.map(signature),automatic,'automatic drawing survives raw-mode redraw');
 mode(-1);verifyRaw();
 check(view.nav.marks===nav,'global navigation marks unaffected by rollback rendering modes');
}

try{
 const clockGrid=Timeline.clockGrid(0,10000,1000,250);
 eq(clockGrid.bounds(clockGrid.index(749.75)),[-250,750],'archive offset and fractional point before boundary');
 eq(clockGrid.bounds(clockGrid.index(750)),[750,1750],'boundary belongs to next group');
 routeTo('wireless');use('rs','sn','rq','changes','histnr','state');
 const steps=[1000,5000,10000,30000,60000],radioScope=p=>[p.r[6],p.r[1]];
 const options=[...$('pointGroup').options].map(o=>o.value);
 eq(options,['0','-1',...steps.map(String)],'all grouping controls');
 eq($('pointGroup').value,'0','automatic default');
 const full=[ANCHOR-5*3600000,ANCHOR+7*3600000];
 view.set(full);renderStats();
 const rs=lane('rs'),unchanged=['changes','histnr','state'].map(lane),baseline=unchanged.map(signature),nav=view.nav.marks;
 const automatic=signature(rs),original=JSON.stringify(raw),rawStats=stats();
 check(groups(rs).length>0,'automatic groups points on the wide range');
 check(baseline.every(marks=>marks.length>0),'event and interval comparisons have original marks');
 for(const step of steps){
  mode(step);
  for(const key of ['rs','sn','rq'])verify(lane(key),step,radioScope);
  eq(unchanged.map(signature),baseline,'events and NR/baseband windows unchanged');
  check(view.nav.marks===nav,'overview drawing unaffected by point grouping');
 }
 renderStats();eq(stats(),rawStats,'point modes preserve original statistics');
 mode(-1);
 check(rs.marks.length===rs.show.length&&rs.marks.every((m,i)=>m.record===rs.show[i]&&m.x1===view.x(m.record.t)),
  'raw mode draws every original point even across a wide sparse range');
 mode(0);eq(signature(rs),automatic,'return to automatic drawing');
 check(JSON.stringify(raw)===original,'original rows unchanged');

 view.set([ANCHOR-1000,ANCHOR+3000]);mode(1000);
 const first=groupAt(rs,500),high=first.group.high;
 eq(first.records.map(p=>p.t-ANCHOR),[100,500,999],'left-closed/right-open group at exact second');
 check(view.point(rs,eventAt(rs,first,first.group.low)).p===first.group.low,'lower endpoint resolves to minimum record');
 view.drag={id:1};view.up(rs,eventAt(rs,first,high));
 check(view.lock&&view.target===high&&high.v===-102,'click upper endpoint locks original maximum row');
  check(selected().includes('3 条原记录')&&selected().includes('· 最低 -120 dBm')&&selected().includes('· 最高 -102 dBm'),
  'selected group describes count and endpoint values with units');
 view.zoom(.75);
 eq(groupAt(rs,500).records.map(identity),first.records.map(identity),'zoom preserves stable group membership');
 mode(5000);
  check(view.target===high&&selected().includes('5 条原记录')&&selected().includes('· 最高 -79 dBm'),
  'choosing another scale recomputes the group while the same original row stays locked');
 mode(1000);view.set([ANCHOR+450,ANCHOR+2450]);
 eq(groupAt(rs,500).records.map(p=>p.t-ANCHOR),[500,999],'panning clips first bucket to visible data');
 check(rs.marks.some(m=>m.record?.t===ANCHOR+2100)&&!groupAt(rs,2100),'last bucket excludes the offscreen sample');
  check(view.target===high&&selected().includes('2 条原记录')&&selected().includes('· 最低 -110 dBm'),'locked readout reflects clipped group');
 view.set([ANCHOR+5000,ANCHOR+10000]);
 check(view.target===high&&selected().includes('选区外')&&!selected().includes('条原记录'),'no stale group for offscreen lock');
 view.set([ANCHOR-1000,ANCHOR+3000]);mode(-1);
 check(view.target===high&&!selected().includes('条原记录'),'raw mode clears selected group but retains lock');

 routeTo('performance');use('rtt','rx','tx','counter','out');view.set([ANCHOR,BASE+9000]);renderStats();
 const rtt=lane('rtt'),throughput=['rx','tx'].map(lane),speedMarks=throughput.map(signature),performanceStats=stats();
 mode(1000);verify(rtt,1000,p=>p.r[1]);
 eq(groups(rtt).map(m=>m.records.map(p=>p.v)),[[18,66],[44,84]],'RTT groups separate RAT and exclude invalid values');
 eq(throughput.map(signature),speedMarks,'throughput intervals unchanged');
 renderStats();eq(stats(),performanceStats,'RTT statistics unchanged');
 rollbackPoints();
 check(JSON.stringify(raw)===original,'point modes preserve original radio, connection and interval rows');
 document.documentElement.dataset.groupingResult='pass';
}catch(e){document.documentElement.dataset.groupingError=e.stack}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    browser = parser.parse_args().browser or find_browser()
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    hook = '<script>window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.groupingError=e?.stack||String(_);</script>'
    html = (page(fixture())
            .replace('<script type="application/json"', hook + '<script type="application/json"', 1)
            .replace('</body>', f'<script>const ANCHOR={ANCHOR},BASE={BASE};{CHECKS}</script></body>', 1))
    with tempfile.TemporaryDirectory(prefix='p1_grouping_', dir=target, ignore_cleanup_errors=True) as work:
        path = Path(work) / 'grouping.html'
        path.write_text(html, encoding='utf-8')
        cmd = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking',
               '--no-first-run', '--disable-sync', '--window-size=1280,920', '--virtual-time-budget=2000',
               f'--user-data-dir={Path(work) / "edge"}', '--dump-dom', path.as_uri()]
        result = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    error = re.search(r'data-grouping-error="([^"]*)"', result.stdout)
    if error or 'data-grouping-result="pass"' not in result.stdout:
        raise SystemExit(unescape(error[1]) if error else result.stderr[-2000:])
    print('p1_grouping: PASS')


if __name__ == '__main__':
    main()
