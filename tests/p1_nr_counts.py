"""Check NR histogram window counts and navigation in local Edge/Chromium.

Usage: python -B tests/p1_nr_counts.py [--browser PATH] [--report HTML ...]
"""

import argparse
from html import unescape
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

from p0_metrics import BASE, ROOT, find_browser, fixture
from report_assets import page


def expected_counts(rows):
    def valid(row, start, end):
        weights = row[start:end]
        return (len(weights) == end - start and type(row[2]) in (int, float) and row[2] > 0
                and all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in weights)
                and sum(weights) > 0)
    return [sum(valid(row, lo, hi) for row in rows) for lo, hi in [(3, 15), (3, 9), (9, 15)]]


def synthetic():
    data = fixture()
    zero = [0] * 6
    weak = [10, 0, 0, 0, 0, 0]
    strong = [0, 0, 0, 0, 0, 30]
    data['nrhist'] = [
        [BASE - 14000, 816707, 2000, *weak, *zero],
        [BASE - 10000, 816707, 2000, *zero, *strong],
        [BASE - 7000, 816707, 2000, *zero, *zero],
        [BASE - 4000, 816707, 2000, None, 0, 0, 0, 40, 0, *weak],
        [BASE, 816707, 2000, 0, 10, 0, 0, 0, 10, 0, 0, 0, 0, -1, 0],
        [BASE + 4000, 816707, 2000, *weak, *strong],
    ]
    data['energy'] = [[BASE - 16000, 86400, 'BB', 0, 0, 4000, 4, '原始'],
                      [BASE + 4000, 86400, 'BB', 0, 0, 5000, 5, '原始']]
    return data


CHECKS = r"""
const ok=(test,label)=>{if(!test)throw Error(label)};
const eq=(a,b,label)=>ok(JSON.stringify(a)===JSON.stringify(b),`${label}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`);
const routeTo=name=>{history.replaceState(null,'','#'+name);render();renderStats()};
const mode=name=>{const input=$('binMode');input.value=name;input.dispatchEvent(new Event('change'))};
const selectFullRange=()=>document.querySelector('#chart .allBtn').click();
const lane=()=>view.rows.find(r=>r.key==='histnr');
const markedLike=(marks,list,label)=>{
 const stacks=marks.filter(m=>!m.locator),set=new Set(stacks.map(m=>m.record));
 ok(stacks.length===list.length&&set.size===list.length&&list.every(p=>set.has(p)),label);
 ok(marks.every(m=>set.has(m.record)),label+' (locators also refer to a shown window)');
};
const keyboard=key=>lane().plot.dispatchEvent(new KeyboardEvent('keydown',{key,cancelable:true}));
const countText=n=>fmt(n)+' 窗';
const scopeCount=()=>[...$('scopeTotals').querySelectorAll('div')].find(el=>el.querySelector('.hint')?.dataset.title==='NR 分档').querySelector('b').textContent;
const detailBins=()=>[...dlg.querySelectorAll('.binValues b')].map(el=>el.textContent);
const indexList=list=>list.map(p=>rows('nrhist').indexOf(p.r));

function verifyCount(expected){
 const r=lane();
 eq(r.lab.textContent,countText(expected),'timeline lane count');
 eq(r.b.textContent,countText(expected),'inspector count');
 eq(r.shownRecords.length,expected,'browsable count');
 markedLike(r.marks,r.shownRecords,'timeline marks use the same original windows');
 if(route==='wireless'){
  eq(document.querySelector('#overview .badge').textContent,`RSRP · ${expected} 有效窗`,'navigator count');
  markedLike(view.nav.marks,r.shownRecords,'navigator marks use the same original windows');
 }else eq(scopeCount(),countText(expected),'diagnostic scope count');
}

function syntheticChecks(){
 routeTo('wireless');selectFullRange();
 const [idle,conn,empty,partialIdle,partialConn,mixed]=rows('nrhist');
 const original=JSON.stringify(rows('nrhist'));
 for(const [name,expected] of Object.entries({all:[0,1,5],idle:[0,4,5],conn:[1,3,5]})){
   mode(name);selectFullRange();verifyCount(expected.length);eq(indexList(lane().shownRecords),expected,'valid members: '+name);
 }
 pick();ok(dlg.querySelector('[value="histnr"]').parentElement.textContent.includes('仅连接档 · 3 有效窗'),'track picker count follows the mode');dlg.close();
 const p=r=>tracks.histnr.byRow.get(r);
 const navMark=view.nav.marks.find(m=>m.record===p(conn));
 ok(navMark,'navigator shows exact connection window');
 const box=view.nav.box.getBoundingClientRect();
 const e={clientX:box.left+(navMark.x1+navMark.x2)/2,clientY:box.top+(navMark.y1+navMark.y2)/2};
 view.nav.move(e);ok(view.nav.tip.textContent.includes('100.0%'),'navigator hover uses connection weights');
 view.nav.drag={a:view.a,b:view.b};view.nav.up(e);
 ok(view.lock&&view.target===p(conn),'navigator pins its visible original record');
 mode('idle');ok(!view.lock&&!view.target&&view.nav.tip.hidden,'invalidated lock and tooltip clear after mode switch');
 ok(!$('selectedItem').querySelector('strong'),'inspector clears invalid selected record');
 mode('conn');selectFullRange();view.pin(p(partialIdle).t,p(partialIdle));
 ok(!lane().hit.hidden&&lane().b.textContent.endsWith('0.0%'),'complete selected side keeps a true zero reading');
 view.openSelected();eq(indexList(browsing.records),[1,3,5],'selected detail list follows mode');
 eq(detailBins(),['100.0%','0.0%','0.0%','0.0%','0.0%','0.0%'],'original selected side distribution');
 step(1);ok(view.target===p(mixed),'detail next skips unavailable and zero-weight windows');dlg.close();
 mode('all');ok(view.lock&&view.target===p(mixed)&&lane().b.textContent.endsWith('75.0%'),'valid lock is retained and readout recalculated');
 mode('idle');ok(view.lock&&view.target===p(mixed)&&lane().b.textContent.endsWith('0.0%'),'switching changes the pinned reading without changing identity');
 keyboard('ArrowLeft');ok(view.target===p(partialConn)&&!lane().hit.hidden,'keyboard resolves a complete idle side when connection is invalid');
 keyboard('Enter');eq(indexList(browsing.records),[0,4,5],'track details and arrow keys share the mode list');dlg.close();view.release();

 view.set([p(conn).end,p(conn).end+2000]);mode('all');
 eq(lane().lab.textContent,countText(0),'touching boundary and zero-weight range do not count');
 keyboard('Enter');ok(dlg.textContent.includes('所选时段无有效窗口'),'empty-range details explain validity');
 $('nearest').click();ok(lane().shownRecords.includes(view.target)&&view.target!==p(empty),'nearest navigation only uses valid windows');view.release();
 browseUnit('nrhist');eq(tableState.data.length,6,'raw table retains every row');
 locate(tableState.data.indexOf(partialIdle));
 ok(!view.lock&&dlg.textContent.includes('分档权重不完整')&&!dlg.querySelector('.neighbors'),'incomplete raw detail stays traceable without pinning');
 eq(detailBins(),Array(6).fill('—'),'missing weights never synthesize percentages');
 ok(dlg.querySelector('.facts').textContent.includes('40'),'reported raw weight is retained');dlg.close();
 locate(tableState.data.indexOf(empty));eq(detailBins(),Array(6).fill('—'),'zero denominator has no percentages');dlg.close();
 eq(JSON.stringify(rows('nrhist')),original,'mode switches do not mutate raw evidence');

  routeTo('diagnostics');mode('conn');selectFullRange();renderStats();verifyCount(3);
 view.set([p(partialConn).t,p(partialConn).end]);mode('conn');
 eq(scopeCount(),countText(0),'diagnostic range with no valid connection weights');
 mode('idle');eq(scopeCount(),countText(1),'diagnostic count immediately follows active mode and selection');
 view.pin(p(partialConn).t,p(partialConn));
 routeTo('wireless');eq($('binMode').value,'idle','mode follows NR history across pages');
 mode('conn');routeTo('diagnostics');ok(!view.lock&&!view.target,'mode switch also clears an invalid pin on the other page');
}

function emptyModeChecks(){
 routeTo('wireless');mode('conn');selectFullRange();verifyCount(0);
 keyboard('Enter');ok(dlg.textContent.includes('当前分组无有效窗口')&&!$('nearest'),'no jump to an invalid window when the entire mode is empty');
 const rawLink=dlg.querySelector('.link');ok(rawLink,'empty mode links to raw evidence');rawLink.click();
 eq(tableState.data.length,2,'raw table is still populated when the mode is empty');
 mode('all');selectFullRange();verifyCount(1);
}

function realChecks(counts){
 for(const name of ['wireless','diagnostics']){
  routeTo(name);
  ['all','idle','conn'].forEach((bin,i)=>{
   mode(bin);
   if(name==='diagnostics'&&counts[i]){
    const source=$('overviewScope');
    ok([...source.options].some(option=>option.value==='histnr'),'diagnostics offers actual NR history coverage');
    source.value='histnr';source.dispatchEvent(new Event('change'));
   }
   selectFullRange();renderStats();verifyCount(counts[i]);
   const list=nrByMode[bin];
   if(list.length)eq([view.a,view.b],[list[0].t,list.reduce((end,p)=>Math.max(end,p.end),list[0].end)],
     `${name}: selection covers the full range of ${bin} windows`);
  });
  const rawCount=rows('nrhist').length;browseUnit('nrhist');
  eq(tableState.data.length,rawCount,'raw table count is independent of mode');
 }
}

try{
 if(EXPECTED)realChecks(EXPECTED);else if(CASE==='idle-only')emptyModeChecks();else syntheticChecks();
 document.documentElement.dataset.nrResult='pass';
}catch(e){document.documentElement.dataset.nrError=e.stack}
"""


def run(browser, work, name, data, expected=None):
    hook = '<script>window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.nrError=e?.stack||String(_);</script>'
    checks = f'<script>const EXPECTED={json.dumps(expected)},CASE={json.dumps(name)};{CHECKS}</script>'
    report = work / f'{name}.html'
    report.write_text(page(data).replace('<script type="application/json"', hook + '<script type="application/json"', 1)
                      .replace('</body>', checks + '</body>', 1), encoding='utf-8')
    cmd = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking', '--no-first-run',
           '--disable-sync', '--host-resolver-rules=MAP * ~NOTFOUND', '--window-size=1280,920',
           '--virtual-time-budget=3000', f'--user-data-dir={work / ("edge-" + name)}', '--dump-dom', report.as_uri()]
    result = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    error = re.search(r'data-nr-error="([^"]*)"', result.stdout)
    if error or 'data-nr-result="pass"' not in result.stdout:
        raise SystemExit(f'{name} failed: {unescape(error[1]) if error else result.stderr[-1000:]}')
    print(f'p1_nr_counts {name}: PASS' + (f' ({"/".join(map(str, expected))})' if expected else ''))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    parser.add_argument('--report', type=Path, action='append', default=[])
    args = parser.parse_args()
    browser = args.browser or find_browser()
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_nr_counts_', dir=target, ignore_cleanup_errors=True) as temp:
        work = Path(temp)
        run(browser, work, 'synthetic', synthetic())
        idle_only = synthetic()
        idle_only['nrhist'] = [idle_only['nrhist'][i] for i in (0, 2)]
        run(browser, work, 'idle-only', idle_only)
        for i, report in enumerate(args.report, 1):
            source = report.read_text(encoding='utf-8')
            data = json.loads(re.search(r'<script[^>]+id="report"[^>]*>(.*?)</script>', source, re.S)[1])
            run(browser, work, f'report-{i}', data, expected_counts(data.get('nrhist', [])))


if __name__ == '__main__':
    main()
