const raw=JSON.parse(document.getElementById('report').textContent),info=raw.info,zone=(info.时区偏移分钟??0)*60000;
const zoneName=info.时区偏移分钟==null?'UTC（原时区未知）':`UTC${zone<0?'-':'+'}${new Date(Math.abs(zone)).toISOString().slice(11,16)}`;
const invalidTime=4294967295;
const nonnegative=v=>Number.isFinite(v)&&v>=0?v:null;
const ratio=(n,d)=>Number.isFinite(n)&&Number.isFinite(d)&&d>0?n/d:null;
const finiteValues=values=>values.filter(Number.isFinite).sort((a,b)=>a-b);
const radioValue=v=>Number.isFinite(v)&&v!==-32768&&v!==-3276.8?v:null;
// A nonnegative QMI RSRP may be retained as raw evidence, but is not a power
// measurement. Zero SNR and RSRQ use the separate radioValue rule.
const qmiRsrp=v=>radioValue(v)!=null&&v<0?v:null;
const hasQmiMeasurement=(r,rsrp,end)=>qmiRsrp(r[rsrp])!=null||r.slice(rsrp+1,end).some(v=>radioValue(v)!=null);
// A mode has its own denominator. Missing fields on the other side do not
// invalidate an idle-only or connected-only reading.
function nrDistribution(row,mode){
 const parts=[];
 let total=0;
 for(let i=0;i<6;i++){
  const idle=mode==='conn'?0:nonnegative(row[3+i]);
  const conn=mode==='idle'?0:nonnegative(row[9+i]);
  if(idle==null||conn==null||!Number.isFinite(total+idle+conn))return {fractions:null,strong:null,total:null,reason:'分档权重不完整'};
  parts.push(idle+conn);total+=idle+conn;
 }
 if(total===0)return {fractions:null,strong:null,total,reason:'无对应权重'};
 return {fractions:parts.map(v=>v/total),strong:100*((parts[4]+parts[5])/total),total};
}
const pccValue=v=>Number.isFinite(v)&&v>0?v:null;
function flowValue(r,j){
 const v=nonnegative(r[j]);
 if(j>=4&&j<=8&&(v===invalidTime||j===4&&v===0))return null;
 return v;
}
function quantile(sorted,q){
 const n=sorted.length;
 if(!n)return null;
 if(q===.5&&n%2===0)return (sorted[n/2-1]+sorted[n/2])/2;
 return sorted[Math.max(0,Math.ceil(n*q)-1)];
}
function weightedQuantile(sorted,total,q){
 if(!(total>0))return null;
 let weight=0;
 for(let i=0;i<sorted.length;i++){
  weight+=sorted[i].weight;
  // Use the two boundary values at an exact half, just as for record medians.
  if(q===.5&&Math.abs(weight-total/2)<=total*Number.EPSILON*8&&i+1<sorted.length)return (sorted[i].v+sorted[i+1].v)/2;
  if(weight>=total*q)return sorted[i].v;
 }
 return sorted.at(-1).v;
}
function speedBounds(r){
 const end=r[0]+Math.round(r[1]*1000);
 return Number.isFinite(r[0])&&Number.isFinite(r[1])&&Number.isFinite(end)&&end>r[0]?[r[0],end]:null;
}
function intervalCoverage(records,a,b){
 const edges=[];
 for(const p of records){
  const start=Math.max(p.t,a),end=Math.min(p.end,b);
  if(end>start)edges.push([start,p,true],[end,p,false]);
 }
 edges.sort((x,y)=>x[0]-y[0]);
 const active=new Set(),weights=new Map();
 let previous=a,observed=0,ambiguous=0,missing=0,valid=0;
 for(const [t,p,enter] of edges){
  const duration=t-previous;
  if(duration>0&&active.size){
   observed+=duration;
   if(active.size>1)ambiguous+=duration;
   else{
    const record=active.values().next().value;
    if(Number.isFinite(record.v)){
     valid+=duration;
     weights.set(record,(weights.get(record)||0)+duration);
    }else missing+=duration;
   }
  }
  if(enter)active.add(p);else active.delete(p);
  previous=t;
 }
 return {weights,observed,ambiguous,missing,valid};
}
const knownSubscription=sub=>Number.isSafeInteger(sub)&&sub>=0;
const wirelessRat=mode=>/^nr(?:5g)?(?:_|$)/i.test(mode??'')?'NR':/^lte(?:_|$)/i.test(mode??'')?'LTE':null;
const bearerRat=code=>code===1?'LTE':code===36||code===38?'NR':null;
const qmiRat=mode=>typeof mode==='string'?wirelessRat(mode.replace(/^k/,'')):null;
function bearerConflicts(code,mode){
 const expected=bearerRat(code),reported=qmiRat(mode);
 return expected?mode==='kNoData'||reported!=null&&expected!==reported:code===0&&reported!=null;
}
function eventSubscription(source){
 if(typeof source!=='string')return null;
 const match=/^(?:cm(?:\.mdl)?|5wi\.(?:sd|ctr)|call|sig(?:\.nr|\.qmi|\.mav\d+)?)\.(\d+)$/.exec(source);
 return match?.[0]===source&&+match[1]<=0xffffffff?+match[1]:null;
}
const changeSubscriptions=new WeakMap(),mirroredSwitchRows=new WeakSet();
function indexSwitchNotices(changes,events){
 const batches=new Map();
 const batch=(t,to,detail)=>{
  const key=JSON.stringify([t,to,detail]);
  if(!batches.has(key))batches.set(key,{changes:[],events:[]});
  return batches.get(key);
 };
 for(const r of changes)batch(r[0],r[2],`${r[1]} → ${r[2]}`).changes.push(r);
 for(const r of events){
  if(r[1]!=='制式切换'||typeof r[4]!=='string'||!(r[4]==='sig'||r[4].startsWith('sig.')))continue;
  batch(r[0],r[2],r[3]).events.push(r);
 }
 for(const batch of batches.values()){
  if(!batch.changes.length||!batch.events.length)continue;
  const bySub=new Map(),verified=new Map(),legacySuffixes=new Map();
  let unresolved=0;
  for(const r of batch.changes){
   const sub=knownSubscription(r[3])?r[3]:null;
   if(!bySub.has(sub))bySub.set(sub,[]);
   bySub.get(sub).push(r);
  }
  for(const r of batch.events){
   const sub=eventSubscription(r[4]);
   if(sub!=null){
    if(!verified.has(sub))verified.set(sub,[]);
    verified.get(sub).push(r);
    continue;
   }
   unresolved++;
   // A legacy copy may contain the final component. It identifies a possible
   // mirror only; it is never evidence of the event's subscription.
   const suffix=/\.\+?(\d+)$/.exec(r[4])?.[1];
   if(suffix!=null&&+suffix<=0xffffffff)legacySuffixes.set(+suffix,(legacySuffixes.get(+suffix)||0)+1);
  }
  const matches=[];
  for(const [sub,rows] of bySub){
   if(sub==null)continue;
   const exact=verified.get(sub)||[],possibleLegacy=legacySuffixes.get(sub)||0;
   const legacy=Math.min(Math.max(0,rows.length-exact.length),possibleLegacy);
   unresolved-=legacy;
   matches.push({rows,exact,legacy,possibleLegacy});
  }
  const unmarked=bySub.get(null)||[];
  for(const r of unmarked.slice(0,unresolved))mirroredSwitchRows.add(r);
  for(const {rows,exact,legacy,possibleLegacy} of matches){
   const ambiguous=legacy>0||possibleLegacy>0&&unresolved>unmarked.length;
   if(ambiguous)for(const r of rows)changeSubscriptions.set(r,null);
   // Keep source-bearing events when the change rows have mixed provenance
   // or the event stream contains additional independent occurrences.
   const mirrors=ambiguous||exact.length>rows.length?rows.slice(0,exact.length+legacy):exact;
   for(const r of mirrors)mirroredSwitchRows.add(r);
  }
 }
}
const switchSubscription=r=>changeSubscriptions.has(r)?changeSubscriptions.get(r):knownSubscription(r[3])?r[3]:null;
const snapshotBatchMs=1,hopTimes=new WeakMap(),snapshotTimes=new WeakMap(),snapshotScsCodes=new WeakMap();
const snapshotKey=r=>JSON.stringify([r[13],r[1],wirelessRat(r[2])??r[2],r[3],r[4]]);
const snapshotConflict=r=>r[15]==='组内组合不一致';
const snapshotScsValue=r=>wirelessRat(r[2])==='NR'&&[15,30,60,120,240].includes(r[7])&&
 (!snapshotScsCodes.has(r)||Number.isSafeInteger(snapshotScsCodes.get(r)))?r[7]:null;
const snapshotBwpValue=r=>wirelessRat(r[2])==='NR'&&Number.isSafeInteger(r[9])&&r[9]>=0&&r[9]<invalidTime?r[9]:null;
function knownSnapshot(r){
 const rat=wirelessRat(r[2]);
 return Number.isFinite(r[0])&&knownSubscription(r[13])&&!!rat&&/^[nB][1-9]\d*$/.test(r[3])&&typeof r[1]==='string'&&!!r[1]&&Number.isSafeInteger(r[4])&&r[4]>=0;
}
function snapshotBatches(entries){
 const batches=[];
 for(const entry of entries){
  const batch=batches.at(-1);
  if(batch&&entry.t-batch[0].t<=snapshotBatchMs)batch.push(entry);
  else batches.push([entry]);
 }
 return batches;
}
function snapshotSequence(entries){
 const groups=new Map(),hops=[];
 for(const entry of entries){
  snapshotTimes.set(entry.row,entry.t);
  const sub=entry.row[13];
  if(!knownSubscription(sub)){entry.row.push(1,'订阅未知');continue}
  if(!groups.has(sub))groups.set(sub,[]);
  groups.get(sub).push(entry);
 }
 for(const [sub,list] of groups){
  const runs=[];
  for(const batch of snapshotBatches(list)){
   const first=batch[0],last=batch.at(-1),id=snapshotKey(first.row);
   const ambiguous=batch.some(e=>snapshotKey(e.row)!==id);
   for(const e of batch)e.row.push(batch.length,ambiguous?'组内组合不一致':batch.length>1?'同组合重复':'单条');
   const prev=runs.at(-1);
   const known=knownSnapshot(first.row);
   if(known&&!ambiguous&&prev?.id===id)prev.last=last;
   else runs.push({id:known&&!ambiguous?id:null,first,last});
  }
  for(let i=1;i<runs.length;i++){
   const prev=runs[i-1],next=runs[i];
   if(prev.id==null||next.id==null)continue; // Do not infer changes across a conflicting batch.
   const from=prev.last,to=next.first,[t,id,rat,band,ch]=to.row,[fromTime,oldId,oldRat,oldBand,oldChannel]=from.row;
    const delta=to.t-from.t,stable=from.t-prev.first.t>=5000&&next.last.t-to.t>=5000;
   const row=[t,oldId,id,oldChannel,ch,oldRat!==rat?'跨制式':oldBand!==band?'同制式跨频段':oldChannel===ch?'同信道不同组合':'同频段异信道',+delta.toFixed(3),delta<=1000?(stable?'双侧≥5秒':'短间隔'):'长间隔',sub,fromTime,oldBand,band];
    hopTimes.set(row,[from.t,to.t]);hops.push(row);
  }
 }
 return hops.sort((a,b)=>hopTimes.get(a)[1]-hopTimes.get(b)[1]);
}
const configPcc=new WeakMap();
// Integrate the union of reported state-2 intervals. A one-ms overlap is
// tolerable only at consecutive endpoints with matching transition codes.
function stateCheck(states,t,w){
 if(!Number.isFinite(t)||!Number.isFinite(w)||w<=0)return [null,'无效窗口'];
 const a=t-w,parts=[];
 // Sorted by end. The suffix minimum also handles long intervals whose
 // start precedes several shorter ones, without scanning the entire log.
 let left=0,right=states.length;
 while(left<right){const mid=(left+right)>>>1;if(states[mid].end<=a)left=mid+1;else right=mid}
 for(let i=left;i<states.length;i++){
  const p=states[i];
  if(p.minStart>=t)break;
  if(p.t<t)parts.push(p);
 }
 if(!parts.length)return [null,'未覆盖'];
 let covered=0,state=0,end=a,prior,edge=0,stateEnd=a;
 for(const p of parts){
  const l=Math.max(a,p.t),h=Math.min(t,p.end);
  if(l<end){
   if(!prior||end-l>1||p.t!==prior.end-1||p.end<=prior.end||p.v!==prior.next)return [null,'区间冲突'];
   edge+=end-l;
  }
  covered+=h-Math.max(end,l);end=h;prior=p;
  if(p.v===2){state+=h-Math.max(stateEnd,l);stateEnd=h}
 }
 if(w-covered>150||edge>150)return [null,'覆盖不足或端点差异过大'];
 return [state,edge?`边界重叠 ${edge} ms`:'可核对'];
}
// Do not break a tie with the input order when several rows share a timestamp.
function uniqueNearest(list,delta,limit,used){
 let best=null,gap=Infinity;
 for(const r of list){
  if(used?.has(r))continue;
  const d=delta(r);
  if(!Number.isFinite(d)||d<0||d>limit)continue;
  if(d<gap){best=r;gap=d}else if(d===gap)best=null;
 }
 if(best)used?.add(best);
 return best;
}
const rowTime=r=>r[0];
function timeGroups(rows,keyOf,timeOf=rowTime){
 const groups=new Map();
 for(const row of rows){
  const key=keyOf(row),t=timeOf(row);
  if(key==null||!Number.isFinite(t))continue;
  if(!groups.has(key))groups.set(key,[]);
  groups.get(key).push({t,row});
 }
 for(const list of groups.values())list.sort((a,b)=>a.t-b.t);
 return groups;
}
function timeBoundary(list,t,after=false){
 let lo=0,hi=list.length;
 while(lo<hi){
  const mid=(lo+hi)>>>1,stamp=list[mid].t;
  if(stamp<t||after&&stamp===t)lo=mid+1;
  else hi=mid;
 }
 return lo;
}
function pairedNearest(before,after,limit){
 const pairs=[];
 for(const [key,earlier] of before){
  const later=after.get(key);
  if(!later)continue;
  for(const a of earlier){
   // The first later row and last earlier row must choose each other, with
   // no same-time duplicate on either side. Compare the unrounded timestamps.
   const i=timeBoundary(later,a.t),b=later[i];
   if(!b||b.t-a.t>limit||later[i+1]?.t===b.t)continue;
   const j=timeBoundary(earlier,b.t,true)-1;
   if(earlier[j]===a&&earlier[j-1]?.t!==a.t)pairs.push([a.row,b.row]);
  }
 }
 return pairs;
}
const bearerKey=(sub,code)=>knownSubscription(sub)&&Number.isSafeInteger(code)&&code>=0?`${sub}/${code}`:null;
const simRatKey=(sub,rat)=>knownSubscription(sub)&&rat?`${sub}/${rat}`:null;
const counterInterface=info.internet||raw.usage?.[0]?.[1];
function buildTables(){
 for(const def of Object.values(schema))def[2]=def[2].replaceAll('pdp_ip0','蜂窝接口');
 schema.counter[2]=`Powerlog · ${counterInterface||'无可用接口'}，累计计数回退处标记为 1，不跨回退求差。缺少可比的前后值时留空。`;
 schema.hist[2]+=' SDMState=1 表示智能数据模式用户启用。QuickSwitch 显示系统状态码。';
 if(info.dataSim!=null||info.voiceSim!=null)info.defaults=`数据 SIM ${info.dataSim??'—'} · 语音 SIM ${info.voiceSim??'—'}`;
 const get=k=>raw[k]||[],put=(k,list)=>schema[k][3]=list;
 for(const k of Object.keys(schema))if(raw[k]&&!['hist','usage','snap','energy','acct','carrier'].includes(k))put(k,get(k));
 const action=(v,on,off)=>v===true||v===1?on:v===false||v===0?off:null;
 put('reporting',get('reporting').map(([t,s,on])=>[t,s,action(on,'启动','停止')]));
 put('screen',get('screen').map(([t,on,clock])=>[t,action(on,'活动','非活动'),clock]));
 put('extraSignal',get('extraSignal').map(r=>r.slice(0,4)));
 put('sfar',get('sfar').map(r=>schema.sfar[1].map((_,i)=>r[i]??null)));
 put('radio',get('signal').map(([t,s,rat,p,snr,q,rssi])=>[t,rat,p,q,snr,rssi,s]));
 put('rrc',get('state').map(([t,next,prev,ms])=>[t,prev,next,ms]));
 put('pl',get('activity').filter(r=>r[2]&&r[2]!=='Unknown').map(r=>[r[0],r[2],r[3],r[6],r[1]]));
 put('power',get('power').map(r=>r.slice(0,4)));put('cond',get('cond').map(r=>r.slice(0,4)));
 put('energy',get('energy').map(([t,w,n,c,m,e,v,s])=>[t,w===3600?'小时':'日',n,c,m,e,v,s]));
 put('bbdetail',get('detail').filter(r=>r[1]!=null&&r[2]!=null&&r[2]>r[1]).map(([t,x,y,e,z,v])=>[t+x,t+y,y-x,e,z,v,t,x,y]).sort((a,b)=>a[0]-b[0]));
 put('hi',get('transaction').map(([t,x,y,c,a,b])=>[t,x,y,c,({1:'LargeTransfer',4:'HighIntefaceUse'})[c]||'未知',a,b]));
 put('bw',get('setting'));
 const settings=timeGroups(get('setting'),r=>r[1]||null),used=new Set();
 put('upstream',get('up').map(r=>{
  const candidates=settings.get(r[1])||[];
  const lo=timeBoundary(candidates,r[0]),hi=timeBoundary(candidates,r[0]+1,true);
  const b=uniqueNearest(candidates.slice(lo,hi),p=>p.t-r[0],1,used)?.row;
  return [...r,b?.[2],b?.[3],b?b[0]-r[0]:null];
 }));
 const process=get('process').map(r=>r.slice(0,6));put('usage',process);const totals=new Map();
 for(const [,,id,,rx,tx] of process){
  if(id==null||nonnegative(rx)==null||nonnegative(tx)==null)continue;
  const a=totals.get(id)||[id,0,0,0,0];a[1]++;a[2]+=rx;a[3]+=tx;a[4]+=rx+tx;totals.set(id,a);
 }
 put('apps',[...totals.values()].sort((a,b)=>b[4]-a[4]));
 const multiPowerlog=raw.quality?.sources?.some(s=>s?.id==='powerlog'&&s.seen>1)||get('usage').some(r=>r[5]!=null);
 if(multiPowerlog){
  schema.counter[1]=[...schema.counter[1].slice(0,5),'数据库序号'];
  schema.counter[2]+=' 不跨数据库比较累计值，序号对应来源与解析计数。';
  schema.usage[2]+=' 多库中以明确的应用标识与进程名共同区分进程；缺少应用标识时进程编号仅在本库内沿用。';
  schema.apps[2]='整份诊断 · 按匿名进程编号分组，仅统计收发字段完整的记录。'+schema.usage[2];
 }
 let prev;
 const rollback=(n,p)=>nonnegative(n)==null||nonnegative(p)==null?null:Number(n<p);
 put('counter',get('usage').filter(r=>r[1]===counterInterface).map(([t,,rx,tx,,db])=>{
  const comparable=prev&&(!multiPowerlog||Number.isSafeInteger(db)&&db>0&&prev[5]===db);
  const row=[t,rx,tx,comparable?rollback(rx,prev[1]):null,comparable?rollback(tx,prev[2]):null];
  if(multiPowerlog)row.push(db??null);
  prev=row;
  return row;
 }));
 const addReported=(sum,value)=>sum==null||nonnegative(value)==null?null:sum+value;
 for(const [name,source,size] of [['dns','dnsraw',8],['push','pushraw',3]]){let by=new Map();for(const [t,x,y] of get(source)){let h=Math.floor((t+zone)/36e5)*36e5-zone;let row=by.get(h)||[h,...Array(size).fill(0)];if(name==='dns'){for(let i=0;i<8;i++)if(x&(1<<i))row[i+1]++}else{row[1]++;row[2]=addReported(row[2],x);row[3]=addReported(row[3],y)}by.set(h,row)}put(name,[...by.values()])}
  const internetStates=new Map();
  const events=get('event').filter(r=>{
   if(r[1]!=='互联网数据状态')return true;
   const state=JSON.stringify([r[2],r[3]]),source=r[4];
   if(internetStates.get(source)===state)return false;
   internetStates.set(source,state);return true;
  });
  put('event',events);for(const [k,names] of [['voice',['语音注册','IMS 注册快照']],['duplex',['双工模式']],['link',['链路评分变化','信号等级变化']]])put(k,events.filter(r=>names.includes(r[1])));
  indexSwitchNotices(get('changes'),events);
 const hist=[];for(const [t,s,v] of get('sdm'))hist.push([t,'SDM',s,`SDMState=${v}`]);for(const [t,v] of get('quick'))hist.push([t,'快速切换',null,`state=${v}`]);for(const [t,f,u] of get('smart'))hist.push([t,'智能连接',null,`featureEnabled=${f}, userEnabled=${u}`]);for(const [t,v,q] of get('active'))hist.push([t,'蜂窝激活',null,`Active=${v}, LinkQuality=${q}`]);
  put('so',get('so').map(r=>r.slice(0,7)));
   const exactReg=r=>Number.isFinite(r[6])?r[6]:r[0],exactSo=r=>Number.isFinite(r[7])?r[7]:r[0];
   const regTimes=timeGroups(get('reg'),r=>bearerKey(r[1],r[2]),exactReg);
   const soTimes=timeGroups(get('so'),r=>bearerKey(r[1],r[3]),exactSo);
   const regSo=new Map(pairedNearest(soTimes,regTimes,1000).map(([so,reg])=>[reg,so])),reg=[];
   const duplexTimes=timeGroups(schema.duplex[3],r=>
    typeof r[4]==='string'&&r[4].startsWith('5wi.sd.')?simRatKey(eventSubscription(r[4]),wirelessRat(r[2])):null);
   for(const record of get('reg')){
   const [t,s,c,ind,status]=record;
   hist.push([t,'注册',s,[status,c==null?'':`serviceOpt=${c}`,ind].filter(Boolean).join(' · ')]);
   if(c==null)continue;
   const rat=bearerRat(c),nearest=regSo.get(record),so=bearerConflicts(c,nearest?.[4])?null:nearest;
    const notices=duplexTimes.get(simRatKey(s,rat))||[];
    const at=timeBoundary(notices,t);
    // At most two neighbours on each side: the second catches same-time ties.
    const duplex=uniqueNearest(notices.slice(Math.max(0,at-2),at+2),p=>Math.abs(p.t-t),1000)?.row;
    reg.push([t,s,c,ind,status,so?.[5],so?+(exactReg(record)-exactSo(so)).toFixed(2):null,duplex?.[3],duplex?duplex[0]-t:null]);
  }
 put('hist',hist.sort((a,b)=>a[0]-b[0]));put('registration',reg);
 const channels=new Map();info.plmn=[...new Set(get('snap').map(r=>r[9]).filter(Boolean))].join(' / ');
  const exactTime=r=>Number.isFinite(r[12])?r[12]:Number.isFinite(r[0])?r[0]:Infinity;
 const entries=get('snap').slice().sort((a,b)=>exactTime(a)-exactTime(b)).map(([t,s,id,rat,b,ch,bw,scs,gscn,,bwp,pmax,ms,trigger,delta])=>{
    const mode=wirelessRat(rat),nr=mode==='NR',band=mode&&Number.isSafeInteger(b)&&b>0?(nr?'n':'B')+b:null,f=mode&&Number.isFinite(ch)?frequency(nr,b,ch):null,spacing=nr&&scs!=null&&scs>=0&&scs<=4?15*2**scs:null;
  const group=channels.get(band+':'+ch)||[band,ch,f,gscn,spacing,bw,0,new Set()];group[6]++;group[7].add(id);channels.set(band+':'+ch,group);
  const row=[t,id,rat,band,ch,f,gscn,spacing,bw,bwp,pmax,trigger,delta,s];
  snapshotScsCodes.set(row,scs);
  return {row,t:Number.isFinite(ms)?ms:t}});
   const hops=snapshotSequence(entries),snapshots=entries.map(e=>e.row);
  put('snap',snapshots);put('chan',[...channels.values()].sort((a,b)=>a[1]-b[1]).map(r=>[...r.slice(0,7),r[7].size]));put('hops',hops);
   const pccBatches=new Map(pairedNearest(timeGroups(get('pcc'),()=>true),timeGroups(get('batches'),()=>true),5));
  put('config',get('pcc').map(p=>{const [t,rat,,,f,b]=p,r=pccBatches.get(p);const row=[t,rat,r?.[1],f,b,r?.[2],r?.[3],r?r[0]-t:null];configPcc.set(row,p);return row}));
   const carrierSnapshots=new Map();
    for(const {row,t} of entries){
    const rat=wirelessRat(row[2]);
    if(!rat||!Number.isFinite(t))continue;
    if(!carrierSnapshots.has(rat))carrierSnapshots.set(rat,[]);
    carrierSnapshots.get(rat).push({t,row});
   }
   put('carrier',get('carrier').map(r=>{
    const [t,,mode,band,channel]=r,rat=wirelessRat(mode),list=carrierSnapshots.get(rat)||[];
    const start=timeBoundary(list,t-300000,true),end=timeBoundary(list,t,true);
    const latest=start<end?list[end-1]:null;
    const subscriptions=new Set(),channels=new Set(),combos=new Set();
    const bandLabel=rat&&Number.isSafeInteger(band)&&band>0?(rat==='NR'?'n':'B')+band:null;
    const sameCarrier=x=>bandLabel!=null&&x[3]===bandLabel&&x[4]===channel;
    let unresolved=false,appeared=false;
    for(let i=start;i<end;i++){
     const x=list[i].row;
     channels.add(x[4]);combos.add(x[1]);
     if(knownSubscription(x[13]))subscriptions.add(x[13]);else unresolved=true;
     if(sameCarrier(x))appeared=true;
    }
    const lastRow=latest?.row;
    const ambiguous=subscriptions.size!==1||unresolved||lastRow&&(!knownSnapshot(lastRow)||snapshotConflict(lastRow));
    const ch=ambiguous?null:lastRow?.[4],remark=!lastRow?'无重叠':ambiguous?(appeared?'末条不确定 · 窗内出现':'末条不确定'):sameCarrier(lastRow)?'末条一致':appeared?'仅窗内出现':'末条不同';
    return [...r,end-start,channels.size,ch,remark,combos.size,subscriptions.size,ch==null?null:+(latest.t-t).toFixed(3)];
   }));
 const times=new Map(),states=schema.rrc[3].filter(r=>Number.isFinite(r[0])&&Number.isFinite(r[1])&&Number.isFinite(r[3])&&r[3]>0).map(([end,v,next,ms])=>({t:end-ms,end,v,next})).sort((a,b)=>a.end-b.end);
 for(let i=states.length-1;i>=0;i--)states[i].minStart=Math.min(states[i].t,states[i+1]?.minStart??Infinity);
 for(const [stamp,value] of get('time730'))if(stamp!=null)times.set(stamp,times.has(stamp)?null:value);
 put('acct',get('acct').map(r=>{
   const [t,w]=r,[state,reason]=stateCheck(states,t,w);
  const bucketGroup=r[4]>0||r[5]>0?'17/18非零':r[4]===0&&r[5]===0?'17/18为零':'17/18未报告';
   return [...r.slice(0,9),state,state!=null&&Number.isFinite(r[8])?Math.abs(r[8]-state):null,bucketGroup,times.get(r[9]),reason];
 }));
 const stat=[],flow=get('flow');
 for(const mode of ['全部',...new Set(flow.map(r=>r[1]))])for(const type of ['全部',...new Set(flow.map(r=>r[2]))]){
  const list=flow.filter(r=>(mode==='全部'||mode===r[1])&&(type==='全部'||r[2]===type));if(!list.length)continue;
  const sorted=i=>finiteValues(list.map(r=>flowValue(r,i))),rtt=sorted(4),dns=sorted(5);
  stat.push([mode||'未报告',type||'未报告',list.length,rtt.length,quantile(rtt,.5),quantile(rtt,.95),rtt.at(-1),dns.length,quantile(dns,.5),quantile(sorted(6),.5),sorted(13).filter(v=>v>0).length,sorted(14).filter(v=>v>0).length]);
 }
 put('stat',stat);
 return schema;
}
function frequency(nr,b,n){
 if(nr)return n<0||n>3279165?null:+(n<600000?n*.005:n<2016667?3000+(n-600000)*.015:24250.08+(n-2016667)*.06).toFixed(4);
 const band={1:[2110,0],2:[1930,600],3:[1805,1200],4:[2110,1950],5:[869,2400],7:[2620,2750],8:[925,3450],12:[729,5010],13:[746,5180],18:[860,5850],19:[875,6000],20:[791,6150],26:[859,8690],28:[758,9210],38:[2570,37750],39:[1880,38250],40:[2300,38650],41:[2496,39650],66:[2110,66436]}[b];return band?+(band[0]+(n-band[1])/10).toFixed(2):null;
}

const logBreakNames=new Set(['日志中断','日志丢失','采集断档','系统重启','设备重启','基带重启','CommCenter 重启']);
const notRegistered=new Set(['NotRegistered','Unregistered','Deregistered','NoService','Searching','RegistrationDenied']);
const incompleteSources=(...ids)=>raw.quality?.sources?.some(s=>ids.includes(s.id)&&
 ['partial','missing','error','unsupported'].includes(s.status));

const StateTimeline=(()=>{
 const text=v=>typeof v==='string'?v.trim():'';
 const sim=v=>knownSubscription(v)&&v<=0xffffffff?v:null;
 const simLabel=sub=>sub==null?'订阅未标':`SIM ${sub}`;
 const rat=v=>/^(?:NR|LTE|WCDMA|GSM|CDMA|EVDO|HSPA|UMTS|TD[Ss]CDMA)$/.test(v)?v:wirelessRat(v);
 const number=v=>/^\d+$/.test(v)&&Number.isSafeInteger(+v)?+v:null;
 const edge=(detail,parse)=>{
  const m=/^(\S+)\s*→\s*(\S+)$/.exec(detail);
  return m?[parse(m[1]),parse(m[2])]:[null,null];
 };
 const signalSource=s=>/^sig(?:\.|$)/.test(s);
 const recordOrder=(a,b)=>a.t-b.t;
 const group=(map,key)=>{
  if(!map.has(key))map.set(key,[]);
  return map.get(key);
 };
 function row(p,semantic,lane,kind,value,{sub=null,source='',iface=null,levelRat=null,
  before=null,rat=null,unit='',label=String(value),rule='',valid=true}={}){
  return {p,t:p.t,semantic,id:JSON.stringify([semantic,sub,source,iface,levelRat]),
   lane,kind,value,label,unit,sub,source,iface,levelRat,before,rat,rule,valid};
 }
 function switchNotice(p){
  const [, ,mode,detail,s]=p.r,source=text(s),sub=signalSource(source)?eventSubscription(source):null;
  const [before,value]=edge(text(detail),rat);
  const valid=value!=null&&before!=null&&value!==before&&value===rat(mode);
  return row(p,'rat',`制式 · ${simLabel(sub)}`,'band',value??(text(mode)||'未知制式'),{sub,source,before,rule:'edge',valid});
 }
 function switchKey(a){
  return JSON.stringify([a.t,a.sub,a.source,a.before,a.value]);
 }
 const networkEvent=(p,name,label)=>row(p,'events','其他网络通知','event',[text(name),label].filter(Boolean).join(' · '));
 function eventRow(p){
  const [,name,mode,d,s]=p.r,source=text(s),sub=eventSubscription(source),detail=text(d),r=rat(mode);
  const label=[text(mode),detail].filter(Boolean).join(' · ')||text(name)||'未标事件';
  switch(name){
   case '制式切换': return switchNotice(p);
   case '链路评分变化': {
    // The legacy source identifies the cellular interface type, not a pdp_ipN or SIM.
    const iface=source==='symptomsd netepochs iftype 5'?'蜂窝接口类型':
     /^(?:symptomsd netepochs (?:iftype 5 )?)?(pdp_ip\d+)$/.exec(source)?.[1]??null;
    if(!iface&&/^(?:symptomsd netepochs )?(?:iftype \d+|en\d+)$/.test(source))return networkEvent(p,name,label);
    const [before,value]=edge(detail,number);
    return row(p,'lqm',`链路评分 · ${iface??'接口未标'}`,'step',value??label,
     {source,iface,before,rule:'edge',valid:iface!=null&&before!=null&&value!=null&&before!==value});
   }
   case '信号等级变化': {
    const [before,value]=edge(detail,number);
    const levelRat=r==='NR'||r==='LTE'?r:null;
    return row(p,'bars',`信号等级 · ${[levelRat,simLabel(sub)].filter(Boolean).join(' · ')}`,'step',value??label,
     {sub,source,levelRat,before,unit:'级',rule:'edge',valid:signalSource(source)&&sub!=null&&levelRat!=null&&before!=null&&value!=null&&before!==value});
   }
   case '语音注册':
    return row(p,'voice',`语音方式 · ${simLabel(sub)}`,'band',detail||label,
     {sub,source,rat:r,rule:'mode',valid:source.startsWith('call.')&&sub!=null&&(detail==='VoLTE'||detail==='VoNR')&&detail.slice(2)===r});
   case 'IMS 注册快照': {
    const [status,services]=detail.split(/\s+/);
    const states={Registered:'已注册',NotRegistered:'未注册',Unregistered:'未注册',Registering:'注册中',Deregistered:'已注销'};
    const state=Object.hasOwn(states,status)?states[status]:null;
    const service=services==='Voice+Sms'?'语音、短信':services==='Voice'?'语音':services==='Sms'?'短信':services;
    return row(p,'ims',`IMS 注册快照 · ${simLabel(sub)}`,'band',status||label,
     {sub,source,label:state?[state,text(mode),service].filter(Boolean).join(' · '):label});
   }
   case '双工模式':
    return row(p,'duplex',`双工模式 · ${simLabel(sub)}`,'band',detail||label,
     {sub,source,rat:r,rule:'mode',label,valid:source.startsWith('5wi.sd.')&&sub!=null&&r!=null&&(detail==='FDD'||detail==='TDD')});
   case '互联网数据状态':
    return row(p,'internet',`互联网数据状态快照 · ${simLabel(sub)}`,'band',label,{sub,source});
   case '蜂窝状态':
    return row(p,'cellular','蜂窝状态快照','band',label,{source});
   default:
    return networkEvent(p,name,label);
  }
 }
 function tableRow(p){
  const sub=sim(p.r[1]),suffix=simLabel(sub);
  if(p.key==='reg'){
   const code=p.r[2],label=code===0?'未标数据承载':code===1?'LTE · 代码 1':code===36?'NR · 代码 36':
    code===38?'NR · 代码 38':code==null?'代码未标':`代码 ${code}`;
   return row(p,'reg',`注册承载快照 · ${suffix}`,'band',code??label,{sub,label});
  }
  const [,,,code,mode,,available]=p.r,r=qmiRat(mode),valid=sub!=null&&r!=null&&r===bearerRat(code)&&
   (available===true||available==='true');
  const label=r??(mode==='kNoData'?'无数据承载':text(mode)||'模式未标');
  return row(p,'bearer',`有效订阅承载 · ${suffix}`,'band',label,
   {sub,source:'DATA.QMIDriver',rat:r,rule:'mode',valid});
 }

 function within(list,start,end,predicate){
  for(let i=timeBoundary(list,start);i<list.length&&list[i].t<=end;i++){
   if(predicate(list[i]))return true;
  }
  return false;
 }
 function buckets(list){
  const result=[];
  for(const a of list){
   const batch=result.at(-1);
   if(batch?.[0].t===a.t)batch.push(a);
   else result.push([a]);
  }
  return result;
 }
 function coherent(batch){
  const a=batch[0];
  return batch.every(b=>b.valid&&b.value===a.value&&b.before===a.before&&b.rat===a.rat)?a:null;
 }
 const sameSim=(a,b)=>a.sub==null||b.sub==null||a.sub===b.sub;
 function otherScope(list,a,b){
  return within(list,a.t,b.t,x=>x.id!==a.id&&sameSim(x,a)&&
   (x.iface==null||a.iface==null||x.iface===a.iface)&&
   (x.levelRat==null||a.levelRat==null||x.levelRat===a.levelRat));
 }
 function changeRow(p,switches){
  const [,old,next]=p.r,sub=sim(switchSubscription(p.r)),before=rat(old),value=rat(next);
  // The flat table omits the category. Recover it only from an exact, scoped mirror.
  const sources=new Set();
  const end=timeBoundary(switches,p.t,true);
  for(let i=timeBoundary(switches,p.t);i<end;i++){
   const a=switches[i];
   if(a.valid&&a.sub===sub&&a.before===before&&a.value===value)sources.add(a.source);
  }
  return row(p,'rat',`制式 · ${simLabel(sub)}`,'band',value??(text(next)||'未知制式'),
   {sub,before,source:sources.size===1?sources.values().next().value:'',rule:'edge',valid:before!=null&&value!=null&&before!==value});
 }

  function build(tracks){
  const records=k=>(tracks[k]?.records||[]).filter(p=>Number.isFinite(p.t));
  const eventRecords=new Map((raw.event||[]).map(r=>[r,{t:r[0],r}]));
  for(const k of ['net','voice','link','duplex'])for(const p of records(k))eventRecords.set(p.r,p);
  const events=[...eventRecords.values()].filter(p=>Number.isFinite(p.t)).sort(recordOrder);
   const breaks=events.filter(p=>logBreakNames.has(p.r[1])).map(p=>({t:p.t,end:p.end??p.t,sub:eventSubscription(p.r[4])}));
  // An archive-wide failure has no trustworthy sub-range in the exported payload.
   const incomplete=incompleteSources('unified_logs');
  const interrupted=(a,b)=>incomplete||breaks.some(x=>sameSim(x,a)&&x.t<=b.t&&x.end>=a.t);
  const switches=events.filter(p=>p.r[1]==='制式切换').map(switchNotice);
  const switchSources=new Map(),switchTargets=new Map(),nextSwitch=new Map();
  for(const a of switches)if(a.sub!=null)group(switchSources,a.id).push(a);
  for(const list of switchSources.values()){
   let previous=null;
   for(const batch of buckets(list)){
    const a=coherent(batch);
    if(a&&!otherScope(switches,a,a)&&!interrupted(a,a)){
     group(switchTargets,JSON.stringify([a.sub,a.value])).push(a);
     if(previous&&previous.value===a.before&&!otherScope(switches,previous,a)&&!interrupted(previous,a)){
      nextSwitch.set(switchKey(previous),switchKey(a));
     }
     previous=a;
    }else previous=null;
   }
  }
  for(const list of switchTargets.values())list.sort(recordOrder);

  // These rows are omitted from the existing visible tracks; they still have
  // to prevent a range from being inferred through the intervening observation.
  const noBearer=(raw.so||[]).filter(r=>r[4]==='kNoData'||r[6]===false||r[6]==='false').map(r=>({t:r[0],sub:sim(r[1])}));
  const deregistered=(raw.reg||[]).filter(r=>notRegistered.has(r[4])).map(r=>({t:r[0],sub:sim(r[1])}));
  const imsLost=events.filter(p=>p.r[1]==='IMS 注册快照'&&notRegistered.has(text(p.r[3]).split(/\s+/)[0]))
   .map(p=>({t:p.t,sub:eventSubscription(p.r[4])}));
  for(const list of [noBearer,deregistered,imsLost])list.sort(recordOrder);

  function modeAnchors(list,batches){
   const anchors=new Map(),byRat=new Map();
   for(const batch of batches){
    const a=coherent(batch);
    if(a)group(byRat,a.rat).push(a);
   }
   // One second is the existing cross-source association window. It matches
   // nearby notifications; it does not define continuity or bound state duration.
   const radius=1000;
   const nearest=(items,t)=>{
    const min=timeBoundary(items,t-radius),max=timeBoundary(items,t+radius,true);
    return uniqueNearest(items.slice(min,max),x=>Math.abs(x.t-t),radius);
   };
   for(const modes of byRat.values())for(const a of modes){
    const anchor=nearest(switchTargets.get(JSON.stringify([a.sub,a.rat]))||[],a.t);
    if(!anchor||nearest(modes,anchor.t)!==a)continue;
    const [from,to]=a.t<=anchor.t?[a,anchor]:[anchor,a];
    if(interrupted(from,to)||within(list,from.t,to.t,x=>x.t!==a.t))continue;
    anchors.set(a.t,anchor);
   }
   return anchors;
  }

  function lanesFor(entries){
   const lanes=[],byLane=new Map(),bySemantic=new Map();
   for(const a of entries.sort(recordOrder)){
    group(byLane,a.id).push(a);
    group(bySemantic,a.semantic).push(a);
   }
   for(const [id,list] of byLane){
    const first=list[0],{lane:label,kind,unit,semantic,rule}=first;
    const batches=buckets(list),anchors=rule==='mode'?modeAnchors(list,batches):new Map();
    const points=[],spans=[];
    let previous=null;
    for(const batch of batches){
     const a=coherent(batch),anchor=anchors.get(batch[0].t);
     const transition=Boolean(a&&(rule==='edge'||anchor));
     for(const x of batch)points.push({p:x.p,value:x.value,label:x.label,transition});
     if(previous&&a&&rule&&!interrupted(previous,a)&&!otherScope(bySemantic.get(semantic),previous,a)){
      let linked=false;
      if(semantic==='rat')linked=nextSwitch.get(switchKey(previous))===switchKey(a);
      else if(rule==='edge')linked=previous.value===a.before&&
       (semantic!=='bars'||!within(switches,previous.t,a.t,x=>sameSim(x,a)&&(!x.valid||x.sub==null||x.value!==a.levelRat)));
      else if(anchor&&previous.value!==a.value){
       const start=anchors.get(previous.t);
       const losses=semantic==='voice'?[imsLost]:semantic==='bearer'?[noBearer,deregistered]:[];
       linked=!!start&&nextSwitch.get(switchKey(start))===switchKey(anchor)&&
        !losses.some(list=>within(list,Math.min(start.t,previous.t),Math.max(anchor.t,a.t),x=>sameSim(x,a)));
      }
      if(linked)spans.push({start:previous.t,end:a.t,from:previous.p,to:a.p,value:previous.value,label:previous.label,explicit:false});
     }
     previous=a;
    }
    lanes.push({id,label,kind,unit,points,spans});
   }
   const labels=new Map();
   for(const lane of lanes)group(labels,lane.label).push(lane);
   for(const list of labels.values())if(list.length>1)list.forEach((lane,i)=>{lane.label+=` · 来源 ${i+1}`});
   return lanes;
  }

  const result={};
  for(const k of ['changes','voice','services','reg','link','duplex','net']){
   const entries=records(k).map(p=>k==='changes'?changeRow(p,switches):k==='reg'||k==='services'?tableRow(p):eventRow(p));
   if(entries.length)result[k]={lanes:lanesFor(entries)};
  }
  return result;
 }
 return {build};
})();

const SourceTiming=(()=>{
 const unknown='原始采样周期未知。';
 const change='发生变化时记录，无固定周期。';
 const notification='随系统通知记录，无固定周期。';
 const snapshot='诊断时获取的快照，无固定采样周期。';
 const guidance={
   changes:change,link:change,screen:notification,reporting:notification,event:notification,
  hist:notification,voice:notification,duplex:notification,failures:notification,
  registration:'随承载注册状态报告记录，无固定周期。',
  so:'随承载状态报告记录，无固定周期。',
  snap:'小区更新或查询触发快照，无固定周期。',
  hops:'按相邻小区快照推算组合变化，无固定周期。',
  chan:'按全包小区快照的频段和信道汇总，无固定采样周期。',
  config:'主载波配置上报时记录，无固定周期。',
  pcc:'主载波配置上报时记录，无固定周期。',
  bw:'设置接口带宽时记录，无固定周期。',
  upstream:'随系统带宽估算上报，原始采样周期未知。',
  flow:'每条为一份连接摘要，无固定采样周期。',
  stat:'按全包连接摘要的制式和阶段汇总，无固定采样周期。',
  ap:'随推送通道状态报告记录，原始采样周期未知。',
  advice:'事务触发后上报，时长以该条报告为准。',
  hi:'事务启动后采样，原始采样窗长未知。',
  pl:'随蜂窝活动状态记录，原始采样周期未知。',
  tcp:snapshot,queue:snapshot,stack:snapshot,
  sfa:'随系统报告记录无线状态快照，原始采样周期未知。',
  sfaq:'随系统报告记录各类队列延迟，原始统计窗长未知。',
  sfar:'随连接报告记录，报告时间可能按桶归集，原始统计窗长未知。',
  l2:'读取接口累计值和评分时记录，逐条接口未标明，记录间隔未知。',
  usage:'按每条记录起止时间之间的实际区间汇总。',
  apps:'按全包进程流量区间汇总，无固定采样周期。',
  bbdetail:'按原始起止偏移确定每段能量的实际区间。',
  dns:'按报告时区每小时（3,600 秒）汇总查询与通知，首尾可能不完整。',
  push:'按报告时区每小时（3,600 秒）汇总推送记录，首尾可能不完整。',
  cond:'按原始小时桶（3,600 秒）汇总各等级的应用使用时长。',
   all:'按全包基带消息的指标编号和类型汇总，统计周期依指标而异。',
   rrc:'状态切换时记录实际持续时间，无固定周期。',
   extraSignal:'仅保留筛选后的未标订阅补充测量，原始采样周期未知。'
 };
 const aliases={signal:'radio',state:'rrc',activity:'pl',reg:'registration',setting:'bw',up:'upstream',
  transaction:'hi',detail:'bbdetail',process:'usage',batches:'config'};
 const cache=new Map(),number=new Intl.NumberFormat('zh-CN',{maximumFractionDigits:3,useGrouping:false});
 const positive=v=>Number.isFinite(v)&&v>0;
 const records=src=>raw[src]||[];
 const duration=ms=>ms<1000?`${number.format(ms)} 毫秒`:`${number.format(ms/1000)} 秒`;
 function remember(src,variant,read){
  const id=JSON.stringify([src,variant]);
  if(!cache.has(id))cache.set(id,read());
  return cache.get(id);
 }
 function lengths(src,variant,getDuration,interval=false){
  return remember(src,variant,()=>{
   const values=records(src).filter(r=>Number.isFinite(r[0])).map(getDuration).filter(positive).sort((a,b)=>a-b);
   const median=quantile(values,.5);
   if(interval)return median==null?'按原始记录的区间计算均速，区间时长未知。':
    `按原始记录的区间计算均速，本包区间时长中位数为 ${duration(median)}。`;
   if(median==null)return '原始统计窗长未知。';
   const shortest=values[0],longest=values.at(-1);
   if(shortest===longest)return `本包原始窗长为 ${duration(median)}。`;
   const typical=values.filter(value=>value===median).length>values.length/2?'多为':'中位数为';
   const extreme=shortest<median?`最短 ${duration(shortest)}`:`最长 ${duration(longest)}`;
   return `原始窗长${typical} ${duration(median)}，${extreme}。`;
  });
 }
 function spacing(src,variant,stream,{prefix='',missing='原始记录间隔未知。',ending='。'}={}){
  return remember(src,variant,()=>{
   const gaps=[];
   // Compare timestamps within each stream before combining positive gaps.
   for(const series of timeGroups(records(src),stream).values()){
    for(let i=1;i<series.length;i++){
     const gap=series[i].t-series[i-1].t;
     if(positive(gap))gaps.push(gap);
    }
   }
   const median=quantile(gaps.sort((a,b)=>a-b),.5);
   return median==null?missing:`${prefix}本包记录间隔中位数约 ${duration(median)}${ending}`;
  });
 }
 function multiPowerlog(){
  return remember('powerlog','multiple',()=>{
   const source=raw.quality?.sources?.find(s=>s.id==='powerlog');
   return (source?.accepted??source?.seen??0)>1||
    (!source&&records('usage').some(r=>Number.isSafeInteger(r[5])&&r[5]>1));
  });
 }
 const powerNodes={power:'BB',voices:'BB-Voice',pssi:'BB-Pssi'};
 function text(src,key='',rat='',sim=null){
  if(Object.hasOwn(aliases,src))src=aliases[src];
  if(Object.hasOwn(guidance,src))return guidance[src];
  switch(src){
   case 'nrhist':return lengths(src,'',r=>r[2]);
   case 'ltehist':{
    const id=key==='lte816656'?816656:key==='lte816657'?816657:null;
    return lengths(src,id,r=>id==null||r[1]===id?r[2]:null);
   }
   case 'acct':return lengths(src,'',r=>r[1]);
   case 'speed':return lengths(src,'',r=>positive(r[1])?r[1]*1000:null,true);
   case 'energy':{
    const hour='原始小时桶（3,600 秒）',day='原始日桶（86,400 秒）';
    const bucket=key==='bbHour'||key==='pssiHour'?hour:key==='bbDay'||key==='pssiDay'?day:`${hour}或${day}`;
    return `按${bucket}汇总模型能量。`;
   }
   case 'radio':{
    const mode=key==='rssi'?'LTE':rat;
    const subscription=typeof sim==='string'&&/^\d+$/.test(sim)?Number(sim):sim;
    if(subscription!=null&&!knownSubscription(subscription))return '原始记录间隔未知。';
    // The QMI metrics share a reporting stream; retain the requested metric in the text cache.
    return remember(src,[key,mode,subscription],()=>spacing('signal',[mode,subscription],r=>
     knownSubscription(r[1])&&(subscription==null||r[1]===subscription)&&(r[2]==='NR'||r[2]==='LTE')&&
     (!mode||r[2]===mode)&&hasQmiMeasurement(r,3,7)?simRatKey(r[1],r[2]):null,{ending:'，非固定周期。'}));
   }
   case 'counter':{
    const byDatabase=remember('powerlog','counter',()=>multiPowerlog()||records('usage').some(r=>r[5]!=null));
    return spacing('usage','counter',r=>{
     if(!counterInterface||r[1]!==counterInterface||byDatabase&&!(Number.isSafeInteger(r[5])&&r[5]>0))return null;
     if(nonnegative(r[2])==null&&nonnegative(r[3])==null)return null;
     return JSON.stringify([r[5],r[4]]);
    },{prefix:'按接口记录累计读数，',missing:'按接口记录累计读数，原始记录间隔未知。'});
   }
   case 'power':{
    if(multiPowerlog())return '不同数据库的功率记录未逐条区分，原始记录间隔未知。';
    const node=Object.hasOwn(powerNodes,key)?powerNodes[key]:null;
    return spacing(src,node,r=>typeof r[1]==='string'&&r[1]&&(!node||r[1]===node)&&Number.isFinite(r[2])?
     JSON.stringify([r[1],r[4]]):null,{prefix:'按系统归集时刻记录，',missing:'模型功率的原始记录间隔未知。'});
   }
   case 'carrier':
    // The 300-second lookback in buildTables is only a snapshot comparison.
    if(multiPowerlog())return '基带周期上报来自未逐条区分的数据库，原始记录间隔未知。';
    return spacing(src,rat,r=>Number.isSafeInteger(r[1])&&(r[2]==='NR'||r[2]==='LTE')&&(!rat||r[2]===rat)?
     `${r[1]}/${r[2]}`:null,{prefix:'基带周期上报，',missing:'基带周期上报的原始间隔未知。'});
   default:return unknown;
  }
 }
 return {text};
})();

const SnapshotTimeline=(()=>{
 const fields={band:3,channel:4,cell:1,scs:7,bwp:9};
 const stopNames=new Set(['停机','蜂窝停机','基带停机','蜂窝关闭','飞行模式开启']);
 const scope=sub=>knownSubscription(sub)?sub:-1;
 const observedRat=value=>wirelessRat(value)??value;

 function interruptions(tracks,unknown){
  const stops=[];
  const stop=(t,sub,end=t)=>{
   if(Number.isFinite(t))stops.push({t,sub:scope(sub),end:Number.isFinite(end)?Math.max(t,end):t});
  };
  for(const {row} of unknown)stop(row[0],null);
  const events=new Map((raw.event||[]).map(r=>[r,{r,t:r[0]}]));
  for(const p of tracks.net?.records||[])events.set(p.r,p);
  for(const {r,t,end} of events.values()){
   const sub=eventSubscription(r[4]);
   if(logBreakNames.has(r[1])||stopNames.has(r[1]))stop(t,sub,end);
   else if(r[1]==='制式切换'){
    const edge=typeof r[3]==='string'&&/^(\S+)\s*→\s*(\S+)$/.exec(r[3]);
    // An unscoped or incomplete notice cannot give either endpoint a scope.
    if(!edge||observedRat(edge[1])!==observedRat(edge[2]))stop(t,sub);
   }
  }
  for(const r of raw.changes||[]){
   if(!r[1]||!r[2]||observedRat(r[1])!==observedRat(r[2]))stop(r[0],switchSubscription(r));
  }
  for(const r of raw.so||[]){
   if(r[4]==='kNoData'||r[6]===false||r[6]==='false')stop(r[0],r[1]);
  }
  for(const r of raw.reg||[]){
   if(notRegistered.has(r[4]))stop(r[0],r[1]);
  }
  const bySim=new Map();
  for(const x of stops.sort((a,b)=>a.t-b.t)){
   if(!bySim.has(x.sub))bySim.set(x.sub,[]);
   const list=bySim.get(x.sub);
   list.push({t:x.t,end:Math.max(x.end,list.at(-1)?.end??x.end)});
  }
  return (sub,start,end)=>[sub,-1].some(key=>{
   const list=bySim.get(key);
   return list&&list[timeBoundary(list,end,true)-1]?.end>=start;
  });
 }

 function snapshotValue(key,r){
  if(key==='scs')return snapshotScsValue(r);
  if(key==='bwp')return snapshotBwpValue(r);
  return r[fields[key]];
 }

 function usableSnapshot(r){
  if(!knownSnapshot(r)||snapshotConflict(r)||r[1].startsWith('U'))return false;
  return wirelessRat(r[2])==='NR'?r[3].startsWith('n')&&r[4]<=3279165:r[3].startsWith('B')&&r[4]<=65535;
 }

 // TS 38.104 v19.6.0 §5.4.3.1: global numbering, not per-band validation.
 // The ordinary raster starts at 3 because 2 is reserved for n200.
 function usableGscn(gscn){
  return Number.isSafeInteger(gscn)&&(gscn>=3&&gscn<=26639||
   gscn>=26640&&gscn<=31634||gscn>=33802&&gscn<=33804||gscn===41637||gscn===41638);
 }

 function spansFor(spans,batches,points,key,sub,interrupted){
  const config=key==='scs'||key==='bwp';
  const labelOf=key==='channel'?p=>`${p.r[3]} · ${p.v}`:key==='scs'?p=>`${p.v} kHz`:
   key==='bwp'?p=>`原码 ${p.v}`:p=>String(p.v);
  let run=[];
  function finish(){
   if(run.length<2)return;
   const runCount=run.reduce((count,x)=>count+x.count,0),runStart=run[0].first.t,runEnd=run.at(-1).last.t;
   for(let i=1;i<run.length;i++){
    const {last:from}=run[i-1],{first:to,rat}=run[i];
    if(to.t<=from.t)continue;
    spans.push({start:from.t,end:to.t,from,to,value:from.v,label:labelOf(from),sim:sub,rat,count:2,runCount,runStart,runEnd});
   }
  }
  for(const batch of batches){
   if(!batch){finish();run=[];continue}
   const first=points.get(batch[0].row),last=points.get(batch.at(-1).row);
   const row=batch[0].row,rat=wirelessRat(row[2]),value=snapshotValue(key,row),gscn=config?row[6]:null;
   const valid=value!=null&&(!config||usableGscn(gscn))&&
    batch.every(({row:r})=>points.get(r)?.v===value&&snapshotValue(key,r)===value&&(!config||r[6]===gscn))&&
    !interrupted(sub,first.t,last.t);
   const id=JSON.stringify([rat,row[3],key==='band'?null:row[4],key==='cell'||config?row[1]:null,gscn,value]);
   const prev=run.at(-1);
   if(!valid||prev&&(prev.id!==id||interrupted(sub,prev.last.t,first.t))){finish();run=[]}
   if(valid)run.push({id,first,last,rat,count:batch.length});
  }
  finish();
 }

 function build(tracks){
  const result={},pointsByKey=new Map(),rowTimes=new Map();
  // PCC messages and their batch summaries have no exported subscription or
  // serving cell. Only configuration carried by the scoped snapshot is eligible.
  for(const key of Object.keys(fields)){
   if(!tracks[key])continue;
   const points=new Map();
   for(const p of tracks[key].records||[]){
    if(!Number.isFinite(p.t))continue;
    points.set(p.r,p);
    rowTimes.set(p.r,snapshotTimes.get(p.r)??p.t);
   }
   pointsByKey.set(key,points);
   result[key]={spans:[]};
  }
  if(!pointsByKey.size||incompleteSources('unified_logs','unified_cell_snapshot'))return result;
  const groups=timeGroups(rowTimes.keys(),r=>scope(r[13]),r=>rowTimes.get(r));
  const interrupted=interruptions(tracks,groups.get(-1)||[]);
  for(const [sub,list] of groups){
   if(sub===-1)continue;
   const batches=snapshotBatches(list).map(batch=>{
    const id=snapshotKey(batch[0].row);
    return batch.every(({row:r})=>usableSnapshot(r)&&snapshotKey(r)===id)?batch:null;
   });
   for(const [key,points] of pointsByKey)spansFor(result[key].spans,batches,points,key,sub,interrupted);
  }
  for(const {spans} of Object.values(result))spans.sort((a,b)=>a.start-b.start||a.end-b.end||a.sim-b.sim);
  return result;
 }
 return {build};
})();
