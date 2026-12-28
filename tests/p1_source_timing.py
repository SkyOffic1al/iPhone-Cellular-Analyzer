"""Check source timing against synthetic records in local Chromium/Edge."""

import argparse
import html
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from p0_metrics import BASE, ROOT, find_browser
from report_assets import page


def fixture():
    t = BASE
    counts = [1] * 12
    return {
        'info': {'capture': t + 700000, 'internet': 'pdp_ip4'},
        'signal': [
            [t + 7000, 1, 'NR', -85], [t + 1000, 1, 'NR', -86],
            [t + 3000, 1, 'NR', -87], [t + 3000, 1, 'NR', -88],
            [t + 1500, 1, 'NR', -3276.8, -32768], [t + 1100, 2, 'NR', -89],
            [t + 2100, 2, 'NR', -90], [t + 200, None, 'NR', -91],
            [t + 201, None, 'NR', -92], [t + 1500, 1, 'LTE', -93, 6, -9, -60],
            [t + 101500, 1, 'LTE', -94, 6, -9, -60],
            [t + 201500, 1, 'LTE', -95, 6, -9, -60], [None, 1, 'NR', -96],
        ],
        'extraSignal': [[t + a, -85, 5, -9, t + a] for a in range(9000, 9010)],
        'nrhist': [[t + a, 816707, a, *counts] for a in [10000, 300000, 300000, 300000, 405000]]
        + [[t, 816707, d, *counts] for d in [None, 0]],
        'ltehist': [[t + a, mid, a, *counts] for mid, a in [(816656, 150000), (816657, 75000)]],
        'acct': [[t + d, d, 0, d, 0, 0, 0, 0, d] for d in [25000, 45000]],
        'speed': [[t + a, d, 0, 0, 0, 0] for a, d in [(0, 1.2), (20000, 0.8), (40000, 70)]],
        'power': [[t + d, node, 1000, 1, '已校时'] for d, node in [
            (0, 'BB'), (5000, 'BB'), (1000, 'BB-Voice'), (11000, 'BB-Voice'),
            (2000, 'BB-Pssi'), (22000, 'BB-Pssi'),
        ]],
        'carrier': [[t + d, mid, rat, 78 if rat == 'NR' else 5, 623328, 100, 0]
                    for mid, rat, d in [(816705, 'NR', 0), (816705, 'NR', 0),
                                        (816705, 'NR', 240000), (816705, 'NR', 480000),
                                        (816654, 'LTE', 200), (816654, 'LTE', 10200)]],
        'usage': [[t + d, iface, rx, None, '已校时'] for d, iface, rx in [
            (3000, 'pdp_ip4', 10), (33000, 'pdp_ip4', 11), (7000, 'pdp_ip4', None),
            (1, 'pdp_ip0', 12), (2, 'pdp_ip0', 13), (3, 'pdp_ip0', 14),
        ]],
    }


def multi_fixture():
    data = fixture()
    data['quality'] = {'sources': [{'id': 'powerlog', 'seen': 2, 'accepted': 2}]}
    data['usage'] = [[BASE + d, 'pdp_ip4', rx, None, clock, db] for d, rx, clock, db in [
        (500, 10, '已校时', 1), (10500, 20, '已校时', 1),
        (1000, 10, '已校时', 2), (41000, 20, '已校时', 2),
        (20, 30, '已校时', None), (21, 40, '已校时', None),
        (22, 1, '近似', 1),
    ]]
    return data


def subscription_fixture():
    data = fixture()
    data['signal'] = [
        [BASE + start + i * gap, sim, rat, -85, 8, -10, -60 if rat == 'LTE' else None]
        for sim, rat, start, gap, count in [
            (1, 'NR', 0, 1000, 4), (0, 'NR', 100, 10000, 6),
            (1, 'LTE', 500, 2000, 3), (0, 'LTE', 700, 3000, 3),
            (None, 'NR', 800, 1, 10),
        ]
        for i in range(count)
    ]
    return data


VERIFY = r"""
const check=(condition,label)=>{if(!condition)throw Error(label)};
const timing=(...args)=>SourceTiming.text(...args);
const has=(expected,...args)=>{
 const value=timing(...args);
 check(value.includes(expected),`${args.join('/')} should include ${expected}: ${value}`);
};
const sentence=(value,label)=>check(value!=='原始采样周期未知。'&&/^[^<>。\n]+。$/.test(value),label+': '+value);
const checkAll=()=>{
 for(const src of Object.keys(schema))sentence(timing(src),src);
 for(const {src,key} of Object.values(tracks))sentence(timing(src,key),`${src}/${key}`);
};
function synthetic(){
 has('中位数约 2 秒','radio','rs','NR');
 has('非固定周期','radio','rs','NR');
 has('中位数约 100 秒','radio','rssi');
 has('中位数约 100 秒','radio','rs','LTE');
 has('中位数约 4 秒','radio');
 has('原始采样周期未知','extraSignal');
 has('原始窗长多为 300 秒，最短 10 秒。','nrhist');
 has('150 秒','ltehist','lte816656');
 has('75 秒','ltehist','lte816657');
 has('112.5 秒','ltehist');
 has('35 秒','acct');
 has('区间时长中位数为 1.2 秒','speed','rx');
 has('240 秒','carrier','cc','NR');
 has('中位数约 10 秒','carrier','cc','LTE');
 has('中位数约 30 秒','counter');
 has('中位数约 5 秒','power','power');
 has('中位数约 10 秒','power','voices');
 has('中位数约 20 秒','power','pssi');
 has('原始小时桶（3,600 秒）','energy','pssiHour');
 has('原始日桶（86,400 秒）','energy','bbDay');
 has('每小时（3,600 秒）','dns','hourdns');
 has('每小时（3,600 秒）','push');
 has('原始小时桶（3,600 秒）','cond','app0');
 has('实际区间','bbdetail','bbEnergy');
 has('实际区间','usage');
 has('实际持续时间','rrc','state');
 has('连接摘要','flow','rtt');
 has('原始统计窗长未知','sfaq','qBE');
 has('接口未标明','l2','lqm');
 for(const src of ['changes','snap','hops','reporting','screen','so','registration','event',
     'hist','voice','duplex','link','failures','pcc','config','bw','tcp','queue','stack','apps','stat','chan']){
  check(!/中位数|\d+ 秒/.test(timing(src)),`${src} is neither a recurring sample nor a fixed window`);
 }
 for(const [alias,src] of [['signal','radio'],['state','rrc'],['reg','registration'],['setting','bw'],
     ['batches','config'],['detail','bbdetail'],['transaction','hi'],['process','usage']]){
  check(timing(alias)===timing(src),alias+' shares its table timing');
 }
}
function subscriptions(){
 has('中位数约 10 秒','radio','rs','NR');
 has('中位数约 1 秒','radio','rs','NR',1);
 has('中位数约 10 秒','radio','rs','NR',0);
 has('中位数约 3 秒','radio','rs','LTE',0);
 has('中位数约 2 秒','radio','rssi','NR',1);
 has('中位数约 2.5 秒','radio','rs','LTE',null);
 has('中位数约 1 秒','radio','rs','',1);
 has('记录间隔未知','radio','rs','NR',2);
 has('记录间隔未知','radio','rs','NR','');

 const original=raw.signal[Symbol.iterator];
 let scans=0;
 raw.signal[Symbol.iterator]=function(){scans++;return original.call(this)};
 try{
  has('中位数约 10 秒','signal','rs','NR','0');
  has('中位数约 1 秒','radio','rs','NR','1');
  has('中位数约 2 秒','radio','rs','LTE',1);
  has('中位数约 10 秒','radio','rs','NR',null);
  has('中位数约 1 秒','radio','sn','NR',1);
  has('记录间隔未知','radio','rs','NR','2');
  check(scans===0,'switching back between subscriptions, RATs and QMI metrics reuses cached gaps');
 }finally{delete raw.signal[Symbol.iterator]}
}
try{
 const before=JSON.stringify(raw);
 checkAll();
 if(MODE==='synthetic')synthetic();
 else if(MODE==='subscriptions')subscriptions();
 else if(MODE==='multi'){
  has('累计读数，本包记录间隔中位数约 25 秒','counter','out');
  has('记录间隔未知','power','power');
  has('间隔未知','carrier','cc','LTE');
  has('300 秒','nrhist');
 }else{
  has('记录间隔未知','radio','rs','NR');
  has('记录间隔未知','counter');
  has('统计窗长未知','nrhist');
  has('区间时长未知','speed');
 }
 check(JSON.stringify(raw)===before,'timing never changes source records');
 document.documentElement.dataset.timingStatus='pass';
}catch(error){document.documentElement.dataset.timingError=error.stack}
"""


def run(browser, work, mode, data):
    hook = "<script>window.onerror=(_,s,l,c,e)=>document.documentElement.dataset.timingError=e?.stack||String(_);</script>"
    checks = f'<script>const MODE={mode!r};{VERIFY}</script>'
    body = (page(data)
            .replace('<script type="application/json"', hook + '<script type="application/json"', 1)
            .replace('</body>', checks + '</body>', 1))
    report = work / f'{mode}.html'
    report.write_text(body, encoding='utf-8')
    args = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking', '--no-first-run',
            '--disable-sync', '--window-size=1280,920', '--virtual-time-budget=3000',
            f'--user-data-dir={work / (mode + "-edge")}', '--dump-dom', report.as_uri()]
    result = subprocess.run(args, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    error = re.search(r'data-timing-error="([^"]*)"', result.stdout)
    if result.returncode or error or 'data-timing-status="pass"' not in result.stdout:
        raise SystemExit(f'{mode} failed: {html.unescape(error[1]) if error else result.stderr[-2000:]}')
    print(f'p1_source_timing {mode}: PASS')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser')
    args = parser.parse_args()
    browser = args.browser or find_browser()
    target = ROOT / 'target'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='p1_source_timing_', dir=target, ignore_cleanup_errors=True) as work:
        run(browser, Path(work), 'synthetic', fixture())
        run(browser, Path(work), 'subscriptions', subscription_fixture())
        run(browser, Path(work), 'multi', multi_fixture())
        run(browser, Path(work), 'empty', {'info': {'capture': BASE}, 'nrhist': [[BASE, 816707, None]]})


if __name__ == '__main__':
    main()
