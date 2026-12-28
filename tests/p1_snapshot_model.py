"""Offline snapshot model checks: python -B tests/p1_snapshot_model.py [--report PATH]..."""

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
    def snap(dt, sim=1, cell='X01', rat='NR', band=78, channel=623328, scs=1, bwp=3, gscn=7742):
        return [BASE + int(dt), sim, cell, rat, band, channel, 100, scs, gscn, '001-01',
                bwp, 17, BASE + dt, 'kClientRefresh', None]

    snapshots = [snap(100), snap(100.3), snap(400, cell='X02'), snap(650, cell='X03', channel=627264),
                 snap(1000.8, cell='X03'), snap(1001.7, cell='X04'), snap(1100, cell='X03'),
                 snap(1300, cell='X03'), snap(1500.9, cell='X03'), snap(1501.95, cell='X04'),
                 snap(1700, cell='X04'), snap(1900, cell='X04', channel=None), snap(2200, cell='X04'),
                 snap(2500, sim=None, cell='U01'), snap(2700, cell='X04'), snap(3000, cell='X05', band=1),
                 *[snap(i, cell='X04') for i in (3100, 3300, 3600, 3800, 4000, 4200, 4400, 4600, 4800,
                                                5000, 5300, 305300)],
                 snap(3500, cell='X04', rat='WCDMA'), snap(800, sim=2), snap(150, sim=2),
                 *[snap(i, sim=4, cell='X41', channel=channel) for i, channel in
                   [(0, 623328), (10, 4294967295), (20, 623328), (30, 623328)]]]
    configs = [{}, {}, {'cell': 'X22'}, {'cell': 'X22'}, {'cell': 'X22', 'scs': None},
               {'cell': 'X22', 'bwp': 4294967295}, {'cell': 'X22'}, {'cell': 'X22', 'bwp': 1},
               {'cell': 'X22'}, {'cell': 'X22', 'gscn': None}, {'cell': 'X22'},
               {'cell': 'X22', 'gscn': 7743}, {'cell': 'X22', 'gscn': 7743, 'bwp': 0},
               {'cell': 'X22', 'gscn': 7743, 'bwp': 0}, {'cell': 'X22', 'gscn': 7743, 'scs': '1', 'bwp': 0},
               {'cell': 'X22', 'gscn': 7743, 'bwp': -1}, {'cell': 'X22', 'gscn': 7743, 'scs': 1.5, 'bwp': 0},
               {'cell': 'X22', 'gscn': 7743, 'scs': 5, 'bwp': 0}]
    for dt, fields in zip((0, 10, 20, 30, 40, 50, 60, 60.5, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160), configs):
        snapshots.append(snap(1_000_000 + dt, sim=3, **{'cell': 'X21', **fields}))
    raster_edges = [3, 7498, 7499, 22255, 22256, 26639, 26640, 31634, 33802, 33804, 41637, 41638]
    invalid_gscn = [1000000, None, '7742', 7742.5, -1, 0, 1, 2, 31635, 33801, 33805, 41636, 41639, 4294967295]
    for i, gscn in enumerate(raster_edges + invalid_gscn):
        for dt in (20 * i, 20 * i + 10):
            snapshots.append(snap(1_100_000 + dt, sim=5, cell='X51', gscn=gscn))
    for dt, gscn in [(0, 7742), (10, 7742), (10.5, 7743), (20, 7742), (30, None), (40, 7742),
                     (50, 7742), (50.5, 1000000), (60, 7742), (70, 7742)]:
        snapshots.append(snap(1_200_000 + dt, sim=6, cell='X61', gscn=gscn))

    return {
        'info': {'capture': BASE + 1_200_100, 'dataSim': 1},
        'snap': snapshots[::-1],
        'event': [[BASE + 3700, '制式切换', 'LTE', 'NR → LTE', 'sig.1'],
                  [BASE + 3900, '蜂窝停机', '', '', 'cm.2'],
                  [BASE + 4100, '蜂窝停机', '', '', 'cm.1'],
                  [BASE + 4300, '日志中断', '', '', '统一日志']],
        'changes': [[BASE + 5200, 'NR', 'LTE', 2]],
        'so': [[BASE + dt, sub, '0x0', 0, 'kNoData', '', 'false'] for dt, sub in [(4500, 1), (4900, 2)]],
        'reg': [[BASE + 4700, 1, 0, None, 'NotRegistered', '已校时']],
        'reporting': [[BASE + 5400, 1, False], [BASE + 300000, 1, True]],
        'pcc': [[BASE + i, 'NR5G', 3350.04, 100, 3350.04, 100] for i in (100, 400)],
    }


JS = r"""
const D=buildTables(),tracks={};
function track(key,src,pick){
 tracks[key]={key,src,records:D[src][3].filter(r=>Number.isFinite(r[0])).map(r=>({t:r[0],r,key,v:pick(r)}))};
}
for(const [key,col] of Object.entries({band:3,channel:4,cell:1}))track(key,'snap',r=>r[col]);
track('scs','snap',snapshotScsValue);
track('bwp','snap',snapshotBwpValue);
for(const [key,col] of Object.entries({upfreq:2,upbw:3,freq:4,bw:5}))track(key,'pcc',r=>pccValue(r[col]));
track('net','event',r=>r[1]);track('cc','carrier',r=>r[4]);track('rs','radio',r=>qmiRsrp(r[2]));
const stable=JSON.stringify([raw,tracks]),result=SnapshotTimeline.build(tracks);
const ok=(value,why)=>{if(!value)throw Error(why)};
const equal=(actual,expected,why)=>ok(JSON.stringify(actual)===JSON.stringify(expected),
 `${why}: ${JSON.stringify(actual)} != ${JSON.stringify(expected)}`);
const ranges=(key,sub,offset=BASE)=>result[key].spans.filter(s=>s.sim===sub).map(s=>[s.start-offset,s.end-offset]);
equal(JSON.stringify([raw,tracks]),stable,'source data and tracks unchanged');
ok(Object.getPrototypeOf(result)===Object.prototype,'plain result');
equal(Object.keys(result),['band','channel','cell','scs','bwp'],'only identified snapshot tracks are modeled');
for(const [key,{spans}] of Object.entries(result)){
 const records=new Set(tracks[key].records);
 for(const [i,s] of spans.entries()){
  ok(s.start===s.from.t&&s.end===s.to.t&&s.start<s.end&&(!i||spans[i-1].start<=s.start),`${key}: ordered and bounded`);
  ok(records.has(s.from)&&records.has(s.to)&&s.from.key===key&&s.to.key===key,`${key}: original track objects`);
  ok(s.value===s.from.v&&s.value===s.to.v&&Boolean(s.label),`${key}: exact value and label`);
  ok(s.sim===s.from.r[13]&&s.sim===s.to.r[13]&&s.rat===wirelessRat(s.from.r[2])&&
   s.rat===wirelessRat(s.to.r[2]),`${key}: both endpoints in the identified scope`);
  ok(s.count===2&&s.runCount>=s.count&&s.runStart<=s.start&&s.runEnd>=s.end,`${key}: adjacent and run evidence`);
 }
}
if(MODE==='synthetic'){
 equal(ranges('band',1),[[100,400],[400,650],[1100,1300],[1300,1500],[1500,1501],[1501,1700],
  [3100,3300],[3800,4000],[4800,5000],[5000,5300],[5300,305300]],'same band across cells or channel changes, scoped barriers');
 equal(ranges('channel',1),ranges('band',1).filter(([a])=>a!==400),'channel also requires the same channel in the same band');
 equal(ranges('cell',1),ranges('channel',1).filter(([a])=>a!==100&&a!==1500),'cell also requires the same combination');
 equal(ranges('cell',2),[[150,800]],'other subscription is independent');
 equal(ranges('band',4),[[20,30]],'invalid channel is a break even in the band track');
 const first=result.band.spans.find(s=>s.sim===1);
 equal([first.count,first.runCount,first.runStart-BASE,first.runEnd-BASE],[2,4,100,650],'coherent sub-ms rows count once each in the run');
 ok(first.from.r===D.snap[3].find(r=>snapshotTimes.get(r)===BASE+100.3),'last record of the earlier batch anchors the span');
 equal(ranges('scs',3,BASE+1e6),[[0,10],[20,30],[50,60],[60,70],[100,110],[110,120]],
  'SSB spacing breaks for its own missing value, across cells and when the synchronization context changes');
 equal(ranges('bwp',3,BASE+1e6),[[0,10],[20,30],[30,40],[110,120],[120,130],[150,160]],
  'only the raw BWP code, with absence and conflict respected');
 const scsAt=dt=>tracks.scs.records.find(p=>p.t===BASE+1e6+dt);
 for(const dt of [130,150,160])equal(scsAt(dt).v,null,`reject invalid SCS code at ${dt}`);
 equal(scsAt(130).r[7],30,'chart validity checks leave the existing table reading intact');
 ok(result.bwp.spans.some(s=>s.sim===3&&s.value===0&&s.label==='原码 0'),'reported zero code is not an invented value');
 const validEdges=[3,7498,7499,22255,22256,26639,26640,31634,33802,33804,41637,41638];
 for(const key of ['scs','bwp']){
  equal(result[key].spans.filter(s=>s.sim===5).map(s=>s.from.r[6]),validEdges,
   `${key}: globally numbered GSCN boundaries and special cases only`);
  equal(ranges(key,6,BASE+1_200_000),[[60,70]],`${key}: missing, invalid and conflicting GSCN batches break the run`);
  equal(tracks[key].records.filter(p=>p.r[13]===5&&p.r[6]===1000000&&p.v!=null).length,2,
   `${key}: invalid GSCN only affects spans, not actual readings`);
 }
 ok(result.cell.spans.some(s=>s.sim===5&&s.from.r[6]===1000000),'GSCN does not affect cell spans');
 equal(Object.keys(SnapshotTimeline.build({cell:tracks.cell})),['cell'],'present track keys alone are modeled');
}else if(MODE.startsWith('incomplete')){
 ok(Object.values(result).every(({spans})=>!spans.length),'unlocated log or snapshot loss leaves all spans empty');
}else{
 for(const [key,{spans}] of Object.entries(result))ok(spans.length>0,`${key}: real-data spans`);
 ok(result.cell.spans.some(s=>s.end-s.start>=295000&&s.rat==='NR'&&s.label.startsWith('X')),
  'sparse same-source observations can still have matching endpoints');
}
document.documentElement.dataset.snapshotResult=Object.entries(result).map(([key,{spans}])=>
 `${key}=${spans.length}`).join(' ');
"""


def run(browser, folder, data, mode, label):
    payload = json.dumps(data, ensure_ascii=False).replace('<', r'\u003c')
    hook = 'window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.snapshotError=e?.message||String(_);'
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
    error = re.search(r'data-snapshot-error="([^"]*)"', completed.stdout)
    result = re.search(r'data-snapshot-result="([^"]*)"', completed.stdout)
    if error or not result:
        raise SystemExit(f'{label}: {unescape(error[1]) if error else completed.stderr[-2000:]}')
    print(f'p1_snapshot_model {label}: PASS ({result[1]})')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    parser.add_argument('--report', action='append', type=Path, default=[], help='local report; may be repeated')
    args = parser.parse_args()
    browser = args.browser or find_browser()
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_snapshot_model_', dir=target, ignore_cleanup_errors=True) as folder:
        folder = Path(folder)
        data = fixture()
        run(browser, folder, data, 'synthetic', 'synthetic')
        for source in ['unified_logs', 'unified_cell_snapshot']:
            data['quality'] = {'sources': [{'id': source, 'status': 'partial'}]}
            run(browser, folder, data, f'incomplete-{source}', source)
        for i, path in enumerate(args.report):
            report = re.search(r'<script[^>]+id="report"[^>]*>(.*?)</script>', path.read_text(encoding='utf-8'), re.S)
            run(browser, folder, json.loads(report[1]), f'report-{i}', path.name)


if __name__ == '__main__':
    main()
