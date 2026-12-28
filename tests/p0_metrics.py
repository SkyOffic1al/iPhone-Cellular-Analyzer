"""Run offline frontend regressions in local Chromium/Edge (Python stdlib only).

Usage: python tests/p0_metrics.py [--browser PATH] [--report GENERATED_HTML]
Each optional report adds a real-data smoke test for connections and coverage.
"""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from report_assets import page as report_page


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
BASE = 1700000000000


def fixture():
    t = BASE

    def flow(at, rtt, dns, tls, duration):
        return [at, "nr_sa_sub6", "TCP", "good", rtt, dns, 0, tls, duration,
                0, 0, 0, 0, 0, 0, None, None, None, None, None, None, "A001", None, None]

    def snap(at, sim, name, rat, b, ch):
        return [int(at), sim, name, rat, b, ch, None, None, None, "001-01", None,
                None, at, "kBaseband", None]

    return {
        "info": {"capture": t + 20000, "时区偏移分钟": 480},
        "flow": [flow(t, 19, 0, None, 97), flow(t, 32, 68, 55, 273),
                 flow(t, 0, 4294967295, None, None), flow(t + 10, 0, 7, 42, 8),
                 flow(t + 10000, 99, None, 0, 100)],
        "signal": [[t - 1, 1, "NR", -95, None, -10, None],
                   [t - 1, 2, "NR", -83, 13, -7, None],
                   [t - 1, 1, "LTE", -85, 10, -5, -50],
                   [t + 1, 1, "NR", -90, 8, -9, None]],
        "snap": [snap(t-400, 1, "X01", "NR", 5, 2450), snap(t-200, 1, "X02", "NR", 5, 2460),
                 snap(t-200, 2, "X06", "NR", 5, 2990), snap(t, 1, "X03", "NR", 5, 2470),
                 snap(t, 1, "X04", "NR", 5, 2480), snap(t+0.5, 1, "X03", "NR", 5, 2470),
                 snap(t+10, 2, "X07", "NR", 5, 2999), snap(t+200, 1, "X02", "NR", 5, 2460),
                  snap(t+201, 1, "X02", "NR", 5, 2460), snap(t+350, 1, "X05", "LTE", 5, 2460)],
        "speed": [[t - 1000, 2, 10, 20, 1, 4], [t + 500, 3, 100, 200, 9, 8],
                  [t + 4900, 1, 0, 10, 0, 3], [t + 6000, 1, 0, 0, None, 0],
                  [t + 7000, 0, 10, 10, 1000, 1000]],
        "pcc": [[t, "NR", None, None, 100, 10], [t, "NR", 202, 20, 200, 20]],
        "batches": [[t, 2, 1, "不同"], [t, 3, 2, "相同"]],
        "nrhist": [[t, 816707, 500, *([0] * 12)]],
        "state": [[t, 1, 2, 200], [t + 200, 1, 0, 200], [t + 400, 0, 2, 150],
                  [t + 500, 2, 0, 150]],
        "acct": [[t + 200, 400, 0, 200, 0, 0, 0, 0, 200],
                 [t + 500, 300, 0, 150, 0, 0, 0, 0, 150]],
    }


def metrics_fixture():
    data = fixture()
    data['info']['internet'] = 'pdp_ip4'
    data['usage'] = [[BASE - 1000, 'pdp_ip4', 1000, 2000],
                     [BASE + 7500, 'pdp_ip4', 1200, 2240]]
    data['nrhist'].append([BASE + 1000, 816707, 2000, 10, *([0] * 11)])
    return data


JS = r"""
const equal=(actual,expected,label)=>{
 if(JSON.stringify(actual)!==JSON.stringify(expected))throw Error(`${label}: got ${JSON.stringify(actual)}; wanted ${JSON.stringify(expected)}`);
};
const ok=(condition,label)=>{if(!condition)throw Error(label)};
const page=name=>{history.replaceState(null,'','#'+name);render();renderStats()};
const value=key=>document.querySelector(`[data-key="${key}"] b`).textContent;
const note=key=>document.querySelector(`[data-key="${key}"] em`).textContent;
const selectTable=key=>{$('which').value=key;$('which').onchange()};
const selectMetric=key=>{$('statKey').value=key;$('statKey').onchange()};
const quantiles=()=>[...document.querySelectorAll('#metrics .vitals strong')].map(e=>e.textContent);
const setRange=(a,b)=>{view.set([a,b]);renderStats()};
const rowAt=(k,i)=>rows(k)[i];

async function synthetic(t){
 page('performance');setRange(t-1000,t+1000);
 equal(quantiles(),['19','19','25.5','32','32'],'same median in top and detail statistics');
 ok($('scopeTotals').textContent.includes('25.5'),'summary median');
 equal(rows('stat')[0].slice(2,9),[5,3,32,99,99,3,7],'full-pack label and subset differ');
 selectTable('flow');
 const invalidCell=document.querySelectorAll('#grid tbody tr')[2].cells[5];
 equal(invalidCell.textContent,'无效','flow sentinels in main table');
 equal(document.querySelector('#grid tbody tr').cells[5].textContent,'0','explicit zero in main table');
 const create=URL.createObjectURL,click=HTMLAnchorElement.prototype.click;let exported;
 try{URL.createObjectURL=blob=>{exported=blob;return 'blob:test'};HTMLAnchorElement.prototype.click=()=>{};csv()}
 finally{URL.createObjectURL=create;HTMLAnchorElement.prototype.click=click}
 ok((await exported.text()).includes('"4294967295"'),'CSV preserves raw DNS');
 document.querySelectorAll('#grid tbody tr')[0].querySelector('button').click();
 const flowRead=()=>['rtt','dns','duration','tls'].map(value);
 equal(flowRead(),['19 ms','0 ms','97 ms','—'],'first summary reads only its own row');
 view.zoom(1.6);equal(flowRead(),['19 ms','0 ms','97 ms','—'],'zoom retains row identity');
 view.set([t+4000,t+6000]);ok($('selectedItem').textContent.includes('选区外'),'offscreen lock retained');
 setRange(t-1000,t+1000);equal(flowRead(),['19 ms','0 ms','97 ms','—'],'returning to range restores exact row');
 switchKeys(current().keys.filter(k=>k!=='rtt'));equal(value('dns'),'0 ms','removing primary lane retains row');
 view.openSelected();equal(browsing.records[browsing.index].r,rowAt('flow',0),'hidden primary detail');
 step(1);equal(['dns','duration','tls'].map(value),['68 ms','273 ms','55 ms'],'same time next row');
 step(1);equal(['dns','duration','tls'].map(value),['无效','—','—'],'invalid and missing never backfill');
 ok(dlg.textContent.includes('原值 4294967295'),'raw sentinel in details');dlg.close();
 switchKeys([...current().keys,'rtt']);view.pin(t,null);
 equal(value('rtt'),'—','empty time-only cursor does not choose arbitrary ties');
  ok(/3 条同(?:等|样)接近/.test(note('rtt')),'same-time candidate count');
  view.open(view.rows.find(r=>r.key==='dns'));
  ok(dlg.open && /3 条[^。]*接近/.test(dlg.textContent), 'ambiguous detail reports the three candidates');
  const choices=[...dlg.querySelectorAll('.neighbors button')].filter(button=>button.querySelector('time')?.textContent===clock(t));
  equal(choices.map(button=>button.querySelector('b').textContent),['0 ms','68 ms','无效'],'all tied DNS records are individually selectable');
  choices[1].click();equal(value('dns'),'68 ms','choosing tied row');dlg.close();

 selectMetric('rx');setRange(t,t+7500);
 equal(quantiles(),['0','0','1','9','9'],'equal-weight speed percentiles');
 const weight=$('speedWeight');weight.value='duration';weight.onchange();
 equal(quantiles(),['0','0','9','9','9'],'duration-weighted speed percentiles');
 ok($('metrics').textContent.includes('选区 7.5 秒 · 观测区间并集 5.5 秒 · 有效且无重叠 4 秒 · 重叠 0.5 秒 · 单条缺值 1 秒 · 空档 2 秒'),'clipped union and ambiguity accounting');
 equal(statData.entries,[{v:0,weight:1000},{v:1,weight:500},{v:9,weight:2500}],'weights retain original rates');
 const distribution=$('distribution');distribution.onpointermove({clientX:distribution.getBoundingClientRect().left+47});
 ok($('statRead').textContent.includes('秒'),'histogram in duration units');
 selectMetric('rtt');ok(!$('speedWeight'),'point measurements never offer duration weights');
 const covering=closestRecords(sourceRecords([{t:0,end:10},{t:2,end:4},{t:10,end:15}]),5);
 equal(covering.map(p=>p.t),[0],'earlier covering interval remains visible');
 equal(closestRecords(sourceRecords([{t:0,end:10},{t:10,end:15}]),10).map(p=>p.t),[10],'half-open interval edge');
 equal(weightedQuantile([{v:1,weight:3},{v:9,weight:3}],6,.5),5,'exact half weighted median');
 const duplicates=intervalCoverage([{t:0,end:500,v:1},{t:0,end:500,v:1}],0,600);
 equal([duplicates.observed,duplicates.ambiguous,duplicates.valid],[500,500,0],'duplicate coverage counts only once');
 equal(percent(rowAt('nrhist',0)),null,'empty denominator emits no numeric reading');
 equal(rowAt('acct',0).slice(9,11),[200,0],'state integration uses actual start, even before first transition');
 equal(rowAt('acct',1).slice(9,11),[null,null],'state integration rejects contradictory overlaps');
 const normal=[{t:0,end:100,v:2,next:1},{t:99,end:200,v:1,next:0}];
 equal(stateCheck(normal,200,200),[100,'边界重叠 1 ms'],'state 2 reported duration survives a one-ms boundary');
 equal(stateCheck([normal[0],{...normal[1],v:0}],200,200)[0],null,'reject wrong state at one-ms boundary');
 equal(stateCheck([normal[0],{...normal[1],t:98}],200,200)[0],null,'reject overlap beyond one ms');
 equal(stateCheck([{...normal[0],next:2},{...normal[1],v:2}],200,200)[0],200,'never double count a repeated state-2 endpoint');
 equal(rowAt('config',0)[2],undefined,'ambiguous batch association stays blank');
 equal(uniqueNearest([[1],[1],[0]],x=>x[0],5,new Set()),[0],'unique nearer record wins after a tie');

 page('wireless');setRange(t-1000,t+1000);switchKeys([...new Set([...current().keys,'rssi','band','upbw','upfreq'])]);
  $('statRat').value='LTE';$('statRat').onchange();
  ok($('scopeTotals').textContent.includes('LTE 功率中位数')&&$('scopeTotals').textContent.includes('-85'),'selected RAT also controls median cards');
  $('statRat').value='NR';$('statRat').onchange();
  setRange(t-1000,t+1000);
 locateRecord('radio',rowAt('radio',0));
 equal(['rs','sn','rq','rssi'].map(value),['-95 dBm','—','-10 dB','—'],'radio lock honors SIM and RAT, missing SNR stays blank');
 ok(note('rs').includes('SIM 1 · NR'),'locked identity in readout');
 locateRecord('radio',rowAt('radio',1));
 equal(['rs','sn','rq'].map(value),['-83 dBm','13 dB','-7 dB'],'same-time other SIM uses own row');
 equal(value('band'),'n5','cross-source nearest uses compatible subscription');
 ok(note('band').includes('服务小区 · SIM 2 · NR · +11 ms'),'cross-source name and signed time delta');
 locateRecord('config',rowAt('config',0));
 equal(['bw','freq','upbw','upfreq'].map(value),['10 MHz','100 MHz','—','—'],'configuration locates exact PCC row without borrowing uplink');
 equal(rows('snap').length,raw.snap.length,'all snapshots retained');
 equal(rows('snap').filter(r=>r[15]==='组内组合不一致').length,3,'same timestamp and precise near records retained as ambiguous group');
 equal(rows('hops').map(r=>[r[1],r[2],r[8]]),[['X01','X02',1],['X06','X07',2],['X02','X05',1]],'independent SIM transitions and no bridging over ambiguous group');
  const transitions=[...$('matrix').querySelectorAll('button:not([data-empty])')];
  equal(transitions.reduce((count,button)=>count+Number(button.textContent),0),3,'matrix shows all three independent channel changes');
  const sameChannel=transitions.find(button=>button.dataset.x==='n5:2460'&&button.dataset.y==='B5:2460');
  equal(sameChannel?.textContent,'1','matrix treats equal channel numbers on different RATs separately');
  sameChannel.click();
  ok(dlg.open && dlg.querySelector('.neighbors button b')?.textContent==='X02 → X05','matrix cell opens the exact cross-RAT change');
  dlg.close();

 page('diagnostics');ok($('quality')&&anchors().findIndex(a=>a[0]==='quality')+1===anchors().findIndex(a=>a[0]==='coverage'),'quality before coverage');
}

function realReport(){
 page('performance');
 const byKey=k=>view.rows.find(r=>r.key===k);
 for(const p of byKey('rtt').show){
  view.pin(p.t,p);
  for(const [key,index] of [['rtt',4],['dns',5],['duration',8],['tls',7]]){
   const track=byKey(key),v=p.r[index];
   ok(track.active?.r===p.r,'connection field belongs to another row: '+key);
   const expected=v==null?'—':v===4294967295||v<0?'无效':v+' ms';
   equal(value(key),expected,'same-row value: '+key);
  }
 }
 view.release();
 selectMetric('rx');const weight=$('speedWeight');weight.value='duration';weight.onchange();
 ok(statData.weight>=0&&statData.weight<=view.w,'real archive produces bounded speed coverage');
 page('wireless');page('diagnostics');
}

(async()=>{
 try{await (MODE==='synthetic'?synthetic(BASE):realReport());document.documentElement.dataset.p0Status='pass'}
 catch(e){document.documentElement.dataset.p0Status='fail';document.documentElement.dataset.p0Error=e.stack}
})();
"""


def find_browser():
    for name in ("msedge", "chromium", "google-chrome", "chrome"):
        if executable := shutil.which(name):
            return executable
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        if env in os.environ:
            for path in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
                candidate = Path(os.environ[env]) / path
                if candidate.is_file():
                    return str(candidate)
    raise SystemExit("No Chromium or Edge found; use --browser PATH")


def run(browser, work, data, mode):
    # Separate script catches syntax/runtime failures in the production script.
    hook = "<script>window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.p0Error=e?.stack||String(_);</script>"
    checks = (f"<script>const MODE='{mode}',BASE={BASE};"
              + JS + "</script>")
    html = (report_page(data)
            .replace('<script type="application/json"', hook + '<script type="application/json"', 1)
            .replace("</body>", checks + "</body>", 1))
    report = work / f"p0_metrics_{mode}.html"
    report.write_text(html, encoding="utf-8")
    cmd = [browser, "--headless=new", "--disable-gpu", "--disable-background-networking",
           "--no-first-run", "--disable-sync", "--window-size=1280,920", "--virtual-time-budget=3000",
           f"--user-data-dir={work / ('edge-' + mode)}", "--dump-dom", report.as_uri()]
    completed = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=60)
    error = re.search(r'data-p0-error="([^"]*)"', completed.stdout)
    if error or 'data-p0-status="pass"' not in completed.stdout:
        raise SystemExit(f"{mode} failed: {error[1] if error else completed.stderr[-2000:]}")
    print(f"p0_metrics {mode}: PASS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser")
    parser.add_argument("--report", type=Path, action="append", default=[])
    args = parser.parse_args()
    browser = args.browser or find_browser()
    target = ROOT / "target"
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="p0_metrics_", dir=target, ignore_cleanup_errors=True) as work:
        run(browser, Path(work), metrics_fixture(), "synthetic")
        for i, report in enumerate(args.report, 1):
            html = report.read_text(encoding="utf-8")
            data = json.loads(re.search(r'<script[^>]+id="report"[^>]*>(.*?)</script>', html, re.S)[1])
            run(browser, Path(work), data, f"report-{i}")


if __name__ == "__main__":
    main()
