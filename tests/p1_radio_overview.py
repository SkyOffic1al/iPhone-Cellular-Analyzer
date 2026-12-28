"""Check the adaptive wireless overview in local Edge/Chromium with synthetic reports."""

import argparse
from html import unescape
import json
from pathlib import Path
import re
import subprocess
import tempfile

from p0_metrics import BASE, ROOT, find_browser
from report_assets import page


HOUR = 3600000
WEIGHTS = [4, 0, 0, 8, 0, 0, 0, 0, 0, 0, 0, 12]


def fixture(case):
    data = {'info': {'capture': BASE + 24 * HOUR, '时区偏移分钟': 480},
            'speed': [[BASE - 16 * HOUR, 3, 100, 200, 0.1, 0.2]]}
    if case in ('lte', 'mixed'):
        data['signal'] = [[BASE, 1, 'LTE', -110, 5, -15, -80],
                          [BASE + 100, 2, 'LTE', -90, 9, -13, -65],
                          [BASE + 2 * HOUR, 2, 'LTE', -78, 20, -10, -60],
                          [BASE + HOUR, None, 'LTE', -82, 12, -12, -62],
                          [BASE + HOUR, 1, 'LTE', 0, None, None, None],
                          [BASE + HOUR, 1, 'LTE', -32768, None, None, None]]
    if case in ('lte', 'awd', 'mixed'):
        data['ltehist'] = [[BASE - HOUR, 816656, HOUR, *WEIGHTS],
                           [BASE - HOUR, 816657, HOUR, *WEIGHTS[::-1]],
                           [BASE, 816656, HOUR, *([0] * 12)]]
    if case in ('nr', 'mixed'):
        data['nrhist'] = [[BASE - 3 * HOUR, 816707, HOUR, *WEIGHTS]]
    if case == 'nr':
        data['nrhist'] = [[BASE - 3 * HOUR, 816707, HOUR, *WEIGHTS[:6], *([None] * 6)]]
    if case == 'nr-points':
        data['signal'] = [[BASE, 1, 'NR', -105, 8, -14, None]]
        data['extraSignal'] = [[BASE + 5000, -98, -12, 3]]
        data['nrhist'] = [[BASE - HOUR, 816707, HOUR, *([0] * 12)]]
    if case == 'nr-extra':
        data['extraSignal'] = [[BASE, -102, -13, 5], [BASE + HOUR, 0, -10, 0]]
    if case == 'missing':
        data['signal'] = [[BASE, None, 'LTE', -110, None, None, None]]
        data['ltehist'] = [[BASE, 816656, HOUR, *([None] * 12)]]
        data['screen'] = [[BASE - HOUR, True, '原始']]
    if case == 'rsrp-validity':
        # Same-time rows let either RAT's one-point domain show independent
        # valid fields on the RSRP-invalid row without extending the axis.
        data['signal'] = [[BASE, 1, 'LTE', -99, 13, -9, -70],
                          [BASE, 1, 'LTE', 0, 0, -7, -71],
                          [BASE, 1, 'NR', -150, 0, -12, None],
                          [BASE, 1, 'NR', 0, 0, -8, None]]
        data['changes'] = [[BASE + 1200, 'LTE', 'NR', 1]]
    if case in ('zero-only', 'zero-rsrp-with-snr'):
        data['signal'] = [[BASE, 1, 'LTE', 0, 0 if case == 'zero-rsrp-with-snr' else None, None, None]]
    return data


CHECKS = r"""
const check=(condition,label)=>{if(!condition)throw Error(label)};
const eq=(a,b,label)=>check(JSON.stringify(a)===JSON.stringify(b),`${label}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`);
const select=(id,value)=>{const el=$(id);el.value=String(value);el.dispatchEvent(new Event('change'))};
const title=()=>$('overview').querySelector('.overviewName').textContent;
const visibleLegend=()=>[...$('overview').querySelectorAll('.legend3 span')].filter(el=>getComputedStyle(el).display!=='none');
const overviewHelp=()=>$('overview').querySelector('.overviewHelp .hint')?.getAttribute('aria-description')??'';
const pixel=(canvas,x,y)=>{
 const context=canvas.getContext('2d'),scale=context.getTransform().a;
 return [...context.getImageData(Math.floor(x*scale),Math.floor(y*scale),1,1).data];
};
const evt=(mark,time)=>{
 const box=view.nav.box.getBoundingClientRect();
 return {clientX:box.left+(time===undefined?(mark.x1+mark.x2)/2:view.nav.x(time)),clientY:box.top+(mark.y1+mark.y2)/2};
};
const click=e=>{view.nav.drag={a:view.a,b:view.b};view.nav.up(e)};

function lte(){
 eq(title(),'LTE 接收功率测量分布','LTE uses measured RSRP');
 eq($('statRat').value,'LTE','LTE statistics default');
 check((!$('binMode')||$('overviewNrMode').hidden)&&!$('overviewLteMetric'),'measurement chart is independent of AWD controls');
 const [first,second]=view.nav.marks;
 eq(view.nav.marks.length,2,'only bins with explicit valid LTE RSRP');
 eq(first.group.weights,[0,0,1,0,1,0],'bucket edges go to the stronger category');
 eq(second.group.total,1,'sparse valid sample retains its own bar');
 check(second.x2-second.x1>=1&&view.nav.x(BASE+HOUR)>first.x2&&view.nav.x(BASE+HOUR)<second.x1,'sparse bars stay visible and empty bins are blank');
 const nav=view.nav,canvas=nav.box.querySelector('canvas');
 eq(first.group.end-first.group.start,Timeline.grid(nav.start,nav.end,nav.w,zone).step,'the plotted bin uses the display grid width');
 eq(first.group.total,first.group.records.length,'each valid measurement contributes once to the denominator');
 const x=(first.x1+first.x2)/2,y=first.y2-(first.y2-first.y1)*.25;
 check(String(pixel(canvas,x,y))!==String(pixel(canvas,nav.x(BASE+HOUR),y)),'the measurement bar is painted and an empty bin is blank');
 check(visibleLegend().length===6&&visibleLegend().at(-1).textContent.includes('dBm'),'narrow screens retain all measured bins');
 const marks=view.nav.marks;select('pointGroup',1000);eq(view.nav.marks===marks,true,'manual lane grouping leaves global chart alone');
 const e=evt(first,BASE+100);view.nav.move(e);
 check(view.nav.tip.textContent.includes('2 个有效测量点')&&view.nav.tip.textContent.includes('50.0%')&&
  view.nav.tip.textContent.includes('SIM 2')&&view.nav.tip.textContent.includes('QMI'),'hover shows measured denominator, proportions and exact source row');
 check(/(?:不是|非)驻留时长/.test($('overview').textContent),'point percentages keep the residence-time limitation');
 click(e);
 eq(view.target,signalPoints.LTE[1],'click pins matching original measurement');
 eq(view.t,BASE+100,'click keeps measurement timestamp');
 check($('selectedItem').textContent.includes('SIM 2'),'pinned evidence is visible in timeline');
 renderStats();eq(statData.values,[-110,-90],'selected-region statistics use original LTE samples');
 theme();check(view.nav.marks.length===2,'theme redraw preserves populated bins');
 const box=nav.box.getBoundingClientRect(),left={clientX:box.left+nav.w*.25,clientY:box.top+20},
  right={...left,clientX:box.left+nav.w*.40};
 nav.drag={x:nav.pos(left),a:view.a,b:view.b,mode:'new'};nav.move(right);const range=nav.drag.range;nav.up(right);
 eq([view.a,view.b],range,'global drag selects a timeline zoom range');
 eq([nav.start,nav.start+nav.length],[BASE,BASE+2*HOUR],'zoom preserves the full measured LTE extent');
}

async function checkRsrpValidity(){
 const lane=view.rows.find(r=>r.key==='rs');
 const field=name=>view.rows.find(r=>r.key===name).b.textContent;
 const summary=()=>[...$('scopeTotals').querySelectorAll('div:first-of-type b')].map(el=>el.textContent)[0];
 eq(lane.show.map(p=>p.v),[-99,-150],'main RSRP lane excludes zero for LTE and NR without clipping weak power');
 for(const [rat,value] of [['NR',-150],['LTE',-99]]){
  select('overviewRat',rat);
  select('statKey','rs');
  eq(view.nav.marks.flatMap(m=>m.records.map(p=>p.v)),[value],rat+' overview counts only valid RSRP');
  eq(statData.values,[value],rat+' distribution includes only valid RSRP');
  eq(summary(),`${value} dBm`,rat+' summary uses the same valid RSRP');
  check($('dist-zero').hidden,rat+' RSRP zero is not an observed value');
  select('dist-pair','rs-sn');
   check(new RegExp(`${rat} · 1 条(?:同条)?有效配对`).test($('heatLabel').textContent),rat+' excludes invalid RSRP from paired RSRP/SNR');
  select('dist-pair','rq-sn');
   check(new RegExp(`${rat} · 2 条(?:同条)?有效配对`).test($('heatLabel').textContent),rat+' preserves independent RSRQ/SNR pairs');
  select('statKey','sn');
  eq(statData.values,rat==='NR'?[0,0]:[0,13],rat+' preserves measured zero SNR');
  const invalid=rows('radio').find(r=>r[1]===rat&&r[2]===0);
  const p=tracks.sn.byRow.get(invalid);view.pin(p.t,p);
  eq([field('rs'),field('sn')],['—','0 dB'],rat+' synchronized readout retains only valid fields on the same row');
  view.openSelected();check(dlg.querySelector('.facts').textContent.includes('无效（原值 0）'),'detail can trace the original invalid value');dlg.close();
 }
 eventView(0);check(!$('mobility').textContent.includes(' · 0 dBm · '),'event comparisons omit invalid RSRP');
 browseUnit('radio');
 eq(rows('radio').filter(r=>r[2]===0).length,2,'original QMI rows still hold their unmodified values');
 const create=URL.createObjectURL,originalClick=HTMLAnchorElement.prototype.click;let exported;
 try{URL.createObjectURL=blob=>{exported=blob;return 'blob:test'};HTMLAnchorElement.prototype.click=()=>{};csv()}
 finally{URL.createObjectURL=create;HTMLAnchorElement.prototype.click=originalClick}
 const csvText=await exported.text();
 check(csvText.includes('"LTE","0","-7","0","-71","1"')&&csvText.includes('"NR","0","-8","0","","1"'),'CSV retains raw zero power and independent measurements');
}

(async()=>{try{
 history.replaceState(null,'','#wireless');render();document.querySelector('#chart .allBtn').click();renderStats();
 const fallbackSpeed=[BASE-16*HOUR,BASE-16*HOUR+3000];
 const scopes={lte:[BASE,BASE+2*HOUR],mixed:[BASE-4*HOUR,BASE-3*HOUR],nr:fallbackSpeed,
  'nr-points':[BASE,BASE],'nr-extra':[BASE,BASE],awd:[BASE-2*HOUR,BASE-HOUR],
  'rsrp-validity':[BASE,BASE],missing:[BASE-HOUR,BASE],'zero-only':fallbackSpeed,'zero-rsrp-with-snr':[BASE,BASE]};
 eq([view.nav.start,view.nav.start+view.nav.length],scopes[CASE],'wireless navigator uses the active source extent');
 if(CASE==='lte'){
  check(!current().keys.includes('histnr')&&current().keys.includes('rssi'),'LTE-only default uses valid RSSI and drops empty NR lane');
  check(!$('overviewRat'),'LTE-only source switch is unnecessary');
  pick();check(dlg.querySelector('[value="histnr"]')&&!dlg.querySelector('[value="histnr"]').checked,'NR lane remains available');dlg.close();
  lte();
 }else if(CASE==='mixed'){
  eq(title(),'历史 NR 信号强度分布','mixed reports retain historical NR default');
  eq([$('overviewRat').value,$('statRat').value,$('binMode').value],['NR','NR','all'],'mixed controls begin at NR');
   const nav=view.nav,[stack]=nav.marks,record=tracks.histnr.records[0];
   check(nav.marks.length===1&&stack.record===record&&!stack.group,'one stack keeps the entire original NR window');
   eq([stack.x1,stack.x2],[nav.x(record.t),nav.x(record.end)],'stack width follows original window bounds');
   const canvas=nav.box.querySelector('canvas'),x=(stack.x1+stack.x2)/2;
   const sample=document.createElement('canvas').getContext('2d');
   for(const [part,bin] of [[.25,5],[.65,3],[.95,0]]){
    sample.fillStyle=rsColors[bin];sample.fillRect(0,0,1,1);
    eq(pixel(canvas,x,stack.y1+(stack.y2-stack.y1)*part),[...sample.getImageData(0,0,1,1).data],
     `stack paints the whole-window share for bin ${bin}`);
   }
  select('overviewRat','LTE');
  check($('overviewNrMode').hidden,'NR group selector hides on LTE');
  select('statRat','NR');eq($('overviewRat').value,'NR','stats RAT selection also updates overview');
  select('overviewRat','LTE');lte();
 }else if(CASE==='nr'){
  eq(title(),'历史 NR 信号强度分布','NR window-only report keeps NR controls');
   check($('binMode')&&!$('overviewRat')&&!view.nav.marks.length&&$('overview').textContent.includes('无有效窗口'),
    'empty NR mode displays zero plotted windows and remains switchable');
  select('binMode','idle');eq(view.nav.marks.length,1,'valid side plots a window');
  const e=evt(view.nav.marks[0]);view.nav.move(e);check(view.nav.tip.textContent.includes('仅空闲档'),'NR hover keeps original mode');
  click(e);eq(view.target,tracks.histnr.records[0],'NR window click pins original report');
 }else if(CASE==='nr-points'||CASE==='nr-extra'){
  eq(title(),'NR 接收功率测量分布','invalid or absent NR history falls back to points');
  const extra=CASE==='nr-extra';
  eq(view.nav.marks.map(m=>m.records[0].key),[extra?'extraSignal':'rs'],'unlabelled NR points remain separate from subscribed ones');
  check(!current().keys.includes('histnr')&&!$('binMode'),'invalid NR history does not leave an empty default chart');
   const mark=view.nav.marks[0];view.nav.move(evt(mark));
   check(!view.nav.tip.hidden&&(extra?/未标订阅/:/SIM 1/).test(view.nav.tip.textContent),
    'hover identifies the original subscription or explicitly marks it as unknown');
  if(extra)eq(tracks.extraSignal.pts.map(p=>p.v),[-102],'unlabelled NR track also rejects zero RSRP');
 }else if(CASE==='awd'){
  eq(title(),'LTE 原始分档权重','AWD-only LTE falls back to raw numbered buckets');
  eq($('statRat').value,'LTE','AWD also establishes LTE default');
  eq(statData.values,[],'AWD weights never become physical measurements');
  eq(view.nav.marks[0].group.weights,[4,0,0,8,0,0,0,0,0,0,0,12],'original twelve buckets unchanged');
   eq(visibleLegend().map(el=>el.textContent),Array.from({length:12},(_,i)=>`档${i}`),'raw bucket legend uses numbered bins without physical units');
   check(/原始.*权重/.test(overviewHelp()),'overview help identifies raw LTE weights');
  select('overviewLteMetric','lte816657');
  const mark=view.nav.marks[0],e=evt(mark);
  eq(view.nav.marks.length,1,'empty windows excluded and metrics stay separate');
  view.nav.move(e);check(view.nav.tip.textContent.includes('AWD 816657')&&view.nav.tip.textContent.includes('总权重 24')&&
   view.nav.tip.textContent.includes('12 · 50.0%'),'raw hover gives metric, denominator and original bucket weight');
  click(e);eq(view.target,tracks.lte816657.records[0],'AWD click reveals the original window');
 }else if(CASE==='rsrp-validity'){
  eq($('overviewRat').value,'NR','valid NR and LTE samples preserve the NR default');
  await checkRsrpValidity();
 }else if(CASE==='zero-only'||CASE==='zero-rsrp-with-snr'){
  const hasSnr=CASE==='zero-rsrp-with-snr';
  eq(title(),'蜂窝记录覆盖','zero-only RSRP does not create an overview source');
  eq($('statRat')?.value,hasSnr?'LTE':undefined,'only independent measured fields establish a statistics RAT');
  check(!view.nav.marks.length&&!view.rows.find(r=>r.key==='rs').show.length,'no zero power marks in navigator or timeline');
  eq(statData.values,[],'no zero RSRP in selection distribution');
  check(!$('scopeTotals').textContent.includes('0 dBm'),'no synthetic zero power median');
  if(hasSnr){select('statKey','sn');eq(statData.values,[0],'isolated zero SNR remains usable')}
 }else{
  eq(title(),'蜂窝记录覆盖','missing signal evidence yields neutral coverage');
   check(!view.nav.marks.length&&!$('overviewRat')&&!$('binMode')&&!$('statRat')&&!view.nav.frame.hidden,
    'no inferred RAT or signal trace; time navigation remains available');
  const box=view.nav.box.getBoundingClientRect(),x=box.left+view.nav.w*.3,t=view.nav.time(view.nav.w*.3);
  view.set(constrain(BASE,30000));click({clientX:x,clientY:box.top+10});
  check(Math.abs((view.a+view.b)/2-t)<2,'empty overview still centers the timeline by time');
 }
 document.documentElement.dataset.radioResult='pass';
}catch(e){document.documentElement.dataset.radioError=e.stack}})();
"""


def run(browser, work, case):
    hook = '<script>window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.radioError=e?.stack||String(_);</script>'
    checks = f'<script>const CASE={json.dumps(case)},BASE={BASE},HOUR={HOUR};{CHECKS}</script>'
    report = work / f'{case}.html'
    report.write_text(page(fixture(case)).replace('<script type="application/json"', hook + '<script type="application/json"', 1)
                      .replace('</body>', checks + '</body>', 1), encoding='utf-8')
    cmd = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking', '--no-first-run',
           '--disable-sync', '--host-resolver-rules=MAP * ~NOTFOUND', '--window-size=520,920',
           '--virtual-time-budget=2000', f'--user-data-dir={work / ("edge-" + case)}', '--dump-dom', report.as_uri()]
    result = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    error = re.search(r'data-radio-error="([^"]*)"', result.stdout)
    if error or 'data-radio-result="pass"' not in result.stdout:
        raise SystemExit(f'{case} failed: {unescape(error[1]) if error else result.stderr[-1000:]}')
    print(f'p1_radio_overview {case}: PASS')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    args = parser.parse_args()
    browser = args.browser or find_browser()
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_radio_overview_', dir=target, ignore_cleanup_errors=True) as temp:
        for case in ('lte', 'mixed', 'nr', 'nr-points', 'nr-extra', 'awd', 'missing',
                     'rsrp-validity', 'zero-only', 'zero-rsrp-with-snr'):
            run(browser, Path(temp), case)


if __name__ == '__main__':
    main()
