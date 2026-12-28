"""Check NR stacked history at exact and dense scales in local Edge/Chromium.

Usage: python -B tests/p1_history_bars.py [--browser PATH] [--report HTML ...]
"""

import argparse
from html import unescape
import json
from pathlib import Path
import re
import subprocess
import tempfile

from p0_metrics import BASE, ROOT, find_browser, fixture
from report_assets import page


def synthetic():
    data = fixture()
    zero = [0] * 6
    weak = [10, 0, 0, 0, 0, 0]
    strong = [0, 0, 0, 0, 0, 80]
    data['nrhist'] = [
        [BASE - end, 816707, duration, *idle, *conn]
        for end, duration, idle, conn in [
            (12000, 8000, [1, 2, 3, 4, 5, 5], strong),
            (16500, 2500, weak, zero),
            (14000, 2500, zero, strong),
            (11000, 500, zero, zero),
            (9999, 1, weak, zero),
            (9996, 1, zero, strong),
            (-1000, 7000, weak, strong),
        ]
    ]
    return data


CHECKS = r"""
const ok=(test,label)=>{if(!test)throw Error(label)};
const near=(a,b,label)=>ok(Math.abs(a-b)<1e-6,`${label}: ${a} vs ${b}`);
const labels=['0%','25%','50%','75%','100%'];
const lane=()=>view.rows.find(r=>r.key==='histnr');
const ticks=el=>[...el].map(t=>t.textContent).join();
const matches=(marks,list)=>{
 const stacks=marks.filter(m=>!m.locator);
 ok(stacks.length===list.length&&stacks.every((m,i)=>m.record===list[i]),'one stack per valid original window');
 ok(marks.every(m=>list.includes(m.record)&&!m.group),'history has no aggregate readings');
 return stacks;
};

function draw(a,b,w){
 const marks=[],rects=[],axis=[],x=t=>(t-a)/(b-a)*w;
 const c={fillRect(x,y,w,h){rects.push([this.fillStyle,x,y,w,h])}};
 const list=nrRangeRecords(a,b);
 const dense=paintHistory(c,list,Timeline.grid(a,b,w,zone),x,w,10,100,(t)=>axis.push(t),marks);
 ok(axis.join()===labels.join(),'single percent scale');
 return {x,list,dense,rects,marks,stacks:matches(marks,list)};
}

function syntheticChecks(){
 const a=BASE-21000,b=BASE+2000,coarse=draw(a,b,100),[wide,nested,following,firstNarrow,secondNarrow,last]=coarse.stacks;
 ok(coarse.dense,'overlap and subpixel windows are reported');
 const x=coarse.x,colors=coarse.rects.filter(r=>rsColors.includes(r[0]));
 for(const m of coarse.stacks){
  near(m.x1,x(m.record.t),'stack starts at original time');
  near(m.x2,x(m.record.end),'stack ends at original time');
  const segments=colors.filter(r=>r[1]===m.x1&&r[3]===m.x2-m.x1);
  near(segments.reduce((h,r)=>h+r[4],0),m.y2-m.y1,'each original stack totals 100% exactly once');
 }
 const wideSegments=colors.filter(r=>r[1]===wide.x1);
 ok(wideSegments.map(r=>r[0]).join()===rsColors.join(),'all six original colors from weakest to strongest');
 for(const [j,pct] of [.01,.02,.03,.04,.05,.85].entries())near(wideSegments[j][4]/(wide.y2-wide.y1),pct,'whole-window all-mode share');
 ok(wide.y2<nested.y1&&nested.y1===following.y1,'overlaps stack independently and touching windows reuse a row');
 ok(last.y2-last.y1===100&&firstNarrow.y2-firstNarrow.y1===100,'unrelated windows keep full height even with overlap elsewhere');
 const inside=(m,t)=>Timeline.pick(coarse.marks,x(t),(m.y1+m.y2)/2,t)?.record;
 ok(inside(wide,BASE-17500)===wide.record&&inside(nested,BASE-17500)===nested.record,'both overlapping original windows can be selected');
 ok(inside(nested,nested.record.end)===following.record,'touching boundary selects the window that starts there');
 ok(!inside(firstNarrow,BASE-9998)&&!inside(wide,BASE-11000),'real gaps and invalid windows have no stack hit');
 ok(!colors.some(r=>r[1]<x(BASE-9998)&&r[1]+r[3]>x(BASE-9998)),'tiny gap has no painted duration');
 const locator=coarse.marks.find(m=>m.locator&&m.record===firstNarrow.record),y=(locator.y1+locator.y2)/2;
 const hit=Timeline.pick(coarse.marks,x(firstNarrow.record.t),y,firstNarrow.record.t);
 const other=Timeline.pick(coarse.marks,x(firstNarrow.record.t),y,firstNarrow.record.t,hit.mark);
 ok(hit.record===firstNarrow.record&&other.record===secondNarrow.record,'nearby subpixel locators cycle to each original window');
 const overlap=coarse.rects.find(([color,,top])=>color===plotInk()&&top===8);
 ok(overlap,'top border identifies the connected overlap');
 near(overlap[1],nested.x1,'overlap marker starts at the first overlap');
 near(overlap[1]+overlap[3],following.x2,'overlap marker ends at the last overlap');

 const clipped=draw(BASE-12500,BASE-12000,100);
 const visible=clipped.rects.filter(r=>rsColors.includes(r[0]));
 ok(!clipped.dense&&clipped.stacks[0].record===wide.record,'zoom removes display treatment without changing the record');
 ok(visible.every(r=>r[1]===0&&r[3]===100),'clipped stack fills only the visible time');
 near(visible.at(-1)[4],85,'clipping does not renormalize whole-window weights');

 view.set([a,b]);
 const r=lane(),nav=view.nav,mark=r.marks.find(m=>m.record===wide.record&&!m.locator);
 ok(mark&&ticks(r.plot.querySelectorAll('.tickval'))===labels.join(),'lane uses the stacked percentage scale');
 ok(ticks([...nav.el.querySelectorAll('.leftAxis span')].slice(0,5))===labels.join(),'navigator uses the stacked percentage scale');
 const plot=r.plot.getBoundingClientRect(),px=(mark.x1+mark.x2)/2,py=(mark.y1+mark.y2)/2;
 const e={clientX:plot.left+px,clientY:plot.top+py,pointerId:1};
 view.drag={id:1};view.up(r,e);
 ok(view.target===wide.record&&view.lock&&$('selectedItem').textContent.includes('90.0%'),'lane click pins entire original distribution');
 view.set([BASE-13000,BASE-11000]);
 ok(view.target===wide.record&&view.lock,'zoom keeps original NR window pinned');
 const oldPointGroup=pointGroupMs;
 const signature=()=>JSON.stringify(r.marks.map(m=>[m.x1,m.x2,m.y1,m.y2,m.record.t,m.locator]));
 const before=signature();pointGroupMs=100;view.draw();
 ok(signature()===before&&view.target===wide.record,'point grouping leaves history geometry and lock intact');
 pointGroupMs=oldPointGroup;view.draw();
}

function realChecks(){
 const original=JSON.stringify(rows('nrhist'));
 for(const [mode,list] of Object.entries(nrByMode)){
  const selector=$('binMode');selector.value=mode;selector.dispatchEvent(new Event('change'));
  document.querySelector('#chart .allBtn').click();
  const r=lane(),nav=view.nav;
  matches(r.marks,list);matches(nav.marks,nrRangeRecords(nav.start,nav.start+nav.length));
  ok(ticks(r.plot.querySelectorAll('.tickval'))===labels.join(),'real history uses a 100% stack axis');
  for(const m of r.marks.filter(m=>!m.locator)){
   near(m.x1,view.x(Math.max(view.a,m.record.t)),'real stack starts at clipped original boundary');
   near(m.x2,view.x(Math.min(view.b,m.record.end)),'real stack ends at clipped original boundary');
   ok(m.y1<m.y2,'real stack has positive height');
  }
 }
 ok(JSON.stringify(rows('nrhist'))===original,'draw and grouping do not modify real window data');
}

try{
 history.replaceState(null,'','#wireless');render();renderStats();
 switchKeys([...new Set([...current().keys,'histnr'])]);
 if(REAL)realChecks();else syntheticChecks();
 document.documentElement.dataset.historyResult='pass';
}catch(e){document.documentElement.dataset.historyError=e.stack}
"""


def run(browser, work, name, data, real=False):
    hook = '<script>window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.historyError=e?.stack||String(_);</script>'
    checks = f'<script>const BASE={BASE},REAL={json.dumps(real)};{CHECKS}</script>'
    report = work / f'{name}.html'
    report.write_text(page(data).replace('<script type="application/json"', hook + '<script type="application/json"', 1)
                      .replace('</body>', checks + '</body>', 1), encoding='utf-8')
    cmd = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking', '--no-first-run',
           '--disable-sync', '--host-resolver-rules=MAP * ~NOTFOUND', '--window-size=1280,920',
           '--virtual-time-budget=3000', f'--user-data-dir={work / ("edge-" + name)}', '--dump-dom', report.as_uri()]
    result = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    error = re.search(r'data-history-error="([^"]*)"', result.stdout)
    if error or 'data-history-result="pass"' not in result.stdout:
        raise SystemExit(f'{name} failed: {unescape(error[1]) if error else result.stderr[-1000:]}')
    print(f'p1_history_bars {name}: PASS')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    parser.add_argument('--report', type=Path, action='append', default=[])
    args = parser.parse_args()
    browser = args.browser or find_browser()
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_history_bars_', dir=target, ignore_cleanup_errors=True) as temp:
        work = Path(temp)
        run(browser, work, 'synthetic', synthetic())
        for i, report in enumerate(args.report, 1):
            data = json.loads(re.search(r'<script[^>]+id="report"[^>]*>(.*?)</script>', report.read_text(encoding='utf-8'), re.S)[1])
            run(browser, work, f'report-{i}', data, real=True)


if __name__ == '__main__':
    main()
