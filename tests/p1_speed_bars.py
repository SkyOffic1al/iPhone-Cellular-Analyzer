"""Check throughput bars and exact record selection in offline Edge/Chromium."""

import argparse
from html import unescape
from pathlib import Path
import re
import subprocess
import tempfile

from p0_metrics import BASE, ROOT, find_browser, fixture as metrics_fixture
from report_assets import page


HOUR = 3_600_000
ANCHOR = BASE - BASE % HOUR


def fixture():
    data = metrics_fixture()
    data['info'].update(capture=ANCHOR + 8 * HOUR, internet='pdp_ip4')
    data['usage'] = [[ANCHOR, 'pdp_ip4', 1000, 2000], [ANCHOR + 3 * HOUR, 'pdp_ip4', 1500, 2800]]
    data['nrhist'] = sorted(data['nrhist'] + [[end, 816707, 1000, 10, *([0] * 11)]
                                             for end in (ANCHOR + 1000, ANCHOR + 3 * HOUR)])
    data['speed'] = [[ANCHOR + t, seconds, rx_bytes, tx_bytes, rx, tx]
                     for t, seconds, rx_bytes, tx_bytes, rx, tx in [
        (100, 1.7, 60, 14, 60, 14),
        (700, .65, 321, 28, 100, 28),
        (1800, .3, 72, 26, 72, 26),
        (2350, .5, 0, 0, 0, 0),
        (3700, 1.6, 40, 81, 40, 81),
        (5650, .4, 0, 25, None, 25),
        (15000, .24, 350, 167, 350, 167),
        (18000, .24, 250, 120, 250, 120),
        (200000, 1, 0, 0, 0, 0),
        (600000, 1.5, 9, 5, 9, 5),
        (610000, .9, 19, 22, 19, 22),
    ]]
    return data


CHECKS = r"""
const check=(ok,label)=>{if(!ok)throw Error(label)};
const mid=(a,b)=>(a+b)/2;
const pointAt=(r,x,y)=>{
 const rect=r.plot.getBoundingClientRect();
 return {clientX:rect.left+x,clientY:rect.top+y,pointerId:1};
};
const click=(r,x,y)=>{view.drag={id:1};view.up(r,pointAt(r,x,y))};
const pixel=(r,x,y)=>{
 const ctx=r.cv.getContext('2d'),scale=ctx.getTransform().a;
 return String(ctx.getImageData(Math.floor(x*scale),Math.floor(y*scale),1,1).data);
};
const recordAt=(r,offset)=>r.show.find(p=>p.t===ANCHOR+offset);
const markFor=(r,p)=>r.marks.find(m=>m.record===p);

function exact(r){
 const zero=r.y({v:0}),first=recordAt(r,100),second=recordAt(r,700),stopped=recordAt(r,2350);
 const m=markFor(r,first),x=view.x(ANCHOR+450),gap=view.x(ANCHOR+3150),y=mid(m.y1,zero);
 check(r.plot.dataset.scale==='raw'&&r.marks.length===r.show.length,`${r.key}: keep sparse overlapping records`);
 check(m.x1===view.x(first.t)&&m.x2===view.x(first.end)&&m.y1===r.y(first)&&m.y2===zero,
  `${r.key}: original time width and filled height from the zero axis`);
 check(pixel(r,x,y)!==pixel(r,gap,y)&&view.find(r,x,y)===first,`${r.key}: visible, selectable bar interior`);
 check(!view.find(r,gap,y)&&!view.find(r,x,m.y1-3),`${r.key}: no hit in time gap or above bar`);
 const z=markFor(r,stopped),zx=mid(z.x1,z.x2);
 check(z.y1===zero&&pixel(r,zx,zero+1)!==pixel(r,gap,zero+1)&&view.find(r,zx,zero+1)===stopped,
  `${r.key}: zero rate has its own colored, selectable baseline mark`);
 check(!view.find(r,zx,zero-3),`${r.key}: zero does not invent a positive bar`);
 const sameX=view.x(ANCHOR+950),sameY=mid(zero,r.y(first));
 click(r,sameX,sameY);
 check(view.target===second,`${r.key}: topmost overlapping bar wins the first click`);
 view.openSelected();
 check(dlg.open&&browsing.records[browsing.index]===second&&dlg.textContent.includes('321'),
  `${r.key}: details retain original row and bytes`);
 dlg.close();
 click(r,sameX,sameY);
 check(view.target===first,`${r.key}: repeated click selects the other overlapping record`);
 view.release();
 const boundary=Timeline.pick(r.marks,view.x(first.end),y,first.end);
 check(boundary?.record===recordAt(r,1800)&&boundary.alternatives===1,`${r.key}: shared edge belongs only to the next record`);
 if(r.key==='rx')check(!view.find(r,view.x(ANCHOR+5800),zero+1),'missing receive rate is not a zero-rate bar');
}

function grouped(r){
 const zero=r.y({v:0}),peak=recordAt(r,15000),m=markFor(r,peak),x=mid(m.x1,m.x2),y=mid(m.y1,zero);
 const gap=view.x(ANCHOR+35000),stopped=recordAt(r,200000),z=markFor(r,stopped);
 check(r.plot.dataset.scale==='grouped'&&m.group.high===peak&&m.records.includes(peak),`${r.key}: original dense maximum and membership`);
 check(m.y1===r.y(peak)&&m.y2===zero&&m.x2-m.x1<=1.001&&Math.abs(x-view.x((peak.t+peak.end)/2))<=.5,
  `${r.key}: grouped bar retains original height and a narrow mark at the real interval`);
 check(pixel(r,x,y)!==pixel(r,gap,y)&&!view.find(r,gap,y),`${r.key}: grouped bar leaves large actual gap blank`);
 click(r,x,y);
 check(view.target===peak&&view.t>=peak.t&&view.t<peak.end&&$('selectedItem').textContent.includes('条原记录'),
  `${r.key}: clicking inside the dense peak pins an original record and covered time`);
 view.release();
 check(pixel(r,mid(z.x1,z.x2),zero+1)!==pixel(r,gap,zero+1)&&view.find(r,mid(z.x1,z.x2),zero+1)===stopped,
  `${r.key}: grouped zero is distinguishable from missing coverage`);
 const low=recordAt(r,600000),lowMark=markFor(r,low),lx=mid(lowMark.x1,lowMark.x2);
  const ly=mid(lowMark.y1,lowMark.y2);
  check(lowMark.y1===r.y(low)&&lowMark.y2-lowMark.y1<=1&&view.find(r,lx,ly)===low&&pixel(r,lx,ly)!==pixel(r,gap,ly),
   `${r.key}: the painted minimum marker selects its own original row`);
}

try{
 const original=JSON.stringify(raw.speed);
 for(const route of ['wireless','performance']){
  history.replaceState(null,'','#'+route);render();switchKeys(['rx','tx']);
  const lanes=view.rows;
  check(lanes.length===2,'both throughput lanes available on '+route);
  view.set([ANCHOR,ANCHOR+6500]);
  lanes.forEach(exact);
  view.set([ANCHOR+450,ANCHOR+2950]);
  for(const r of lanes){
   const p=recordAt(r,100),m=markFor(r,p);
   check(m.x1===0&&m.x2===view.x(p.end)&&view.find(r,0,mid(m.y1,m.y2))===p,'clipping preserves original identity');
  }
  view.set([ANCHOR,ANCHOR+3*3600000]);
  lanes.forEach(grouped);
  theme();lanes.forEach(grouped);theme();
 }
 check(JSON.stringify(raw.speed)===original,'drawing and selecting do not change source data');
 document.documentElement.dataset.speedBarsResult='pass';
}catch(e){document.documentElement.dataset.speedBarsError=e.stack}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    browser = parser.parse_args().browser or find_browser()
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    hook = '<script>window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.speedBarsError=e?.stack||String(_);</script>'
    html = (page(fixture())
            .replace('<script type="application/json"', hook + '<script type="application/json"', 1)
            .replace('</body>', f'<script>const ANCHOR={ANCHOR};{CHECKS}</script></body>', 1))
    with tempfile.TemporaryDirectory(prefix='p1_speed_bars_', dir=target, ignore_cleanup_errors=True) as work:
        path = Path(work) / 'speed-bars.html'
        path.write_text(html, encoding='utf-8')
        cmd = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking',
               '--disable-component-update', '--host-resolver-rules=MAP * ~NOTFOUND',
               '--no-first-run', '--disable-sync', '--window-size=1280,920', '--virtual-time-budget=2000',
               f'--user-data-dir={Path(work) / "edge"}', '--dump-dom', path.as_uri()]
        result = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    error = re.search(r'data-speed-bars-error="([^"]*)"', result.stdout)
    if error or 'data-speed-bars-result="pass"' not in result.stdout:
        raise SystemExit(unescape(error[1]) if error else result.stderr[-2000:])
    print('p1_speed_bars: PASS')


if __name__ == '__main__':
    main()
