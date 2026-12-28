"""Compare indexed timeline operations with reference scans in offline Edge.

Usage: python -B tests/p1_perf.py [--browser PATH]
Timings are informational. Assertions compare membership, work and UI behavior.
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
    data = p0_fixture()
    data['info']['capture'] = BASE + 86_400_000
    signal = [
        [BASE + i * 1000, 1, 'NR', -80 - i % 15, 12, -9, None]
        for i in range(50_000)
    ]
    series = [(1, 'NR'), (2, 'NR'), (1, 'LTE')]
    signal += [
        [BASE + 500, *series[i % len(series)], -90, None if i % 3 == 0 else 18, -10, None]
        for i in range(60_000)
    ]
    data['signal'] = sorted(signal, key=lambda row: row[0])
    data['speed'] = [[BASE + 60_000 + i, 120, 10, 20, i % 101, 0]
                     for i in range(8_000)]
    data['speed'] += [[BASE + 65_001, 12, 500, 30, 504, 0],
                      [BASE + 600_000, 1, 0, 0, 0, 0]]
    return data


CHECKS = r"""
const check=(test,label)=>{if(!test)throw Error(label)};
const sameRecords=(a,b,label)=>check(a.length===b.length&&a.every((p,i)=>p===b[i]),label);
const scan=(records,a,b)=>records.filter(p=>p.t===p.end?p.t>=a&&p.t<=b:Math.max(p.t,a)<Math.min(p.end,b));
const ms=fn=>{const start=performance.now();fn();return +(performance.now()-start).toFixed(2)};
const record=(t,end,v)=>({t,end,v});
const results={};

function ranges(){
 const count=110000,original=Array.from({length:count},(_,i)=>record(i*10,i*10+i%12,i));
 original[0].end=count*10; // Would defeat a backwards scan using only prefix maximum.
 original[1].end=900000;
 const windows=Array.from({length:100},(_,i)=>[650001+i*821,650041+i*821]);
 windows.push([0,0],[9,10],[30,30],[900000,900050],[count*10,count*10+100]);
 let reads=0;
 const data=original.map(p=>({get t(){reads++;return p.t},get end(){reads++;return p.end}}));
 const cold=ms(()=>Timeline.range(data,...windows[0]));
 const expected=windows.map(([a,b])=>scan(data,a,b));
 reads=0;
 const indexed=ms(()=>windows.forEach(([a,b],i)=>sameRecords(Timeline.range(data,a,b),expected[i],`indexed original order ${i}`)));
 const indexedReads=reads;reads=0;
 const linear=ms(()=>windows.forEach(([a,b],i)=>sameRecords(scan(data,a,b),expected[i],`linear original order ${i}`)));
 check(indexedReads*30<reads,'index prunes the expired middle and avoids scanning offscreen rows');
 results.range={rows:count,windows:windows.length,coldMs:cold,indexedMs:indexed,linearMs:linear,indexedReads,linearReads:reads};
}

function intervalPlans(){
 const count=105000,grid=Timeline.grid(0,10000,1200,0);
 const data=Array.from({length:count},(_,i)=>record(i%350,4000+i%6000,i%1001)).sort((a,b)=>a.t-b.t);
 const values=p=>[p.v,1000-p.v],at=group=>Timeline.binBounds(grid,group);
 let evaluations=0,plan;
 const indexed=ms(()=>{plan=Timeline.intervals(data,grid,1200,()=>0,true,false,p=>{evaluations++;return values(p)})});
 check(evaluations===count,'each visible interval is evaluated once even when it crosses hundreds of bins');
 let linearEvaluations=0;
 const linear=ms(()=>{
  for(const group of plan.bins){
   const [a,b]=at(group);
   let low=null,high=null,covered=0,end=a,members=0;
   for(const p of data){
    linearEvaluations++;
    if(p.t>=b)break;
    if(p.end<=a)continue;
    if(!low||p.v<low.v)low=p;
    if(!high||p.v>high.v)high=p;
    const l=Math.max(p.t,a),h=Math.min(p.end,b);
    covered+=Math.max(0,h-Math.max(l,end));end=Math.max(end,h);members++;
   }
   check(group.count===members&&group.covered===covered,'original membership count and duration union');
   check(group.low===low&&group.high===high&&group.min[1]===1000-high.v&&group.max[1]===1000-low.v,'original extrema and projected extrema');
  }
 });
 check(plan.bins.length>100&&linearEvaluations>evaluations*100,'dense fixture crosses a substantial number of bins');
 for(const i of [0,1,90,150,plan.bins.length-1]){
  const group=plan.bins[i];sameRecords(group.records,scan(data,...at(group)),`half-open bin members ${i}`);
 }
 const fractionGrid=Timeline.grid(BASE,BASE+1000,500,0);
 const touching=[record(BASE+19.75,BASE+20,8),record(BASE+20,BASE+20.25,4)];
 const fractionBins=Timeline.intervals(touching,fractionGrid,500,undefined,true).bins;
 check(fractionBins.length===2&&fractionBins.every((group,i)=>group.count===1&&group.low===touching[i]&&group.covered===.25),
       'fractional support touches the edge without bleeding across bins');
 const small=[record(0,4,0),record(2,25,4),record(10,11,0),record(20,35,1),record(28,36,2)];
 const fine=Timeline.grid(0,40,16,0),partial=Timeline.intervals(small,fine,16,p=>p.v%2);
 for(const p of small){
  const pieces=partial.spans.filter(s=>s.p===p).map(s=>[s.start,s.end]);
  for(const group of partial.bins)if(group.records.includes(p)){
   const [a,b]=Timeline.binBounds(fine,group);pieces.push([Math.max(p.t,a),Math.min(p.end,b)]);
  }
  pieces.sort((a,b)=>a[0]-b[0]);
  check(pieces[0][0]===p.t&&pieces.at(-1)[1]===p.end&&pieces.slice(1).every(([a],i)=>a===pieces[i][1]),'coarse bins and raw spans exactly partition original support');
 }
 results.intervals={rows:count,bins:plan.bins.length,indexedMs:indexed,linearMs:linear,evaluations,linearEvaluations};
}

function hits(){
 const count=125000,records=Array.from({length:count},(_,i)=>record(BASE,BASE,30+i%151));
 const queries=Array.from({length:240},(_,i)=>31+i%148+(i%3)*.5);
 let reads=0;
 const projection=p=>{reads++;return p.v};
 const marks=[{x1:10,x2:10,y1:30,y2:180,rx:6,ry:6,records,y:projection}];
 const cold=ms(()=>Timeline.pick(marks,10,queries[0],BASE));
 reads=0;
 let actual;
 const indexed=ms(()=>{actual=queries.map(y=>Timeline.pick(marks,10,y,BASE).record)});
 const indexedReads=reads;reads=0;
 let expected;
 const linear=ms(()=>{expected=queries.map(y=>records.reduce((a,b)=>Math.abs(projection(b)-y)<Math.abs(projection(a)-y)?b:a))});
 sameRecords(actual,expected,'same-millisecond hit returns original row including equal distance ties');
 check(indexedReads===0&&reads>count*queries.length,'hover projection is built once for the dense group');
 const mixed=[record(10,20,2),record(11,30,2),record(21,21,2),record(35,36,2)];
 const mark={x1:0,x2:20,y1:2,y2:2,rx:5,ry:5,records:mixed,y:p=>p.v};
 for(const t of [0,10,20,21,24,30,32.5,34,40]){
  const d=p=>Math.max(p.t-t,t-p.end,0);
  check(Timeline.pick([mark],10,2,t).record===mixed.reduce((a,b)=>d(b)<d(a)?b:a),`overlap exact-time hit ${t}`);
 }
 results.hit={rows:count,queries:queries.length,coldMs:cold,indexedMs:indexed,linearMs:linear,indexedReads,linearReads:reads};
}

function chart(){
 history.replaceState(null,'','#wireless');render();switchKeys(['rs','sn','rx']);
 const lane=key=>view.rows.find(r=>r.key===key);
 let badges=0;
 const context=CanvasRenderingContext2D.prototype,drawText=context.fillText;
 context.fillText=function(text,...args){if(text==='+')badges++;return drawText.call(this,text,...args)};
 try{view.set([BASE,BASE+4000])}finally{context.fillText=drawText}
 const sig=lane('rs'),marks=sig.marks.filter(m=>m.group?.records.length===20000);
 const px=view.x(BASE+500),y=sig.y(tracks.rs.records.find(p=>p.t===BASE+500));
 check(sig.marks.length<20&&marks.length===3&&badges>0,'same-millisecond dense series has separate marks and a visible overlap badge');
 const box=sig.plot.getBoundingClientRect(),event={clientX:box.left+px,clientY:box.top+y,pointerId:1};
 const visited=new Set(),range=[view.a,view.b];
 for(let i=0;i<3;i++){
  view.drag={id:1};view.up(sig,event);
  const p=view.target;
  check(p.t===BASE+500&&p.v===-90&&view.t===p.t,'overlap cycles original identities without shifting time');
  const sub=sourceHint(sig.source,p.r).sub,rat=sourceHint(sig.source,p.r).rat;
  visited.add(sub+':'+rat);
  if(sub==='1'&&rat==='NR')check(lane('sn').active.r===p.r&&lane('sn').b.textContent==='—','P0 missing field stays missing on same row');
 }
 check(visited.size===3,'all coincident SIM/RAT series are pointer-selectable');
 check(view.a===range[0]&&view.b===range[1],'cycling a collision keeps the selected range');
 view.openSelected();check(dlg.open&&dlg.querySelector('.detailHero').textContent.includes('-90'),'colliding point opens raw details');dlg.close();
 sig.cv.dispatchEvent(new MouseEvent('dblclick', {clientX:event.clientX, clientY:event.clientY, detail:2, bubbles:true, cancelable:true}));
 check(!view.lock&&view.a===startRange()[0]&&view.b===startRange()[1],'double-click resets even over a collision');
 view.release();view.apply([BASE+1,BASE+2001]);
 const burstSource=view.sources.get('radio');
 view.apply([BASE+75,BASE+2075]);
 check(view.sources.get('radio')===burstSource,'pan within gaps does not rebuild the unchanged dense synchronization source');
 view.set([BASE+63000,BASE+83000]);
 const rx=lane('rx'),peak=tracks.rx.records.find(p=>p.v===504),m=rx.marks.find(m=>m.group?.high===peak);
 const grid=Timeline.grid(view.a,view.b,rx.cv.clientWidth,zone);
 check(m&&rx.marks.length<=Math.ceil(view.w/grid.step)+12,'dense long overlaps coarsen without losing the original peak');
 const picked=Timeline.pick(rx.marks,(m.x1+m.x2)/2,m.y(peak),peak.t+1);
 check(picked.record===peak,'dense interval peak is precisely hittable');
 view.set([BASE+599000,BASE+602000]);
 check(rx.marks.length===1&&rx.marks[0].record?.v===0&&rx.marks[0].x1===view.x(BASE+600000),'isolated zero interval returns to exact drawing');
 const windows=Array.from({length:24},(_,i)=>[BASE+10000000+i*170003,BASE+10002000+i*170003]);
 const indexedRange=Timeline.range;
 const run=()=>windows.forEach(([a,b])=>view.apply([a,b]));
 run();
 const indexed=ms(run);
 let linear;
 try{Timeline.range=scan;run();linear=ms(run)}finally{Timeline.range=indexedRange}
 for(const [a,b] of windows){
  view.apply([a,b]);
  for(const row of view.rows)sameRecords(row.shownRecords,scan(row.records,a,b),`chart range ${row.key}`);
 }
 results.chart={archivePoints:tracks.rs.records.length,zoomFrames:windows.length,indexedMs:indexed,linearMs:linear};
}

try{
 ranges();intervalPlans();hits();chart();
 document.documentElement.dataset.perfResult=JSON.stringify(results);
}catch(error){document.documentElement.dataset.perfError??=error.stack}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    args = parser.parse_args()
    browser = args.browser or find_browser()
    hook = '<script>window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.perfError??=e?.stack||String(_);</script>'
    text = (page(fixture())
            .replace('<script type="application/json"', hook + '<script type="application/json"', 1)
            .replace('</body>', f'<script>const BASE={BASE};{CHECKS}</script></body>', 1))
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_perf_', dir=target, ignore_cleanup_errors=True) as work:
        path = Path(work) / 'synthetic.html'
        path.write_text(text, encoding='utf-8')
        cmd = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking',
               '--no-first-run', '--disable-sync', '--window-size=1280,920',
               f'--user-data-dir={Path(work) / "edge"}', '--dump-dom', path.as_uri()]
        completed = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace', timeout=180)
    error = re.search(r'data-perf-error="([^"]*)"', completed.stdout)
    result = re.search(r'data-perf-result="([^"]*)"', completed.stdout)
    if error or not result:
        raise SystemExit(f'p1_perf failed: {unescape(error[1]) if error else completed.stderr[-2000:]}')
    print('p1_perf: PASS (times in ms; no elapsed-time assertions)')
    print(json.dumps(json.loads(unescape(result[1])), indent=2))


if __name__ == '__main__':
    main()
