"""Exercise the offline statistics plots in local Chromium/Edge.

Usage: python tests/p1_distribution.py [--browser PATH] [--report GENERATED_HTML]
An optional --report (repeatable) checks real data using an independently built page.
"""

import argparse
import html
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from p0_metrics import BASE, JS as P0_JS, ROOT, find_browser, fixture, metrics_fixture
from report_assets import page


def distribution_fixture():
    t = BASE
    data = fixture()
    data['info']['capture'] = t + 200000
    data['info']['internet'] = 'pdp_ip4'
    data['usage'] = [[t, 'pdp_ip4', 1000, 2000], [t + 115000, 'pdp_ip4', 4100, 5300]]
    data['nrhist'].append([t + 50200, 816707, 50210, 10, *([0] * 11)])
    values = [0] * 54 + [.001] * 10 + [.02] * 10 + [.3] * 10 + [1.7] * 10 + [3] * 5 + [160]
    data['speed'] = [[t + i * 1000, 1, 0, 0, v, v] for i, v in enumerate(values)]
    data['signal'] = sorted(data['signal'] + [
        [t + 2, 1, 'NR', -3276.8, -3, -6, None],
        [t + 3, 1, 'NR', -90, 8, -9, None],
        [t + 4, 1, 'NR', -91, 0, None, None],
        *[[t + 50000 + i, 1, 'NR', -100 + i % 7, 1 + i % 5, -12 + i % 4, None]
          for i in range(63)],
        *[[t + 50100 + i, 1, 'NR', -105, 0, -13, None] for i in range(22)],
    ])
    return data


JS = r"""
const ok=(condition,label)=>{if(!condition)throw Error(label)};
const equal=(value,expected,label)=>ok(JSON.stringify(value)===JSON.stringify(expected),`${label}: got ${JSON.stringify(value)}, wanted ${JSON.stringify(expected)}`);
const page=name=>{history.replaceState(null,'','#'+name);render();renderStats()};
const setRange=(a,b)=>{view.set([a,b]);renderStats()};
const coverTrack=key=>{
  const input=$('overviewScope');
  ok([...input.options].some(option=>option.value===key),`real report exposes ${key} coverage`);
  select('overviewScope',key);
  document.querySelector('#chart .allBtn').click();renderStats();
  const samples=tracks[key].pts;
  const bounds=[samples[0].t,samples.reduce((end,p)=>Math.max(end,p.end),samples[0].end)];
  equal([view.a,view.b],bounds,`${key} statistics cover the full actual track`);
};
const select=(id,value)=>{const input=$(id);input.value=value;input.dispatchEvent(new Event('change',{bubbles:true}))};
const read=(id='statRead')=>$(id).textContent;
const pairCount=(n,rat='')=>new RegExp(`${rat ? rat+' · ' : ''}\\b${n} 条(?:同条)?有效配对`).test(read('heatLabel'));
const key=(canvas,name,readout='statRead')=>{$(canvas).onkeydown(new KeyboardEvent('keydown',{key:name,cancelable:true}));return read(readout)};
const bins=()=>{
 const values=[key('distribution','Home')];
 for(let i=0;i<80;i++){
  const next=key('distribution','ArrowRight');
  if(next===values.at(-1))return values;
  values.push(next);
 }
 throw Error('Could not traverse histogram bins');
};
const countOf=record=>Number(record.match(/· ([\d.]+) (?:条|秒) \//)?.[1]);
const quantiles=()=>[...document.querySelectorAll('#metrics .vitals strong')].map(e=>e.textContent);

function verifyTicks(){
 const draws=[];
 const native=CanvasRenderingContext2D.prototype.fillText;
 CanvasRenderingContext2D.prototype.fillText=function(text,x,y,...rest){
  if(['distribution','ecdf'].includes(this.canvas.id)&&y===this.canvas.clientHeight-31){
   const half=this.measureText(text).width/2;
   draws.push([this.canvas.id,x-half,x+half,this.canvas.clientWidth]);
  }
  return native.call(this,text,x,y,...rest);
 };
 try{drawStats()}finally{CanvasRenderingContext2D.prototype.fillText=native}
 for(const name of ['distribution','ecdf']){
  const axis=draws.filter(d=>d[0]===name);
  ok(axis.length>1,`${name} has legible numeric x ticks`);
  for(let i=0;i<axis.length;i++){
   const [,left,right,width]=axis[i];
   ok(left>=0&&right<=width&&(i===0||left>=axis[i-1][2]+7),name+' x ticks overlap or clip');
  }
 }
}

function synthetic(t){
 page('performance');select('statKey','rx');setRange(t,t+100000);
 equal(quantiles(),['0','0','0','3','160'],'P0 quantiles are preserved');
 ok(read('dist-basis').includes('正值对数')&&read('dist-basis').includes('全选区有效记录 100 条'),'full-range automatic log axis and denominator');
 equal(read('dist-zero'),'零值 54 条 · 54%','separate zero mass');
 $('dist-zero').click();ok(read().includes('54 条 / 100 条'),'zero detail');
 const logBins=bins();
 ok(logBins.includes('[0.001, 0.002) Mbps · 10 条 / 100 条 · 10%'),'exact log boundary at 0.001');
 ok(logBins.includes('[0.02, 0.05) Mbps · 10 条 / 100 条 · 10%'),'exact log boundary at 0.02');
 ok(logBins.at(-1).includes('[100, 200) Mbps · 1 条'),'peak stays in the last bin');
 equal(logBins.reduce((n,bin)=>n+countOf(bin),0),46,'all nonzero counts, not renormalized');
 equal(key('ecdf','Home'),'≤ 0.001 Mbps · 64 条 / 100 条 · 64%','log ECDF includes zero counts');
 equal(key('ecdf','End'),'≤ 160 Mbps · 100 条 / 100 条 · 100%','ECDF peak and all counts');
 verifyTicks();

 select('dist-scale','linear');
 ok(read('dist-basis').includes('线性'),'explicit linear recovery');
 equal(key('ecdf','Home'),'≤ 0 Mbps · 54 条 / 100 条 · 54%','linear ECDF shows the zero jump');
 ok(bins()[0].includes('[0, 10) Mbps（不含 0） · 45 条'),'linear first bin excludes zero');
 select('dist-scope','tail');
  ok(/右尾 ≥ 1\.7(?:\s*Mbps|（P90，含并列值）)/.test(read('dist-basis'))&&read('dist-basis').includes('起点以下 84%'),'exact cutoff and pre-tail ECDF mass');
 equal(countOf(bins()[0]),15,'first tail bin counts the 10 P90 ties and five larger readings');
 equal(bins().reduce((n,bin)=>n+countOf(bin),0),16,'tail keeps the peak and only tail counts');
 equal(key('ecdf','Home'),'≤ 1.7 Mbps · 94 条 / 100 条 · 94%','tail ECDF stays unconditional');
 select('dist-scope','all');select('dist-scale','log');
 equal(bins(),logBins,'all log bins recover after tail and linear views');

 setRange(t+250,t+99750);select('speedWeight','duration');
 ok(read('dist-basis').includes('有效且无重叠时长 99.5 秒'),'weighted denominator uses clipped time');
 ok(read('dist-zero').startsWith('零值 53.75 秒'),'weighted zero mass uses clipped time');
 ok(bins().at(-1).includes('0.75 秒 / 99.5 秒'),'partial peak interval has its original value and clipped weight');
 equal(bins().reduce((n,bin)=>n+countOf(bin),0),45.75,'all nonzero weighted durations');
 setRange(t,t+2000);
 ok(!read('dist-zero').includes('53.75')&&read('dist-zero').endsWith('100%'),'all-zero range has explicit mass');
 equal(key('ecdf','Home'),'≤ 0 Mbps · 2 秒 / 2 秒 · 100%','all-zero range has a valid ECDF jump');
 ok(!$('distribution').onpointermove,'all-zero range does not draw a nonzero distribution');
 setRange(t+110000,t+115000);
 ok($('dist-zero').hidden&&$('dist-scope').querySelector('[value="tail"]').disabled&&!$('ecdf').onpointermove,'empty selection is not plotted');

 page('wireless');setRange(t-10,t+10);
 select('statKey','sn');
 ok($('dist-scale').querySelector('[value="log"]').disabled,'mixed signs remain available on a linear axis');
 ok(read('dist-heading').includes('样本点图'),'small sample uses dots');
 ok(key('distribution','Home').startsWith('-3 dB'),'negative value enters the point plot');
 ok(read('dist-zero').startsWith('零值 1 条'),'valid radio zero stays separate');
  ok(pairCount(4,'NR'),'RSRP and SNR pair filter');
 ok(key('density','Home','heatLabel').includes('RSRP -91 dBm · SNR 0 dB'),'same-time other row did not fill SNR');
 ok(key('density','ArrowRight','heatLabel').includes('2 / 4 条配对'),'repeated exact coordinates retain counts');
 ok(!$('dist-legend').textContent,'small paired sample has no false density');
 select('dist-pair','rs-rq');
  ok(pairCount(4,'NR'),'RSRP and RSRQ may pair when SNR is missing');
 ok(key('density','Home','heatLabel').includes('RSRP -95 dBm · RSRQ -10 dB'),'uses the two raw values from the same row');
 select('dist-pair','rq-sn');
  ok(pairCount(4,'NR'),'RSRQ and SNR may pair when RSRP is invalid');
 ok(key('density','End','heatLabel').includes('RSRQ -6 dB · SNR -3 dB'),'negative exact paired data preserved');
 select('statRat','LTE');
  ok(pairCount(1,'LTE'),'joint plot follows RAT and retains pair choice');
 select('statRat','NR');
 setRange(t+50000,t+50003);
  ok(pairCount(4),'joint capture follows range boundaries');
 setRange(t+50000,t+50200);
  ok(pairCount(85),'dense joint count range');
 ok(read('dist-legend').includes('每格配对记录数')&&read('dist-legend').includes('空白 0'),'numeric joint color legend');
 ok(key('density','Home','heatLabel').includes('配对')&&read('heatLabel').includes('['),'joint cell reports half-open data ranges');
 const oldColor=getComputedStyle($('density')).getPropertyValue('--dist-heat-4');
 theme();
 ok(oldColor!==getComputedStyle($('density')).getPropertyValue('--dist-heat-4'),'joint palette follows the active theme');
 ok($('density').clientWidth<=$('metrics').clientWidth,'joint canvas fits the card');
}

function real(){
  page('performance');coverTrack('rx');select('statKey','rx');
 ok(statData.weight>100&&statData.values[0]===0&&statData.values.at(-1)>1,'report has real zero and positive rates');
 ok(read('dist-basis').includes('正值对数'),'report full downlink chooses a logarithmic axis');
 const all=bins(), part=all.reduce((n,bin)=>n+countOf(bin),0);
 const zeros=statData.values.filter(v=>v===0).length;
 equal(part+zeros,statData.weight,'report log bins plus zeros account for every valid sample');
 ok(Math.max(...all.map(countOf))/statData.weight<.90,'report downlink is not collapsed into a nearly 100% first bin');
 ok(key('ecdf','End').includes(`${statData.weight} 条 / ${statData.weight} 条 · 100%`),'real ECDF reaches 100% at the peak');
 select('dist-scope','tail');
 ok(read('dist-basis').includes('右尾 ≥')&&bins().at(-1)===all.at(-1),'real tail includes the same peak bin');
 select('speedWeight','duration');
 ok(statData.weight>0&&statData.weight<=view.w&&read('dist-basis').includes('有效且无重叠时长'),'duration weighting persists in tail view');
  page('wireless');coverTrack('rs');select('dist-pair','rs-rq');
 ok(read('heatLabel').includes('NR')&&read('dist-legend').includes('每格配对记录数'),'real NR joint plot with a numeric legend');
}

try{
 if(MODE==='real')real();else synthetic(BASE);
 document.documentElement.dataset.p1Status='pass';
}catch(error){document.documentElement.dataset.p1Status='fail';document.documentElement.dataset.p0Error=error.stack}
"""


def run(browser, work, name, data, size, mode, check=JS):
    hook = "<script>window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.p0Error=e?.stack||String(_);</script>"
    body = (page(data)
            .replace('<script type="application/json"', hook + '<script type="application/json"', 1)
            .replace('</body>', f'<script>const MODE={mode!r},BASE={BASE};{check}</script></body>', 1))
    report = work / f'{name}.html'
    report.write_text(body, encoding='utf-8')
    args = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking', '--no-first-run',
            '--disable-sync', f'--window-size={size}', '--virtual-time-budget=3000',
            f'--user-data-dir={work / ("edge-" + name)}', '--dump-dom', report.as_uri()]
    result = subprocess.run(args, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    status = 'data-p0-status="pass"' if check is P0_JS else 'data-p1-status="pass"'
    error = re.search(r'data-p0-error="([^"]*)"', result.stdout)
    if result.returncode or error or status not in result.stdout:
        raise SystemExit(f'{name} failed: {html.unescape(error[1]) if error else result.stderr[-2000:]}')
    print(f'p1_distribution {name}: PASS')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    parser.add_argument('--report', action='append', type=Path, default=[])
    args = parser.parse_args()
    browser = args.browser or find_browser()
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_distribution_', dir=target, ignore_cleanup_errors=True) as work:
        there = Path(work)
        run(browser, there, 'desktop', distribution_fixture(), '1280,920', 'synthetic')
        run(browser, there, 'narrow', distribution_fixture(), '480,900', 'synthetic')
        run(browser, there, 'p0-compatibility', metrics_fixture(), '1280,920', 'synthetic', P0_JS)
        for i, report in enumerate(args.report, 1):
            source = report.read_text(encoding='utf-8')
            data = json.loads(re.search(r'<script[^>]+id="report"[^>]*>(.*?)</script>', source, re.S)[1])
            run(browser, there, f'real-{i}', data, '1280,920', 'real')


if __name__ == '__main__':
    main()
