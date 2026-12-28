"""Offline StateTimeline model checks: python -B tests/p1_state_model.py [--report PATH]."""

import argparse
from html import unescape
import json
from pathlib import Path
import re
import subprocess
import tempfile

from p0_metrics import BASE, ROOT, find_browser
from report_assets import read


def fixture():
    t = BASE
    events, changes = [], []

    def event(dt, name, rat, detail, source):
        events.append([t + dt, name, rat, detail, source])

    def switch(dt, before, after, sim, source=None):
        changes.append([t + dt, before, after, sim])
        event(dt, '制式切换', after, f'{before} → {after}', source or f'sig.{sim}')

    for dt, before, after, sim in [
        (1000, 'NR', 'LTE', 1), (1000, 'NR', 'LTE', 1), (9000, 'LTE', 'NR', 1),
        (2000, 'NR', 'LTE', 2), (8000, 'LTE', 'NR', 2),
        (90_000, 'NR', 'LTE', 1), (100_000, 'LTE', 'NR', 1),
        (120_000, 'NR', 'LTE', 1), (120_000, 'GSM', 'LTE', 1),
        (140_000, 'LTE', 'NR', 1), (160_000, 'NR', 'LTE', 1),
        (170_000, 'LTE', 'NR', 1), (180_000, 'NR', 'LTE', 1),
    ]:
        switch(dt, before, after, sim)
    switch(150_000, 'NR', 'GSM', None, 'sig.mav5.2.1')
    switch(185_000, 'LTE', 'NR', 1, 'sig.nr.1')
    switch(190_000, 'LTE', 'NR', 1)
    changes.extend([[t + 200_000, 'NR', 'LTE', 3], [t + 210_000, 'LTE', 'NR', 3]])

    for dt, rat, sim in [(1015, 'LTE', 1), (9015, 'NR', 1), (2015, 'LTE', 2), (8015, 'NR', 2),
                         (90_015, 'LTE', 1), (100_015, 'NR', 1), (220_000, 'LTE', 1), (221_000, 'NR', 1)]:
        event(dt, '语音注册', rat, f'Vo{rat}', f'call.{sim}')
    event(105_000, '语音注册', 'NR', 'VoNR', 'call.3.1')
    event(95_000, 'IMS 注册快照', 'LTE', 'NotRegistered None', '5wi.ctr.1')
    event(1020, 'IMS 注册快照', 'LTE', 'Registered Voice+Sms', '5wi.ctr.1.1')
    event(9020, 'IMS 注册快照', 'NR', 'Registered Voice+Sms', '5wi.ctr.1.1')
    for dt, rat, mode in [(1025, 'LTE', 'FDD'), (9025, 'NR', 'TDD'),
                          (110_000, 'NR', 'TDD'), (111_000, 'NR', 'TDD')]:
        event(dt, '双工模式', rat, mode, '5wi.sd.1')

    for dt, before, after, iface in [(300, 100, 20, 'iftype 5'), (40_783, 20, 100, 'iftype 5'),
                                     (300, 100, 50, 'pdp_ip0'), (400, 50, 20, 'pdp_ip0'),
                                     (600, 70, 0, 'pdp_ip0'), (700, 0, 20, 'pdp_ip0'),
                                     (350, 20, 100, 'pdp_ip1'), (550, 100, 20, 'pdp_ip1'),
                                     (450, 50, 20, 'iftype 6'),
                                     (50_000, 100, 20, 'iftype 5'), (70_000, 20, 100, 'iftype 5'),
                                     (140_000, 100, 50, 'iftype 5'), (170_000, 50, 100, 'iftype 5')]:
        event(dt, '链路评分变化', '', f'{before} → {after}', f'symptomsd netepochs {iface}')
    for dt, rat, before, after, source in [(300, 'NR', 5, 4, 'sig.nr.1'), (600, 'NR', 4, 5, 'sig.nr.1'),
                                           (700, 'NR', 5, 3, 'sig.nr.1'), (9500, 'NR', 3, 4, 'sig.nr.1'),
                                           (310, 'LTE', 2, 3, 'sig.mav5.2'), (610, 'LTE', 3, 4, 'sig.mav5.2'),
                                           (605, 'NR', 5, 2, 'sig.nr.3')]:
        event(dt, '信号等级变化', rat, f'{before} → {after}', source)
    event(165_000, '日志中断', '', '统一日志不可用', '统一日志')
    event(60_000, '设备重启', '', '', '统一日志')
    event(50_000, '小区注册快照', 'LTE', 'C01', 'cm.mdl.1')
    event(100, '互联网数据状态', 'LTE', '指示=5G, 活跃=1', 'symptomsd netepochs Internet')
    event(200, '互联网数据状态', 'NR', '指示=5G, 活跃=1', 'symptomsd netepochs Internet')
    event(300, '蜂窝状态', '', 'LQM=20, RRC=1, INTF=1', 'symptomsd netepochs eLQM')

    def so(dt, sim, mode, code, available='true'):
        return [t + dt, sim, '0x1000', code, mode, '', available, t + dt + .2]

    return {
        'info': {'capture': t + 222_000, 'dataSim': 1, 'voiceSim': 1},
        'changes': changes[::-1],
        'event': events[::-1],
        'so': [so(1017, 1, 'kLTE', 1), so(9018, 1, 'kNR', 38),
               so(5000, 2, 'kNoData', 0, 'false'),
               so(90_017, 1, 'kLTE', 1), so(95_000, 1, 'kNoData', 0, 'false'), so(100_018, 1, 'kNR', 38),
               so(171_000, 1, 'kNR', 38), so(181_000, 1, 'kNoData', 0, 'false'),
               so(181_000, 1, 'kLTE', 1), so(191_000, 1, 'kNR', 38),
               so(219_000, 1, 'kLTE', 1), so(220_000, 1, 'kNR', 38)][::-1],
        'reg': [[t + dt, 1, code, '5G', None, '已校时', t + dt] for dt, code in [(1590, 1), (9590, 38)]],
        'signal': [[t + i, 1, 'NR', -95, 4, -12, None] for i in (10, 100_000)],
        'reporting': [[t + 230, 1, False], [t + 104_000, 1, True]],
    }


JS = r"""
const D=buildTables(), tracks={};
for(const [key,table] of Object.entries({changes:'changes',voice:'voice',services:'so',reg:'registration',
                                        link:'link',duplex:'duplex',net:'event',signal:'radio'})){
 const records=D[table][3].filter(r=>key!=='services'||r[4]!=='kNoData');
 tracks[key]={key,records:records.map(r=>({t:r[0],end:r[0],r,key}))};
}
const stable=JSON.stringify(raw),result=StateTimeline.build(tracks);
const equal=(actual,expected,why)=>{
 if(JSON.stringify(actual)!==JSON.stringify(expected))throw Error(`${why}: ${JSON.stringify(actual)} != ${JSON.stringify(expected)}`);
};
const ok=(value,why)=>{if(!value)throw Error(why)};
const lanes=(key,label)=>result[key]?.lanes.filter(l=>l.label.includes(label))||[];
const spans=(key,label='')=>lanes(key,label).flatMap(l=>l.spans);
const bounds=(key,label)=>spans(key,label).map(s=>[s.start-BASE,s.end-BASE,s.value]);
equal(JSON.stringify(raw),stable,'raw unchanged');
equal(Object.getPrototypeOf(result),Object.prototype,'plain result');
ok(!('signal' in result),'unadapted track absent');
for(const [key,{lanes}] of Object.entries(result)){
 const points=lanes.flatMap(l=>l.points),records=tracks[key].records;
 equal(points.length,records.length,`${key}: no record lost or duplicated`);
 const references=new Set(points.map(x=>x.p));
 ok(records.every(p=>references.has(p)),`${key}: original references`);
 for(const l of lanes){
  ok(l.points.length&&['band','step','event'].includes(l.kind)&&typeof l.unit==='string','lane contract');
  ok(l.points.every((x,i)=>typeof x.transition==='boolean'&&(!i||l.points[i-1].p.t<=x.p.t)),'sorted points');
  ok(l.spans.every((s,i)=>s.end>s.start&&s.start===s.from.t&&s.end===s.to.t&&s.explicit===false&&
    references.has(s.from)&&references.has(s.to)&&(!i||l.spans[i-1].end<=s.start)),'ordered bounded spans with native endpoints');
 }
}
if(MODE==='synthetic'){
 equal(bounds('changes','SIM 1'),[[1000,9000,'LTE'],[90000,100000,'LTE'],[170000,180000,'NR']],
  'adjacency, same-time duplicates, conflicts, missing scope, reboot, different source');
 equal(bounds('changes','SIM 2'),[[2000,8000,'LTE']],'other SIM independent');
 equal(bounds('changes','SIM 3'),[],'flattened rows with no category mirror');
 equal(bounds('changes','订阅未标'),[],'legacy suffix does not prove identity');
 equal(lanes('changes','SIM 1').flatMap(l=>l.points).filter(x=>x.p.t===BASE+1000).length,2,'duplicates remain separate points');
 ok(lanes('changes','SIM 1').flatMap(l=>l.points).filter(x=>x.p.t===BASE+120000).every(x=>!x.transition),'conflict has no proven transition');
 equal(bounds('voice','SIM 1'),[[1015,9015,'VoLTE']],'voice needs matched adjacent changes; intervening IMS loss breaks');
 equal(bounds('voice','SIM 2'),[[2015,8015,'VoLTE']],'voice subscriptions separate');
 equal(bounds('voice','IMS'),[],'IMS snapshots are not voice modes');
 equal(bounds('services','SIM 1'),[[1017,9018,'LTE']],'hidden own no-data breaks even at an endpoint; foreign no-data does not');
 equal(bounds('reg','SIM 1'),[],'Powerlog remains snapshots');
 equal(bounds('duplex','SIM 1'),[[1025,9025,'FDD']],'switch-aligned duplex only');
 equal(bounds('link','蜂窝接口类型'),[[300,40783,20],[40783,50000,100],[70000,140000,100]],
  'score continuity through sparse signal, but not across reboot or log interruption');
 equal(bounds('link','pdp_ip0'),[[300,400,50],[600,700,0]],'zero preserved; mismatch breaks');
 equal(bounds('link','pdp_ip1'),[[350,550,100]],'different cellular interface');
 equal(bounds('link','NR · SIM 1'),[[300,600,4],[600,700,5]],'signal step cannot cross RAT departure');
 equal(bounds('link','LTE · SIM 2'),[[310,610,3]],'signal levels are separate from scores');
 equal(bounds('net','互联网数据状态'),[],'Internet notifications lack subscription');
 ok(lanes('net','其他网络通知').some(l=>l.kind==='event'&&l.points.some(x=>x.p.r[1]==='小区注册快照')),'other events remain discrete');
}else if(MODE==='incomplete'){
 ok(Object.keys(result).every(key=>spans(key).length===0),'source reports an unlocated interruption');
}else{
 ok(spans('changes').some(s=>s.end-s.start===11873&&s.value==='LTE'),'12-25 LTE interval');
 ok(spans('link','链路评分').some(s=>s.end-s.start===40483&&s.value===20),'12-25 score 20 interval');
 ok(spans('link','LTE · SIM 2').some(s=>s.end-s.start===4000&&s.value===5),'12-25 LTE level 5 interval');
 ok(spans('voice').some(s=>s.end-s.start===11861&&s.value==='VoLTE'&&s.from.r[4]==='call.2'),'12-25 voice interval');
 ok(spans('services').some(s=>s.end-s.start===11858&&s.value==='LTE'&&s.from.r[1]===2),'12-25 bearer interval');
 equal(spans('voice','IMS').length,0,'12-25 IMS snapshots');
}
document.documentElement.dataset.stateModel='pass';
"""


def run(browser, folder, data, mode):
    payload = json.dumps(data, ensure_ascii=False).replace('<', r'\u003c')
    hook = "window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.stateError=e?.message||String(_);"
    html = ('<!doctype html><meta charset="utf-8">'
            f'<script type="application/json" id="report">{payload}</script>'
            f'<script>{hook}</script><script>const schema={read("schema.json")};'
            f'{read("model.js")}\nconst MODE={json.dumps(mode)},BASE={BASE};\n{JS}</script>')
    path = folder / f'{mode}.html'
    path.write_text(html, encoding='utf-8')
    command = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking',
               '--no-first-run', '--disable-sync', f'--user-data-dir={folder / (mode + "-edge")}',
               '--dump-dom', path.as_uri()]
    completed = subprocess.run(command, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    error = re.search(r'data-state-error="([^"]*)"', completed.stdout)
    if error or 'data-state-model="pass"' not in completed.stdout:
        raise SystemExit(f'{mode}: {unescape(error[1]) if error else completed.stderr[-2000:]}')
    print(f'p1_state_model {mode}: PASS')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    parser.add_argument('--report', type=Path, help='12-25 report for the real-data check')
    args = parser.parse_args()
    browser = args.browser or find_browser()
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_state_model_', dir=target, ignore_cleanup_errors=True) as folder:
        folder = Path(folder)
        data = fixture()
        run(browser, folder, data, 'synthetic')
        data['quality'] = {'sources': [{'id': 'unified_logs', 'status': 'partial'}]}
        run(browser, folder, data, 'incomplete')
        if args.report:
            html = args.report.read_text(encoding='utf-8')
            report = re.search(r'<script[^>]+id="report"[^>]*>(.*?)</script>', html, re.S)
            run(browser, folder, json.loads(report[1]), 'report')


if __name__ == '__main__':
    main()
