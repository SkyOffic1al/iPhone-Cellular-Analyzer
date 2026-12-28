"use strict";
const $=id=>document.getElementById(id),D=buildTables(),rows=k=>D[k][3],esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;'),fmt=n=>Number(n).toLocaleString('zh-CN',{maximumFractionDigits:6}),clock=t=>new Date(t+zone).toISOString().slice(5,23).replace('T',' '),hm=t=>clock(t).slice(6,11),hms=t=>clock(t).slice(6,14),min=60000,hour=60*min,radio=rows('radio'),speed=rows('speed'),peak=speed.reduce((a,b)=>speedBounds(b)&&nonnegative(b[4])!=null&&(!a||a[4]<b[4])?b:a,null),sw=rows('changes'),
 last=Object.values(D).reduce((end,t)=>t[4].includes(0)?t[3].reduce((m,r)=>Number.isFinite(r[0])?Math.max(m,r[0]):m,end):end,Math.max(info.capture||0,speed.reduce((m,r)=>Math.max(m,speedBounds(r)?.[1]??0),0),rows('usage').reduce((m,r)=>Math.max(m,r[1]??0),0))),
 bands=[...new Set(rows('snap').map(r=>r[3]))],bandColors=Object.fromEntries(bands.map((k,i)=>[k,`hsl(${(210+i*137)%360} 76% 54%)`])),full=t=>new Date(t+zone).toISOString().slice(0,23).replace('T',' '),stamp=info.capture?full(info.capture).slice(0,19):'采集时间未知';
const button=(k,l,f)=>`<button class="ib" title="${l}" aria-label="${l}" onclick="${f}">${ic(k)}</button>`;
// Tooltip copy is independent of the detailed source notes in the schema.
const sourceIntros={
 radio:'蜂窝信号强度与质量的实测值。',
 speed:'接口区间均速及收发量。',
 changes:'蜂窝制式变化通知。',
 nrhist:'各档 NR 信号强度的原始权重。',
 rrc:'基带状态码变化。',
 registration:'蜂窝数据承载的注册状态。',
 so:'蜂窝承载模式与标志。',
 advice:'高带宽事务通知。',
 ltehist:'两项 LTE 指标的原始分档权重。',
 snap:'服务小区、频段和信道快照。',
 hops:'同一订阅相邻快照中的小区变化。',
 chan:'服务小区快照次数，按频段和信道统计。',
 config:'主载波及同批次配置。',
 carrier:'载波频段、信道和带宽。',
 acct:'基带状态累计时长与核对结果。',
 all:'各指标的基带消息数量与字段。',
 event:'蜂窝网络状态及注册通知。',
 pl:'蜂窝制式及系统信号等级。',
 tcp:'蜂窝 TCP 本端及远端往返时间。',
 flow:'蜂窝连接耗时、流量与路径估值。',
 stat:'按制式和协议阶段汇总连接耗时。',
 ap:'系统推送的 RTT 与 TCP 状态。',
 bw:'蜂窝接口的上下行速率设置值。',
 pcc:'主载波上下行中心频率和带宽。',
 sfa:'无线状况通知中的信号与链路读数。',
 sfaq:'各发送队列的等待时长。',
 l2:'蜂窝接口的链路质量与累计流量。',
 usage:'各进程的蜂窝收发量。',
 apps:'蜂窝收发数据完整的进程流量汇总。',
 counter:'蜂窝接口累计收发字节数。',
 hist:'蜂窝激活、注册及设置状态。',
 power:'系统模型估算的基带功率。',
 queue:'发送队列的出队、丢弃和拥塞计数。',
 stack:'网络协议及接口累计计数。',
 dns:'蜂窝 DNS 查询和响应计数。',
 push:'蜂窝推送与唤醒计数。',
 voice:'语音服务及 IMS 注册。',
 duplex:'上下行使用不同频率（FDD）或时隙（TDD）。',
 link:'链路评分及信号等级变化。',
 upstream:'基带带宽估值与近时接口设置。',
 energy:'基带及 Pssi 模型能量。',
 bbdetail:'基带区间能量估算及修正。',
 cond:'不同信号等级下的应用使用时长。',
 hi:'高带宽事务启动后的收发速率。',
 reporting:'信号上报的开始及停止。',
 screen:'系统报告的显示活动状态。',
 extraSignal:'未标订阅的补充 NR 测量。',
 failures:'蜂窝业务异常通知。',
 sfar:'明确使用蜂窝的 TCP 延迟及重传读数。'
};
const metricIntros={
 rs:'参考信号接收功率（RSRP）。',
 rq:'参考信号接收质量（RSRQ）。',
 sn:'接收信号与噪声的比值（SNR）。',
 rssi:'LTE 测量带宽内的总接收功率（RSSI）。',
 band:'服务小区快照中的频段。',
 cell:'匿名服务小区组合。',
 channel:'服务小区快照中的信道。',
 bw:'主载波配置的下行带宽。',
 freq:'主载波配置的下行中心频率。',
 upbw:'主载波配置的上行带宽。',
 upfreq:'主载波配置的上行中心频率。',
 scs:'NR 同步信号块（SSB）的子载波间隔。',
 bwp:'BWP 支持标志原码，不代表带宽或激活状态。',
 cc:'基带周期报告中的载波信道。',
 rx:'原区间平均接收速率。',
 tx:'原区间平均发送速率。',
 estimate:'系统写入接口的下行速率设置值。',
 upest:'系统写入接口的上行速率设置值。',
 counter:'蜂窝接口累计接收量。',
 out:'蜂窝接口累计发送量。',
 rtt:'蜂窝连接往返时间（RTT）。',
 dns:'域名解析耗时。',
 tls:'TLS 1.3 会话建立耗时。',
 duration:'连接摘要中的连接时长。',
 retrans:'连接摘要中的重传字节数。',
 srtt:'系统推送连接的平滑往返时间。',
 jitter:'系统推送连接的往返时间波动。',
 bars:'系统报告的蜂窝信号等级。',
 services:'有效订阅的数据承载模式。',
 state:'基带状态及持续时间。',
 acct:'原窗口内状态 2 的累计时长。',
 histnr:'NR 信号分档权重占比。',
 sfa:'无线状况报告中的接收功率。',
 queue:'各发送队列的平均等待时间。',
 lqm:'系统报告的链路质量评分。',
 lte816656:'LTE 816656 各组末两档的合计占比。',
 lte816657:'LTE 816657 各组末两档的合计占比。',
 voices:'基带语音模型功率。',
 pssi:'Pssi 节点模型功率。',
 sdDown:'上游日志的下行带宽估值。',
 sdUp:'上游日志的上行带宽估值。',
 pathDown:'连接摘要中的路径下行带宽估值。',
 pathUp:'连接摘要中的路径上行带宽估值。',
 afterRx:'高带宽事务启动后的接收速率。',
 afterTx:'高带宽事务启动后的发送速率。',
 bbEnergy:'修正后的基带模型能量。',
 bbHour:'基带模型能量。',
 bbDay:'基带模型能量。',
 pssiHour:'Pssi 模型能量。',
 pssiDay:'Pssi 模型能量。',
 qBE:'普通数据队列的平均等待时间。',
 qVI:'视频队列的平均等待时间。',
 qVO:'语音队列的平均等待时间。',
 qAV:'流式音视频队列的平均等待时间。',
 extraSignal:'未标订阅的补充 NR 接收功率。',
 pointDistribution:'信号强度各档测量点占比。',
 lteBins:'LTE 原始档位的权重占比。',
 signalCoverage:'本订阅的信号测量记录。',
 eventSignal:'制式通知前后的信号；未标订阅仅比时间。',
 pairedSignal:'同一条信号记录的两项读数。',
 changesAround:'制式通知前后各 5 秒的记录。',
 matrix:'相隔不超过 1 秒的相邻信道观测变化。',
 rsMedian:'选区内接收功率的中位数。',
 snMedian:'选区内信噪比的中位数。',
 bandCount:'选区内各频段的服务小区快照数。',
 changeCount:'选区内的制式变化通知数。',
 rxPeak:'选区内最高的下行区间均速。',
 txPeak:'选区内最高的上行区间均速。',
 rttMedian:'选区内蜂窝连接 RTT 中位数。',
 rttCount:'选区内有有效 RTT 的连接摘要数。',
 stateCount:'与选区相交的基带状态区间。',
 acctCount:'与选区相交的状态统计窗口。',
 nrCount:'与选区相交的有效 NR 分档窗口。',
 powerPeak:'选区内最高的基带模型功率。'
};
function sourceHelp(src,key='',rat='',sim=null){
 const level=src==='cond'&&/^app[0-4]$/.test(key)?`信号等级 ${key.at(-1)} 下的应用使用时长。`:null;
 const lteBins=src==='ltehist'&&key.startsWith('lteBins:');
 const metric=lteBins?'lteBins':key;
 const intro=level||(Object.hasOwn(metricIntros,metric)?metricIntros[metric]:sourceIntros[src]);
 const timing=SourceTiming.text(src,lteBins?key.slice('lteBins:'.length):key,rat,sim);
 const scopedTiming=src==='radio'&&sim!=null?timing.replace(/^本包/,''):timing;
 return intro?intro+scopedTiming:scopedTiming;
}
const hint=(title,body)=>body?`<button type="button" class="hint" aria-label="${esc(title)}说明" aria-description="${esc(body)}" data-title="${esc(title)}" data-help="${esc(body)}">${ic('info',15)}</button>`:'';
const helpPopup=$('tip');
let tipTarget=null,tipTapped=false;
function hideTip(){
 tipTarget=null;tipTapped=false;helpPopup.hidden=true;
 if(helpPopup.parentElement!==document.body)document.body.append(helpPopup);
}
function hideTipIn(container){if(container?.contains(tipTarget))hideTip()}
function showTip(b,tapped=false){
 const parent=b.closest('dialog')??document.body;
 if(helpPopup.parentElement!==parent)parent.append(helpPopup);
 tipTarget=b;tipTapped=tapped;helpPopup.textContent=b.dataset.help;helpPopup.hidden=false;positionTip(b);
}
function positionTip(b){
 const t=helpPopup;
 const r=b.getBoundingClientRect(),below=r.bottom+t.offsetHeight+8<=innerHeight||r.top<t.offsetHeight+8;
 t.style.left=clamp(r.left-20,8,innerWidth-t.offsetWidth-8)+'px';
 t.style.top=clamp(below?r.bottom:r.top-t.offsetHeight,8,innerHeight-t.offsetHeight-8)+'px';
}
function setHelp(container,title,body){
 const button=container.firstElementChild;
 if(button?.dataset.title===title&&button.dataset.help===body)return;
 hideTipIn(container);container.innerHTML=hint(title,body);
}
function drawer(v){if(innerWidth<861)document.body.classList.toggle('drawer',v??!document.body.classList.contains('drawer'));else if(v===undefined)document.body.classList.toggle('fold')}
function theme(){dark=!dark;document.documentElement.classList.toggle('dark',dark);$('theme').innerHTML=ic(dark?'sun':'moon');view?.redraw()}

function tables(keys){$('records').innerHTML=`<section class="card data"><div class="title"><h3>记录明细</h3><label id="scopeLabel"><input type="checkbox" id="inRange" onchange="filterRows()"> 仅当前时段</label><div class="flex"><span class="tablePicker"><select aria-label="选择数据表" id="which" onchange="choose(this.value)">${keys.map(k=>`<option value="${k}">${D[k][0]} · ${fmt(rows(k).length)}</option>`).join('')}</select><span id="tableHelp"></span></span><label class="search">${ic('search',15)}<input aria-label="搜索当前表" id="query" type="search" placeholder="搜索当前表" oninput="filterRows()"></label><button class="plain" onclick="csv()" aria-label="下载 CSV">${ic('down',15)} CSV</button></div></div><div id="grid"></div><div class="pager" id="pager"></div></section>`;choose(keys[0])}
function choose(k){
 tableState={k,page:0,sort:-1,dir:1};$('query').value='';
 setHelp($('tableHelp'),D[k][0],sourceHelp(k));
 $('tableNote')?.remove();
 $('tableCoverageStatus')?.remove();
 const note=tableNotes[k];
 if(note)$('grid').insertAdjacentHTML('beforebegin',`<p class="muted" id="tableNote">${esc(note)}</p>`);
 filterRows();
}
function cellText(k,v,j,detail=false){
 if(v==null||v==='')return '—';
 const invalid=k==='flow'&&j>=4&&j<=8&&flowValue({[j]:v},j)==null||
  (k==='radio'&&j===2||k==='extraSignal'&&j===1)&&qmiRsrp(v)==null||
  k==='radio'&&j>=3&&j<=5&&radioValue(v)==null||k==='pcc'&&j>=2&&pccValue(v)==null;
 if(invalid)return detail?`无效（原值 ${v}）`:'无效';
 return D[k][4].includes(j)?clock(v):String(v);
}
function sortRows(j){let s=tableState;if(j!==undefined){s.dir=j===s.sort?-s.dir:1;s.sort=j;s.page=0}j=s.sort;if(j>=0)s.data.sort((a,b)=>{
 const field=r=>s.k==='flow'&&j>=4&&j<=8?flowValue(r,j):r[j];let x=field(a),y=field(b);
 if(x==null||y==null)return (x==null)-(y==null);
 return s.dir*(Number.isFinite(x)&&Number.isFinite(y)?x-y:String(x).localeCompare(String(y),'zh-CN',{numeric:true}));
 });drawRows()}
const fieldUnits={ms:'毫秒',s:'秒',B:'字节',dB:'dB',dBm:'dBm',MHz:'MHz',kHz:'kHz',
 Mbps:'兆比特/秒',Kbps:'千比特/秒',Bps:'字节/秒',bps:'比特/秒',mWh:'毫瓦时',mW:'毫瓦',
 'µW（模型）':'微瓦','µWh（模型）':'微瓦时'};
// Use the original column name for source-specific meanings and share only equivalent fields.
const fieldHelp={
 时间:'这条记录的时间，按归档时区显示',制式:'日志标注的网络制式，如 NR（5G）或 LTE（4G）',
 订阅:'日志标注的 SIM 订阅编号，空白表示未标注',指标ID:'诊断日志用来区分不同指标的编号',
 窗口末端:'原始统计窗口的结束时刻',窗口:'这条记录的原始统计窗口长度',基带时间:'原始基带时钟报告的时刻',
 校准时间:'按系统时钟偏移校正后的时间',日志时间:'连接摘要写入日志的时刻',报告时间:'系统记录这份报告的时刻',
 起点:'流量计数区间的开始时刻',终点:'流量计数区间的结束时刻',区间起点:'原始统计区间开始的时刻',区间终点:'原始统计区间结束的时刻',
 RSRP:'参考信号的接收功率，通常越接近 0 越强',RSRQ:'参考信号的接收质量，受干扰等因素影响',
 SNR:'接收信号相对噪声的强弱',RSSI:'LTE 测量带宽内的总接收功率',
 原制式:'通知所报的切换前网络制式',新制式:'通知所报的切换后网络制式',前状态:'本次转换之前的基带状态码',新状态:'本次转换之后的基带状态码',前状态时长:'转换前的状态持续了多久',
 serviceOpt:'系统记录的数据承载代码，如 1 代表 LTE',数据指示:'系统为蜂窝数据服务报告的网络指示',注册状态:'系统标注的蜂窝注册状态',
 近时承载:'时间相近且匹配的承载通知内容',延后:'注册时间减去所匹配的承载通知时间',近时双工:'同订阅、同制式的近时双工通知值',
 双工对照时差:'匹配的双工通知时间减去注册时间',QMI掩码:'基带报告的承载标志位原码',Apple掩码:'系统报告的承载标志位原码',
 模式:'日志标注的蜂窝数据承载模式',标志:'本条承载通知列出的附加标志',可用:'本条记录是否标为数据承载可用',
 事务时长:'该次高带宽事务报告的持续时间',
 组合:'由制式、频段、信道和小区标识组成的匿名编号',频段:'服务载波所用的频段，如 n78 或 B3',信道:'用来标识载波频率的信道编号',频段号:'基带报告的载波频段原始编号',
 参考频率:'NR 为同步信号频率，LTE 由下行信道换算',GSCN:'同步信号编号，用来换算 NR 参考频率',SSB间隔:'NR 同步信号块的子载波间隔',
 带宽原值:'设备报告的带宽原码，保留原始取值',BWP原值:'设备报告的带宽部分支持标志',PMax原值:'小区配置的功率参数原码，不是手机发射功率',
 触发源:'触发这条服务小区快照的来源',对照时差:'本条快照与匹配小区记录的时差',近时组记录数:'与本条快照归入同一近时组的记录数',
 近时组状态:'同组快照的组合是否一致，或订阅是否未知',前组合:'变化前一侧的匿名小区组合编号',后组合:'变化后一侧的匿名小区组合编号',
 前信道:'变化前快照报告的信道编号',后信道:'变化后快照报告的信道编号',前频段:'变化前最后一条快照的服务频段',后频段:'变化后第一条快照的服务频段',
 变化类别:'变化涉及的制式、频段、信道或小区组合',前快照时间:'前一组合最后一条快照的时刻',相隔:'前组合末条与后组合首条的时间差',
 标记:'相邻组合变化的观测条件，如两侧各持续上报至少五秒',组合数:'此频段、此信道下观测到的不同小区组合数',
 有效条目:'匹配配置批次中报告的有效条目数量',重复上行项:'同批次的多条上行配置是否相同',
 上行项数:'匹配配置批次里记录的上行配置条数',批次对照时差:'配置批次时间减去主载波记录时间',
 上行带宽:'主载波配置的上行带宽',下行带宽:'主载波配置的下行带宽',上行中心:'主载波配置的上行中心频率',下行中心:'主载波配置的下行中心频率',
 空辅槽数:'周期报告中标为空的辅载波槽位数',信道数:'上报前 300 秒内同制式快照的不同信道数',末条信道:'可明确归属的最后一条对照快照所用的信道',
 对照:'周期载波与近时同制式快照的匹配结果',匿名组合数:'对照窗口内不同匿名小区组合的数量',已知订阅数:'对照窗口内明确标注的不同订阅数',
 末条快照时差:'窗口内末条可归属快照的时间减去周期上报时间',
 两桶和:'原始统计的桶 2 与桶 20 时长之和',状态2积分:'同一窗口内状态 2 区间的覆盖时长',误差:'两桶之和与状态 2 覆盖时长的绝对差',
 分组:'按桶 17 或桶 18 是否非零给窗口分组','816730合计':'与窗口匹配的 816730 指标合计原值',积分核对:'说明该窗能否用状态记录核对时长及原因',
 消息数:'该指标和消息类型在整份诊断中的记录数',首条:'该组最早一条基带消息的时刻',末条:'该组最后一条基带消息的时刻',
 数值字段:'该组消息上报过的顶层数值字段编号',嵌套条数:'该组消息内包含的嵌套记录数',嵌套字段:'嵌套记录中出现过的字段编号',
 来源:'写入这条记录的组件或日志分类',详情:'事件日志报告的状态、变化值或其他内容',事件:'系统通知所报告的事件类型',
 signalBars:'系统报告的信号等级，不能换算为 dBm',系统偏移秒:'校准记录时间时使用的系统时钟偏移（秒）',
 协议:'快照中所列连接的传输协议',Local_RTT:'TCP 快照的本端往返时间',Remote_RTT:'TCP 快照的远端往返时间',
 阶段:'连接摘要所属的协议阶段或类型',LQM:'系统报告的链路质量评分或类别',RTT:'本条连接摘要的消息往返时间',
 DNS:'这条连接摘要报告的域名解析耗时',持续:'连接摘要报告的整条连接持续时间',
 'TLS1.3':'连接建立 TLS 1.3 加密会话的阶段耗时',重传字节:'日志报告的重新发送数据量（字节）',乱序字节:'日志报告的未按原顺序到达的数据量（字节）',
 ECN发:'发送的支持显式拥塞通知（ECN）的包数',ECN确认:'收到确认的 ECN 包数',ECN标记:'带有拥塞标记的 ECN 包数',ECN丢失:'被报告丢失的 ECN 包数',
 估计上行:'连接路径的上行带宽估值，保留日志单位',估计下行:'连接路径的下行带宽估值，保留日志单位',
 路径估计上行:'连接路径的上行带宽估值，已换算',路径估计下行:'连接路径的下行带宽估值，已换算',
 摘要行:'整包分组内符合此制式和阶段的连接记录数',有效RTT:'分组中报告有效往返时间的连接记录数',
 P50:'整包分组内有效往返时间的中位数',P95:'整包分组内约 95% 的有效往返时间不超过此值',RTT最大:'分组内有效往返时间的最大值',
 DNS有值:'分组内报告域名解析时长的连接摘要数，包含零毫秒',DNS中位:'分组内有效域名解析耗时的中位数',阶段中位:'分组内有效协议阶段耗时的中位数',
 重传非零行:'分组内有重传字节的连接摘要数',乱序非零行:'分组内有乱序字节的连接摘要数',
 SRTT:'推送连接经过平滑的往返时间',RTT波动:'系统报告的推送连接往返时间波动',BW:'发送端估计的连接带宽',
 CWND:'发送端用来限制未确认数据量的原始拥塞窗口',SND_WND:'连接对端通告的接收窗口原值',RTO:'TCP 等待确认超过这个时长就可能重传',
 未获ACK:'发送后尚未收到确认的原始计数',TX:'推送 TCP 日志的发送计数原值',RX:'推送 TCP 日志的接收计数原值',RETX:'推送 TCP 日志的重传计数原值',
 上行按原文:'按原日志所标单位换算的接口上行设置值',下行按原文:'按原日志所标单位换算的接口下行设置值',
 业务明确走蜂窝:'报告是否明确标明该业务使用蜂窝接口',评分:'系统报告的蜂窝状况评分原值',KnownGood:'系统报告的链路是否已知可用的标志',
 SliceActive:'系统报告的网络切片是否活动的标志',Rx字节:'报告中的蜂窝接收数据量（字节）',Tx字节:'报告中的蜂窝发送数据量（字节）',
 Rx包:'这份无线状态报告记录的蜂窝接收包数',Tx包:'这份无线状态报告记录的蜂窝发送包数',UARFCN原值:'报告中名为 UARFCN 的信道字段原值',
 最小原值:'发送队列最短等待时长的原始值',平均原值:'发送队列平均等待时长的原始值',最大原值:'发送队列最长等待时长的原始值',
 最小:'本报告该队列的最短等待时长',平均:'本报告该队列的平均等待时长',最大:'本报告该队列的最长等待时长',
 门限:'链路日志中的阈值字段，保留原值',InactiveTime:'小区未活动时长的原始字段，单位未确认',
 进程代号:'此来源为进程分配的匿名编号',应用代号:'此来源为应用分配的匿名编号，空白表示未标注',
 CellIn:'该进程在本区间接收的蜂窝数据量',CellOut:'该进程在本区间发送的蜂窝数据量',明细行:'纳入该进程汇总的原始流量区间数',
 DownBytes:'截至该条记录时接口累计收到的字节数',UpBytes:'截至该条记录时接口累计发出的字节数',
 下行回退:'累计接收值比前一条可比记录低时标为 1',上行回退:'累计发送值比前一条可比记录低时标为 1',数据库序号:'本条累计读数所属的 Powerlog 数据库编号',
 状态或枚举:'通知报告的原始状态值或枚举代码',根节点:'该模型读数所属的归集节点，例如 BB',
 Power原值:'系统模型功率的原始值',模型功率:'由模型原值换算的功率，不是射频发射功率',
 接口:'快照中该计数所属的网络接口名',队列组:'系统分配的发送队列组编号',出队包:'截至快照已从发送队列取出的包数',出队字节:'从发送队列取出的数据量（字节）',
 目标延迟:'系统配置的队列等待目标值',停滞:'系统记录的发送队列停滞次数',失败:'发送队列报告的失败次数',溢出:'发送队列满时被丢弃的包数',
 早丢弃:'未等队列装满就提前丢弃的包数',内存失败:'队列尝试分配内存失败的次数',重复重传:'队列报告的重复重传计数',拥塞丢弃:'因拥塞被队列丢弃的包数',
 CE标记:'队列标记为发生拥塞的包数',L4S包:'队列归入 L4S 低延迟流量的包数',字段:'该计数器在诊断快照中的名称',
 小时:'按归档时区划分的该小时起点',查询发送:'此小时的 DNS 查询发送日志数',接受响应:'此小时的 DNS 响应接收日志数',
 NoError:'DNS 响应中报告成功的次数',NXDomain:'DNS 响应中报告域名不存在的次数',NotImplemented:'DNS 响应中报告操作不受支持的次数',
 参数禁止:'DNS 路径报告因参数受限而禁止的通知数',蜂窝拒绝:'DNS 路径报告蜂窝访问被拒绝的通知数',超时提示:'日志报告 DNS 操作超时的次数',
 记录数:'此小时内记录的蜂窝推送条数',DidWake合计:'推送记录中唤醒标记的合计，缺值不推算',Size合计:'推送记录中大小字段的合计，缺值留空',
 上游时间:'上游日志报告带宽估值的时间',上游上行:'基带上游日志估算的上行带宽',上游下行:'基带上游日志估算的下行带宽',
 接口上行原文:'与上游估值匹配的接口上行设置原值',接口下行原文:'与上游估值匹配的接口下行设置原值',设置滞后:'接口设置的时间减去上游估值报告时间',
 原桶时间:'原始小时桶或日桶的时间标签',粒度:'该能量记录归入小时桶还是日桶',归因行数:'计入该桶的原始能量归因记录数',
 节点数:'该桶内参与归集的模型节点数',Energy原值:'能量模型报告的原始总量（按微瓦时解释）',模型能量:'由原始归因桶换算的模型能量',
 Energy:'修正前的区间模型能量原值',CorrectionEnergy原值:'用于增加或扣减模型能量的原始修正量',修正后:'模型能量与修正量相加后的区间总量',
 归集时间:'系统汇集这段模型能量的基准时刻',StartOffset:'区间起点相对归集时间的偏移',EndOffset:'区间终点相对归集时间的偏移',
 小时桶:'应用使用时长所属的原始小时桶',应用记录数:'这一小时同一等级下参与汇总的应用记录数',使用时长合计:'此等级下各应用使用蜂窝的时间之和，可重叠',
 入库时间:'高带宽事务写入 Powerlog 的时刻',原因标签:'按已知启动原因代码映射的事务标签',
 上报动作:'系统通知本订阅开始还是停止上报信号',显示活动:'系统报告显示进入活动或非活动状态',通知内容:'异常通知中记录的具体内容',
 日志来源:'写入这条异常通知的日志组件或分类',当前RTT:'本次蜂窝 TCP 报告中的当前往返时间',平滑RTT:'根据多次测量平滑后的 TCP 往返时间',
 最佳RTT:'本次 TCP 报告中的最佳往返时间',RTT偏差:'本次报告的 TCP 往返时间波动量',连接:'TCP 报告的建立连接耗时',
 握手:'TCP 报告中建立协议会话的握手耗时',SYN重传次数:'建立 TCP 连接时重发 SYN 请求的次数',数据停滞次数:'TCP 报告的数据传输停滞次数',
 重传:'本次 TCP 报告中重新发送的数据量',乱序:'本次 TCP 报告中未按原顺序到达的数据量',
 ECN发送包:'发送的支持显式拥塞通知（ECN）的包数',ECN确认包:'收到确认的 ECN 包数',ECN标记包:'收到拥塞标记的 ECN 包数',ECN丢失包:'被报告丢失的 ECN 包数'
};
const sharedFields={
 notice:{时间:'发出该通知或生成快照的时刻'},
 transaction:{原因码:'系统报告的高带宽事务启动原因代码'}
};
const fieldByTable={
 radio:{时间:'本条蜂窝信号测量通知的时刻，按归档时区显示'},
 extraSignal:{时间:'这条未标订阅的 NR 测量报告时刻'},
 speed:{时长_s:'本次测速区间持续的时间',接收_B:'原始测速区间内接收的数据量',发送_B:'原始测速区间内发送的数据量',
  下行_Mbps:'测速区间内的平均接收速率',上行_Mbps:'测速区间内的平均发送速率'},
 changes:{时间:'系统发出制式变化通知的时刻'},
 nrhist:{窗口_ms:'这条 NR 信号分档记录的原始窗口时长'},ltehist:{窗口_ms:'这条 LTE 信号分档记录的原始窗口时长'},
 advice:{...sharedFields.transaction,时间:'高带宽事务通知的写入时刻',类型:'区分事务进行中的报告与最终报告',原文:'日志启动原因代码对应的原文标签',
  Rx原值:'通知所报事务开始后的接收速率原值，单位未确认',Tx原值:'通知所报事务开始后的发送速率原值，单位未确认'},
 so:{时间:'系统报告数据承载标志的时刻'},snap:{时间:'服务小区快照的上报时刻'},hops:{时间:'变化后首条服务小区快照的时刻'},
 chan:{快照数:'整包中此频段和信道的服务小区快照次数'},config:{时间:'主载波报告的时刻，作为批次对照基准'},
 carrier:{快照数:'周期上报前 300 秒内同制式服务小区快照的条数'},all:{类型:'基带诊断消息的报告类型'},
 event:sharedFields.notice,voice:{...sharedFields.notice,详情:'语音或 IMS 注册通知所报的状态'},
 duplex:{...sharedFields.notice,详情:'通知所报的双工方式，FDD 分频率，TDD 分时隙'},
 link:{...sharedFields.notice,详情:'通知所报的链路评分或信号等级前后变化'},
 flow:{阶段_ms:'本条连接摘要报告的协议阶段耗时',收字节:'本条连接摘要报告的接收字节数',发字节:'本条连接摘要报告的发送字节数',
  收包:'此连接摘要记录的接收数据包数',发包:'此连接摘要记录的发送数据包数'},
 ap:{时间:'系统推送连接写入 TCP 状态的时刻',RTT_ms:'推送连接报告的当前往返时间'},
 bw:{时间:'系统写入蜂窝接口速率设置的时刻',上行_bps:'蜂窝接口的上行速率设置原值',下行_bps:'蜂窝接口的下行速率设置原值'},
 pcc:{时间:'系统写入主载波配置的时刻',上行_MHz:'主载波配置的上行中心频率',下行_MHz:'主载波配置的下行中心频率'},
 sfa:{等级:'SFA 报告的蜂窝信号等级',频段:'SFA 报告的蜂窝频段标识'},
 sfaq:{类别:'发送队列的业务优先级类别'},
 l2:{时间:'系统读取接口链路数据的时刻',收字节:'接口截至本次读取的累计接收字节数',发字节:'接口截至本次读取的累计发送字节数',
  收包:'接口截至本次读取的累计接收包数',发包:'接口截至本次读取的累计发送包数'},
 apps:{接收_B:'该进程纳入汇总的蜂窝接收总量',发送_B:'该进程纳入汇总的蜂窝发送总量',合计_B:'该进程接收与发送的蜂窝数据总量'},
 counter:{时间:'读取接口累计收发计数的时刻'},hist:{...sharedFields.notice,类别:'系统通知所属的状态类别'},
 power:{时间:'系统归集模型功率的时刻'},queue:{类别:'快照中发送队列的优先级类别'},
 stack:{来源:'报告该计数的协议或网络组件',原值:'保留该字段的原始计数，不换算单位'},
 energy:{时间校准:'原桶时间是否经过校准，或只能近似定位'},
 bbdetail:{持续_ms:'模型能量区间的起点到终点所跨的时间'},
 cond:{等级:'应用使用时间所属的系统信号等级（0 至 4）'},
 hi:{...sharedFields.transaction,Rx原值:'事务启动后日志记录的接收速率（千比特/秒）',Tx原值:'事务启动后日志记录的发送速率（千比特/秒）',
  Rx_Mbps:'事务启动后的接收速率，已换算',Tx_Mbps:'事务启动后的发送速率，已换算'},
 reporting:{时间:'收到开启或停止信号上报通知的时刻'},
 screen:{时间:'显示活动通知记录的时刻',时间校准:'显示活动时刻已校准或仅可近似定位'},
 failures:{时间:'异常通知写入日志的时刻',类别:'异常通知的类型，如路径受限或超时',原因码:'日志报告的异常原因代码，没有上报时留空'},
 sfar:{接收_B:'此 TCP 报告记录的接收数据量',发送_B:'此 TCP 报告记录的发送数据量'}
};
function columnHelp(k,h){
 const suffix=h.lastIndexOf('_'),unit=fieldUnits[h.slice(suffix+1)];
 const name=unit?h.slice(0,suffix):h,index=Number(h.slice(1));
 let intro=fieldByTable[k]?.[h]??fieldHelp[name];
 if(/^档\d+$/.test(h))intro=k==='nrhist'?`${index<6?'空闲':'连接'}状态第 ${1+index%6} 档的原始权重`:`LTE 原始档位 ${index} 的权重`;
 if(/^桶\d+$/.test(h))intro=`原始${h}累计时长（毫秒）`;
 return intro?intro+(unit?`（${unit}）`:'')+'。':unit?`单位：${unit}。`:'';
}
function trackOf(k,r){if(k=='energy')return energyKey(r);if(k=='cond')return 'app'+r[1];if(k=='sfaq')return queueKey(r);if(k=='flow')return flowValue(r,4)!=null?'rtt':'flow';if(k==='radio')return signalTrack(r);if(k==='speed')return nonnegative(r[4])!=null?'rx':'tx';if(k==='counter')return Number.isFinite(r[1])?'counter':'out';if(k=='ltehist')return 'lte'+r[1];if(k=='power')return {BB:'power','BB-Voice':'voices','BB-Pssi':'pssi'}[r[1]];if(k=='so')return 'sig';if(k=='pcc')return 'bw';return Object.keys(tracks).find(x=>tracks[x].src===k)||''}
function drawRows(){let {k,data,page,sort,dir}=tableState,[,cols,,,dates]=D[k],max=Math.max(1,Math.ceil(data.length/20)),go=dates.includes(0);hideTipIn($('grid'));$('grid').innerHTML=`<div class="wide"><table><thead><tr>${cols.map((h,j)=>`<th${sort===j?` aria-sort="${dir>0?'ascending':'descending'}"`:''}><button onclick="sortRows(${j})">${esc(h.replace('_',' / '))}${sort===j?`<span class="sortIcon${dir>0?' ascending':''}">${ic('chev',12)}</span>`:''}</button>${hint(h.replace('_',' / '),columnHelp(k,h))}</th>`).join('')}</tr></thead><tbody>${data.slice(page*20,page*20+20).map((r,i)=>`<tr>${cols.map((_,j)=>`<td>${go&&j==0?`<button class="stamp" onclick="locate(${page*20+i})" title="定位到对应记录">${clock(r[j])}</button>`:esc(cellText(k,r[j],j))}</td>`).join('')}</tr>`).join('')}</tbody></table>${data.length?'':'<p class="muted">没有匹配的记录</p>'}</div>`;$('pager').innerHTML=`<span>共 ${fmt(data.length)} 条${go?' · 点击时间定位':''}</span><button ${!page?'disabled':''} onclick="turn(-1)">上一页</button>${page+1} / ${max}<button ${page+1>=max?'disabled':''} onclick="turn(1)">下一页</button>`}
function turn(n){tableState.page+=n;drawRows()}
function csv(){let {k,data}=tableState;const [,cols,,,dates]=D[k],quote=v=>'"'+(typeof v==='string'&&/^[=+@\-\t\r]/.test(v)?"'":"")+String(v??'').replaceAll('"','""')+'"',lines=[cols.map(quote).join(','),...data.map(r=>cols.map((_,j)=>quote(r[j]==null?'':dates.includes(j)?full(r[j]):r[j])).join(','))],a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'}));a.download='cellular_'+D[k][0]+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
const tracks={},blue='#1285fa',teal='#00a891',purple='#8963eb',orange='#f28a34',pink='#e8578b',get=j=>r=>r[j],sum=a=>a.reduce((s,x)=>s+x,0);
const hist=r=>r.slice(3,9).map((x,j)=>nonnegative(x)!=null&&nonnegative(r[j+9])!=null?x+r[j+9]:NaN);
const percent=r=>{const h=hist(r),p=ratio(h[4]+h[5],sum(h));return p==null?null:100*p};
const nrModeLabels={all:'空闲 + 连接',idle:'仅空闲档',conn:'仅连接档'};
let nrMode='all';
const nrWindows=new Map(rows('nrhist').map(r=>[r,Object.fromEntries(Object.keys(nrModeLabels).map(mode=>[mode,nrDistribution(r,mode)]))]));
const nrWindow=r=>nrWindows.get(r)[nrMode];
const scaleValue=(v,d)=>Number.isFinite(v)?v/d:null;
const tableSource=k=>['voice','duplex','link'].includes(k)?'event':k;
const detailNotes={
 sn:'QMI SNR 不能直接视为 NR SINR。',
 cell:'X：已标订阅；U：未标订阅。编号不用于定位基站。',
 channel:'NR：NR-ARFCN；LTE：EARFCN。',
 dns:'明确记录的 0 ms 有效。',
 rtt:'蜂窝连接 RTT 包含路径及对端耗时。',
 retrans:'重传字节数不等于空口丢包量。',
 bars:'信号等级不能换算为 dBm。',
 histnr:'原始窗口权重，非驻留时长。'
};
function track(key,name,src,extract,unit,color,kind='pt',detail='',range,filter=()=>true){let pick=typeof extract=='number'?get(extract):extract,records=[];for(let r of rows(src)){
 if(!filter(r))continue;let v=pick(r);if(v==null||v===''||typeof v=='number'&&!Number.isFinite(v))v=null;
 let t=r[0],end=t;
 if(kind==='bar'){const bounds=speedBounds(r);if(!bounds)continue;[t,end]=bounds}
  if(kind==='win'){const ms=src==='acct'?r[1]:r[2];if(!Number.isFinite(ms))continue;t-=ms}
  if(kind==='state')t-=r[3];if(kind==='amount')end=r[1];if(kind==='hour')end=Math.min(last,t+hour);
 if(!Number.isFinite(t)||!Number.isFinite(end)||end<t||kind!=='pt'&&['win','hour','state','amount'].includes(kind)&&end===t)continue;
  let c=color;if(key=='band'||key=='channel'||key=='cell')c=bandColors[r[3]];if(key=='state')c=[blue,orange,teal][v]||purple;if(key=='changes')c=r[2]=='NR'?blue:purple;
 records.push({t,end,v,c,r,key});}
 records.sort((a,b)=>a.t-b.t);
 tracks[key]={key,name,src,source:tableSource(src),unit,color,kind,detail:detail||detailNotes[key]||'',range,records,pts:records.filter(p=>p.v!=null),byRow:new Map(records.map(p=>[p.r,p]))};
}
 track('rs','接收功率','radio',r=>qmiRsrp(r[2]),'dBm',blue,'pt','',[-110,-50]);track('rq','接收质量','radio',r=>radioValue(r[3]),'dB',teal);track('sn','信噪比','radio',r=>radioValue(r[4]),'dB',purple);track('rssi','LTE RSSI','radio',r=>r[1]==='LTE'?radioValue(r[5]):null,'dBm',orange);
 track('band','服务频段','snap',3,'',blue,'cat');track('cell','小区组合','snap',1,'',teal,'cat');track('channel','服务信道','snap',4,'',purple,'cat');track('hops','组合变化','hops',r=>r[1]+' → '+r[2],'',pink,'event');
 track('scs','SSB 子载波间隔','snap',snapshotScsValue,'kHz',blue,'pt','不代表业务子载波间隔。');
 track('bwp','BWP 支持标志','snap',snapshotBwpValue,'',teal,'cat');
track('changes','制式切换','changes',r=>r[1]+' → '+r[2],'',purple,'event');track('voice','语音与 IMS','voice',3,'',teal,'event','语音注册不表示正在通话。');track('duplex','双工模式','duplex',3,'',orange,'event');
track('bw','下行带宽','pcc',r=>pccValue(r[5]),'MHz',blue,'pt','配置带宽不等于实际分配的无线资源。');track('freq','下行中心','pcc',r=>pccValue(r[4]),'MHz',purple);track('upbw','上行带宽','pcc',r=>pccValue(r[3]),'MHz',teal);track('upfreq','上行中心','pcc',r=>pccValue(r[2]),'MHz',orange);track('cc','周期信道','carrier',4,'',blue,'cat');
track('rx','下行速率','speed',r=>nonnegative(r[4]),'Mbps',teal,'bar');track('tx','上行速率','speed',r=>nonnegative(r[5]),'Mbps',orange,'bar');track('estimate','接口下行设置值','bw',r=>scaleValue(r[3],1e6),'Mbps',purple);track('upest','接口上行设置值','bw',r=>scaleValue(r[2],1e6),'Mbps',blue);track('counter','累计接收','counter',r=>scaleValue(r[1],1e6),'MB',teal);track('out','累计发送','counter',r=>scaleValue(r[2],1e6),'MB',orange);track('advice','高带宽事务','advice',3,'',blue,'event');
const flowColumns={rtt:4,dns:5,tls:7,duration:8,retrans:13,pathDown:D.flow[1].indexOf('路径估计下行_Mbps'),pathUp:D.flow[1].indexOf('路径估计上行_Mbps')};
for(let [k,n,u,c] of [['rtt','往返时间','ms',orange],['dns','DNS 解析','ms',teal],['tls','TLS 1.3','ms',purple],['duration','连接持续','ms',blue],['retrans','重传字节','B',pink]])track(k,n,'flow',r=>flowValue(r,flowColumns[k]),u,c);
track('srtt','推送 SRTT','ap',1,'ms',blue);track('jitter','推送 RTT 波动','ap',3,'ms',purple);track('bars','信号等级','pl',r=>r[2]==null?null:+r[2],'级',blue,'pt','',[0,5]);track('reg','注册承载','registration',r=>'代码 '+r[2],'',purple,'event');track('system','系统通知','hist',r=>r[1]+' · '+r[3],'',blue,'event');track('services','有效订阅承载','so',4,'',teal,'event','',null,r=>r[4]!=='kNoData');track('net','网络事件','event',r=>r[1]+' · '+r[3],'',blue,'event');track('link','链路变化','link',r=>r[1].replace('变化','')+' '+r[3],'',pink,'event');
 track('power','基带模型功率','power',3,'mW',orange,'pt','模型功率不等于射频发射功率。',null,r=>r[1]=='BB');track('state','基带状态','rrc',1,'',teal,'state');track('acct','状态 2 时长','acct',r=>scaleValue(r[8],1000),'s',purple,'win','窗口内累计时长，未标具体时刻。');track('histnr','NR 分档占比','nrhist',r=>nrWindows.get(r).all.strong,'%',blue,'win','',[0,100]);
track('sfa','SFA 接收功率','sfa',3,'dBm',blue);track('queue','SFA 排队报告','sfaq',r=>r[1]+' · '+r[6]+' ms','',orange,'event');track('lqm','链路评分','l2',1,'',teal);
track('usage','进程流量报告','usage',r=>(r[2]??'未标进程')+' · '+(nonnegative(r[4])==null||nonnegative(r[5])==null?'收发不全':fmt(r[4]+r[5])+' B'),'',blue,'event','按区间起点定位，读数为全区间流量。');
track('hourdns','DNS 查询汇总','dns',1,'条',blue,'hour','采集小时可能不完整。');track('push','推送汇总','push',1,'条',purple,'hour');
for(let i of [816656,816657])track('lte'+i,'LTE 分档 '+i,'ltehist',percent,'%',i==816656?blue:purple,'win','档位未标定，权重无时间单位。',[0,100],r=>r[1]==i);
track('sig','QMI 承载模式','so',r=>(knownSubscription(r[1])?'SIM '+r[1]:'订阅未标')+' · '+(r[4]??'—'),'',teal,'event');track('voices','语音模型功率','power',3,'mW',purple,'pt','',null,r=>r[1]=='BB-Voice');track('pssi','Pssi 模型功率','power',3,'mW',teal,'pt','',null,r=>r[1]=='BB-Pssi');track('flow','连接摘要','flow',r=>[r[2],r[3]].filter(Boolean).join(' · ')||'未标阶段','',teal,'event');
// Model amounts, observed estimates and inferred units are kept in separate tracks.
track('sdDown','上游下行估值','upstream',5,'Mbps',teal);
track('sdUp','上游上行估值','upstream',4,'Mbps',teal);
track('pathDown','路径下行估值','flow',r=>flowValue(r,flowColumns.pathDown),'Mbps',blue,'pt','连接路径估值不等于可用带宽。');
track('pathUp','路径上行估值','flow',r=>flowValue(r,flowColumns.pathUp),'Mbps',blue,'pt','连接路径估值不等于可用带宽。');
track('afterRx','事务接收 Rx','hi',1,'kbps',teal);
track('afterTx','事务发送 Tx','hi',2,'kbps',orange);
track('bbEnergy','修正后能量','bbdetail',5,'mWh',teal,'amount');
const roots={BB:'BB','BB-Pssi':'Pssi'};
const energyKey=r=>(r[2]=='BB'?'bb':'pssi')+(r[1]=='日'?'Day':'Hour');
for(let [node,name] of Object.entries(roots))for(let gran of ['小时','日']){
 const key=energyKey([0,gran,node]);track(key,name+' '+gran+'能量','energy',6,'mWh',gran=='日'?purple:teal,'bucket','',null,r=>energyKey(r)==key);
}
const queues={BE:'尽力而为',VI:'交互视频',VO:'交互语音',AV:'流式音视频'};
const queueKey=r=>'q'+r[1].split('_').at(-1);
for(const [tag,label] of Object.entries(queues))track('q'+tag,tag+' 平均排队','sfaq',6,'ms',orange,'pt',`${label}队列，不代表实际应用。`,null,r=>queueKey(r)=='q'+tag);
for(let level=0;level<=4;level++)track('app'+level,'信号等级 '+level,'cond',3,'s',blue,'bucket','',null,r=>r[1]===level);
const levelKeys=['app0','app1','app2','app3','app4'];
const unitStatus={power:'模型',pssi:'模型',voices:'模型',bbEnergy:'模型',bbHour:'模型',bbDay:'模型',pssiHour:'模型',pssiDay:'模型',sdDown:'估值',sdUp:'估值',estimate:'原文',upest:'原文',pathDown:'估值',pathUp:'估值'};
const unitText=r=>r.unit+(unitStatus[r.key]?' · '+unitStatus[r.key]:'');
const displayValue=(r,p)=>r.kind==='bucket'&&p.r[7]==='近似'?'约时 · ':'';
// Keep report-facing limits separate from the schema's source and processing notes.
const tableNotes={
 speed:'速率为原区间均值。',
 changes:'通知间隔不等于断网时长。',
 registration:'空白不代表注销。',
 nrhist:detailNotes.histnr,
 ltehist:'档位未标定，权重无时间单位。',
 snap:detailNotes.cell,
 hops:'观测变化不代表切换成功。',
 config:'空白不排除其他时刻启用辅载波。',
 carrier:'周期快照不代表整窗驻留。',
 event:'注册小区代号 C 与服务小区代号 X 不对应。',
 pl:detailNotes.bars,
 flow:'同一业务可能多次记录。UDP 耗时不代表握手。',
 stat:'整份诊断；RTT 仅统计有效正值。',
 ap:'仅代表系统推送服务。',
 bw:'接口设置值不是实测吞吐。零值不代表断流。',
 sfaq:'队列可重复上报。',
 l2:'累计值不可跨行相加。',
 usage:'匿名编号限本诊断，不可用作计费。',
 apps:'整份诊断，可能重复归属。',
 counter:'累计值不可跨行相加。',
 hist:'空值不代表注销。',
 power:'模型功率不等于射频发射功率。',
 queue:'目标延迟为配置值。',
 stack:'分层计数可能重叠。',
 dns:'响应可能跨小时，日志可能重复或缺失。',
 upstream:'按各自原单位换算时，配对估值可相差 8 倍。',
 energy:'近似时间已标记；小时与日值不可相加。',
 bbdetail:'仅含基带顶层能量。',
 cond:'应用时长可重叠，不代表设备驻留。',
 hi:'启动后采样，不代表全程均速。',
 reporting:'停止上报不代表断网。',
 screen:'显示活动不表示某个应用正在使用。',
 extraSignal:'订阅未知，不计入订阅统计。',
 failures:'通知不能直接判定无线链路失败。',
 sfar:'不与连接摘要合计。'
};

function dataTime(k,r){if(k=='energy')return r[7]=='近似'?'近似时间 · '+r[1]+'桶':r[1]+'桶';if(k=='cond')return '小时桶';return ''}

const TYPES={amount:'整段能量',bucket:'统计桶时间',pt:'点测量',event:'事件',bar:'区间均值',cat:'快照',win:'窗口统计',state:'状态区间',hour:'小时汇总'};
function fitRange(t,w,domain){
 if(!domain)return null;
 const [start,end]=domain;
 if(w>=end-start)return domain;
 w=clamp(Math.round(w),0,end-start);
 const a=clamp(Math.round(t-w/2),start,end-w);
 return [a,Math.min(end,a+w)];
}
const minZoom=domain=>domain?Math.min(2000,domain[1]-domain[0]):0;
const constrain=(t,w,domain=view.domain)=>fitRange(t,Math.max(w,minZoom(domain)),domain);
function intersectRange(range,domain){
 if(!range||!domain||!range.every(Number.isFinite))return null;
 const a=Math.max(range[0],domain[0]),b=Math.min(range[1],domain[1]);
 return a<=b?[a,b]:null;
}
const transferRange=(range,from,to)=>same(range,from)?to:intersectRange(range,to)??to;
function readout(k,p){let v=p.v,u=k.unit;if(k.kind=='state')return '状态 '+v;if(k.src=='cond')return '等级 '+p.r[1]+' · '+fmt(v)+' s';if(unitStatus[k.key])return displayValue(k,p)+fmt(v)+' '+u;if(k.kind=='bar')v=v==0?'0':v<.001?'<0.001':Number(v.toFixed(3));else if(u=='%')v=v.toFixed(1);else if(u=='MB')v=v.toFixed(2);return v+(u?' '+u:'')}
const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
function lowerTime(records,t){let i=0,j=records.length;while(i<j){let m=(i+j)>>1;if(records[m].t<t)i=m+1;else j=m}return i}
function sourceHint(src,r){
 const cols=D[src][1],subCol=cols.indexOf('订阅'),extra=src==='extraSignal';
 const sub=src==='event'?eventSubscription(r[4]):src==='changes'?switchSubscription(r):r[subCol];
 const bearer=src==='registration'?r[2]??null:src==='so'?(bearerConflicts(r[3],r[4])?null:r[3]??null):undefined;
 const mode=extra||src==='nrhist'?'NR':src==='ltehist'?'LTE':src==='changes'?r[2]:src==='hops'?
  (r[11]?.startsWith('n')?'NR':r[11]?.startsWith('B')?'LTE':null):src==='registration'?bearerRat(r[2]):
  src==='so'?qmiRat(r[4]):r[cols.indexOf('制式')];
 const rat=wirelessRat(mode),reportedRat=rat??(/^(?:WCDMA|GSM|CDMA|EVDO|HSPA|UMTS|TDSCDMA)$/i.test(mode??'')?mode.toUpperCase():null);
 return {sub:knownSubscription(sub)?String(sub):null,rat,reportedRat,bearer,hasSub:subCol>=0||src==='event',extra,conflict:src==='snap'&&snapshotConflict(r)};
}
function sourceRecords(records){
 const list=records.sort((a,b)=>a.t-b.t),intervals=list.filter(p=>p.end>p.t),maxEnds=[];
 for(const p of intervals)maxEnds.push(Math.max(p.end,maxEnds.at(-1)??-Infinity));
 return {points:list.filter(p=>p.end===p.t),intervals,maxEnds};
}
function compatibleSource(p,scope){
 if(scope.extra&&p.hasSub||p.extra&&scope.hasSub)return false;
 if(scope.sub!=null&&p.sub!=null&&scope.sub!==p.sub||scope.rat!=null&&p.rat!=null&&scope.rat!==p.rat)return false;
 if((scope.state||p.state)&&scope.reportedRat&&p.reportedRat&&scope.reportedRat!==p.reportedRat)return false;
 if(scope.bearer!==undefined&&p.bearer!==undefined&&(!Number.isSafeInteger(scope.bearer)||scope.bearer<0||scope.bearer!==p.bearer))return false;
 // Sources without subscription fields can still give an independent time reference.
 return !scope.hasSub||!p.hasSub||!scope.conflict&&scope.sub!=null&&p.sub!=null;
}
function closestRecords(source,t,scope={},pointWindow=2000){
 if(!source)return [];
 const {points,intervals,maxEnds}=source;
 const compatible=p=>compatibleSource(p,scope);
 let matches=[];
 for(let i=lowerTime(intervals,t)-1;i>=0&&maxEnds[i]>t;i--){let p=intervals[i];if(p.end>t&&compatible(p))matches.push(p)}
 for(let i=lowerTime(intervals,t);intervals[i]?.t===t;i++)if(compatible(intervals[i]))matches.push(intervals[i]);
 if(matches.length)return matches.reverse();
  let closest=pointWindow;
  for(let i=lowerTime(points,t-pointWindow);i<points.length&&points[i].t<=t+closest;i++){
  const p=points[i],d=Math.abs(p.t-t);if(d>closest||!compatible(p))continue;
  if(d<closest){matches=[];closest=d}matches.push(p);
 }
 return matches;
}
function pointNote(p,t){const d=p.t-t;return d?(d>0?'+':'−')+fmt(Math.abs(d))+' ms':'Δ 0 ms'}
function datePicker(){
 if(!view.domain)return;
 if(view.queued)view.commit(view.queued);
 const d=$('dialog'),value=t=>full(t).replace(' ','T'),[lo,hi]=view.domain;
 d.innerHTML=`<div class="title"><h3>自定义时间范围</h3>${button('close','关闭',"$('dialog').close()")}</div><p>归档时区 · 首图范围 ${clock(lo)} – ${clock(hi)}</p>${['开始','结束'].map((l,i)=>`<label class="dt">${l}<input id="dt${i}" type="datetime-local" step="0.001" min="${value(lo)}" max="${value(hi)}" value="${value(i?view.b:view.a)}"></label>`).join('')}<p id="error" role="status"></p><button class="primary" onclick="setDates()">应用</button>`;
 d.onchange=null;d.showModal();
}
function setDates(){
 const range=[0,1].map(i=>Date.parse($('dt'+i).value+'Z')-zone);
 const selected=intersectRange(range,view.domain);
 if(!selected){$('error').textContent='请输入与首图范围相交的起止时间，且结束不早于开始。';return}
 $('dialog').close();view.set(selected);
}
track('reporting','信号上报开关','reporting',r=>r[2]==null?null:`SIM ${r[1]??'—'} · ${r[2]}`,'',purple,'event');
track('screen','显示活动','screen',r=>r[1]==null?null:[r[1],r[2]].filter(Boolean).join(' · '),'',teal,'event');
track('failures','异常通知','failures',2,'',pink,'event');
 track('extraSignal','未标订阅 NR','extraSignal',r=>qmiRsrp(r[1]),'dBm',purple,'pt');
track('sfar','SFA 蜂窝 TCP','sfar',r=>r[1]==null?'TCP 报告':`RTT ${r[1]} ms`,'',blue,'event');
const sections={
 wireless:{name:'蜂窝信号',icon:'antenna',groups:[
  ['信号质量','bars','rs sn rq rssi bars sfa histnr lte816656 lte816657 extraSignal','rs sn rq histnr'],
  ['小区与频段','cells','channel band cell hops','channel cell hops'],
   ['载波配置','freq','bw freq upbw upfreq cc scs bwp','bw freq'],
  ['网络与语音事件','event','changes voice reg link net services duplex system sig lqm reporting screen failures','changes voice reg link net services duplex system'],
  ['应用使用时长','bars','app0 app1 app2 app3 app4','app1 app3 app4'],
  ['同步对照','time','rx tx rtt state','rx tx rtt state']],
  tabs:'radio snap chan hops config pcc carrier changes voice registration event link so duplex hist pl cond sfa l2 nrhist ltehist reporting screen extraSignal failures'},
 performance:{name:'网络性能',icon:'time',groups:[
  ['吞吐与流量','traffic','rx tx counter out usage advice push','rx tx counter out'],
  ['带宽与事务','freq','sdDown sdUp estimate upest pathDown pathUp afterRx afterTx','sdDown estimate pathDown afterRx afterTx'],
  ['连接与延迟','rtt','rtt dns tls duration retrans flow srtt jitter hourdns queue qBE qVO qVI qAV sfar failures','rtt dns tls duration retrans srtt queue']],
  tabs:'speed upstream bw flow hi sfaq stat counter usage apps advice push tcp sfar ap dns queue stack failures'},
 diagnostics:{name:'基带诊断',icon:'chip',groups:[
  ['基带活动','chip','state acct histnr cc reporting screen failures','state acct histnr cc failures'],
  ['模型功率与能量','freq','power voices pssi bbEnergy bbHour bbDay pssiHour pssiDay','power bbEnergy bbHour bbDay']],tabs:'power bbdetail energy rrc acct all nrhist ltehist carrier'}
};
const extra=Object.keys(tracks).filter(k=>!sections.wireless.groups.some(g=>g[2].split(' ').includes(k)));
sections.wireless.groups.at(-1)[2]+=' '+extra.join(' ');
const state={};for(let [key,page] of Object.entries(sections)){
 page.tabs=page.tabs.split(' ');page.defaults=page.groups.flatMap(g=>g[3].split(' '));
 state[key]={keys:[...page.defaults],range:null,t:null,which:page.tabs[0]};
}
sections.diagnostics.tabs=[...new Set([...sections.diagnostics.tabs,...Object.keys(D)])];
const alias={home:'summary',time:'wireless',signal:'wireless',cell:'wireless',carrier:'wireless',traffic:'performance',latency:'performance',base:'diagnostics',raw:'diagnostics',device:'summary',events:'wireless'};
const keysFor=g=>g[2].split(' '),same=(a,b)=>a===b||!!(a&&b&&a[0]===b[0]&&a[1]===b[1]);
const channels=[...new Set(tracks.channel.pts.map(p=>p.v))].sort((a,b)=>a-b);
for(let p of tracks.channel.pts){p.c=[purple,orange,'#2493bc','#1285fa','#02a591','#6366ef'][channels.indexOf(p.v)%6]}
for(let p of tracks.cell.pts)p.c=['#0a7bec','#4f46e5','#339dbc','#009b83','#7280f6','#057eb3','#8963eb','#13963a','#e78b15','#d34575','#2057bc'][Number(p.v.slice(1))-1]||blue;
 for(let p of tracks.reg.pts)p.v=({0:'无数据',1:'LTE',36:'NR Sub-6',38:'NR TDD'}[p.v.slice(3)]||p.v);
  const stateTimelines = StateTimeline.build(tracks);
  const snapshotTimelines = SnapshotTimeline.build(tracks);
let route='wireless',dark=matchMedia('(prefers-color-scheme:dark)').matches,view=null,tableState,destination=null,liveObserver=null;
let pointGroupMs=0;
document.documentElement.classList.toggle('dark',dark);
 const dlg=$('dialog'),app=()=>sections[route],current=()=>state[route];
 const reportName=document.title;
 function start(){
  initMenu();
  $('brand-name').textContent=reportName;
 $('side').querySelector('.brand').insertAdjacentHTML('beforeend',button('close','关闭菜单','drawer(false)'));
 $('side').insertAdjacentHTML('beforeend',`<nav aria-label="报告页面">${Object.entries(pages).map(([k,v])=>`<a id="nav-${k}" href="#${k}">${ic(v.icon,20)}${v.name}</a>`).join('')}</nav><div class="foot">${ic('phone',26)}<div>${esc(device)}<small>iOS ${esc(info.版本)}</small></div></div>`);
 $('shade').onclick=()=>drawer(false);$('side').onclick=e=>{let a=e.target.closest('a');if(a){drawer(false);if(a.hash=='#'+route){e.preventDefault();scrollTo(0,0)}}};
 window.addEventListener('hashchange',render);history.scrollRestoration='manual';
 for(const event of ['pointerover','focusin'])document.addEventListener(event,e=>{
  const b=e.target.closest('[data-help]');
  if(b&&b!==tipTarget&&(event==='focusin'||e.pointerType!=='touch'&&!b.contains(e.relatedTarget)))showTip(b);
 });
 document.addEventListener('pointerout',e=>{
  if(!tipTarget||tipTapped||e.pointerType==='touch'||tipTarget.matches(':focus-visible'))return;
  const withinTip=node=>tipTarget.contains(node)||helpPopup.contains(node);
  if(withinTip(e.target)&&!withinTip(e.relatedTarget))hideTip();
 });
 document.addEventListener('focusout',e=>{if(tipTarget?.contains(e.target))hideTip()});
 document.addEventListener('click',e=>{
  const b=e.target.closest('[data-help]');
  if(b&&(!dlg.open||dlg.contains(b)))showTip(b,e.pointerType==='touch');else if(!helpPopup.contains(e.target))hideTip();
 });
 addEventListener('scroll',()=>{
  if(tipTarget?.isConnected&&(tipTapped||tipTarget.matches(':focus-visible'))){
   const rect=tipTarget.getBoundingClientRect();
   if(rect.bottom>0&&rect.top<innerHeight&&rect.right>0&&rect.left<innerWidth)positionTip(tipTarget);
   else hideTip();
  }
  else if(tipTarget)hideTip();
 },true);
 addEventListener('resize',hideTip);
 addEventListener('keydown',e=>{
  if(e.key==='Escape'){
   if(tipTarget){e.preventDefault();hideTip();return}
   drawer(false);if(!dlg.open&&!$('jumpList')?.open)view?.release();
  }
  if(dlg.open&&dlg.classList.contains('detail')&&['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();step(e.key==='ArrowLeft'?-1:1)}
 });
 dlg.addEventListener('click',e=>{if(e.target==dlg){let b=dlg.getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)dlg.close()}});dlg.addEventListener('close',()=>{hideTipIn(dlg);dlg.className='';dlg.onchange=null});render();
}
const pages={summary:{name:'概览',icon:'home'},...sections};
const captureHelp='诊断触发时间（归档时区）。';
const device=info.产品||info.机型||'iPhone',profile=[['chip','系统与基带',[['系统版本',info.版本],['构建版本',info.构建],['基带平台',info.平台||info.基带代码],['固件',info.基带固件]]],['antenna','运营商与订阅',[['运营商',Object.entries(info).filter(([k])=>k.includes('运营商')).map(([k,v])=>k+' · '+v).join(' / ')],['PLMN',info.plmn,'移动国家代码与网络代码。'],['运营商配置',info.bundle],['订阅',info.defaults||[...new Set(radio.map(r=>'SIM '+r[6]))].join(' / '),info.defaults?'首选数据与语音订阅。':'有信号测量的订阅。']]]];
function summaryPage(){
  const kv=([label,value,tip])=>`<div class="summaryRow"><dt>${label}${hint(label,tip)}</dt><dd>${esc(value===''?'—':value??'—')}</dd></div>`;
 const title=(icon,label)=>`<h2>${ic(icon,19)}${label}</h2>`;
 const fileRows=[['采集时间',stamp+' '+zoneName,captureHelp],['压缩包大小',(info.归档字节/1e6).toFixed(2)+' MB'],['文件名',info.file]];
 return `<div class="summaryPage"><section class="deviceIntro"><div class="phoneIcon">${ic('phone',37)}</div><div><h2>${esc(device)}</h2><p>硬件标识　${esc(info.机型||'—')}</p></div></section>
 <div class="summaryPair">${profile.map(([icon,label,items])=>`<section class="card">${title(icon,label)}<dl>${items.map(kv).join('')}</dl></section>`).join('')}</div>
 <section class="card fileInfo">${title('file','诊断文件')}<dl>${fileRows.map(kv).join('')}</dl></section>
 <section class="card interfaces">${title('traffic','蜂窝接口')}<dl>${(info.interfaces||[]).map(([name,role,mtu,ip])=>kv([esc(name),[role,mtu?'MTU '+mtu:'',ip].filter(Boolean).join(' · ')])).join('')||'未读取到接口快照'}</dl></section></div>`;
}
function initMenu(){
 document.addEventListener('pointerdown',e=>{let d=$('jumpList');if(d?.open&&!d.contains(e.target))d.open=false});
 document.addEventListener('keydown',e=>{let d=$('jumpList');if(!d?.open)return;
  if(e.key==='Escape'){e.stopImmediatePropagation();e.preventDefault();d.open=false;d.querySelector('summary').focus({preventScroll:true});return}
  if(!['ArrowDown','ArrowUp','Home','End'].includes(e.key))return;
  e.preventDefault();let options=[...d.querySelectorAll('button')],i=options.indexOf(document.activeElement);if(!options.length)return;
  options[e.key==='Home'?0:e.key==='End'?options.length-1:e.key==='ArrowDown'?(i+1)%options.length:i<=0?options.length-1:i-1].focus();
 },true);
 document.addEventListener('focusin',e=>{let d=$('jumpList');if(d?.open&&!d.contains(e.target))d.open=false});
}
function render(){
 const previous=route,previousChart=view;
 if(dlg.open)dlg.close();hideTip();view?.dispose();view=null;tableState=null;statData=null;
 if(liveObserver){removeEventListener('scroll',liveObserver);removeEventListener('resize',liveObserver);liveObserver=null}
 let hash=location.hash.slice(1);route=Object.hasOwn(pages,hash)?hash:Object.hasOwn(alias,hash)?alias[hash]:'summary';
 if(previousChart&&previous!==route&&['wireless','performance'].includes(previous)&&['wireless','performance'].includes(route)){
  const s=current(),prev=state[previous],domain=overviewExtent(route);
  s.range=transferRange(prev.range,previousChart.domain,domain);s.domain=domain;
  Object.assign(s,{t:prev.t,target:prev.target});
 }
 document.body.classList.remove('expanded','drawer');document.body.classList.toggle('onSummary',route==='summary');scrollTo(0,0);
 for(let a of document.querySelectorAll('#side nav a')){if(a.hash=='#'+route)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')}
 let jump=route=='summary'?'':`<span class="date">${ic('cal',16)}<span>${stamp}</span>${hint('采集时间',captureHelp)}</span><details id="jumpList"><summary>${ic('list',16)}本页定位${ic('chev',13)}</summary><div id="jumpOptions" aria-label="本页区域"></div></details>`;
 $('head').innerHTML=`${button('sidebar','切换导航','drawer()')}<h1>${pages[route].name}</h1>${jump}<button class="ib" id="theme" aria-label="切换深浅外观" title="切换深浅外观" onclick="theme()">${ic(dark?'sun':'moon')}</button>`;
  document.title=`${pages[route].name} · ${device} · ${reportName}`;
  if(route=='summary'){$('page').innerHTML=summaryPage();return}
 pageLayout();tables(app().tabs);$('which').onchange=()=>{current().which=$('which').value;choose(current().which)};if(current().which!==app().tabs[0]){$('which').value=current().which;choose(current().which)}
 make();if(destination){const open=destination;destination=null;open()}else if(hash=='raw')go('records');
}
function go(id){drawer(false);let d=$('jumpList');if(d?.open){d.open=false;d.querySelector('summary').focus({preventScroll:true})}let e=$(id);if(e)e.scrollIntoView({block:'start'});liveObserver?.()}
function anchorButtons(){
 let a=anchors(),box=$('jumpOptions');box.innerHTML=a.map(([k,t])=>`<button type="button" class="${k.startsWith('group')?'subJump':''}" data-id="${k}">${t}${ic('check',15)}</button>`).join('');
 box.onclick=e=>{let b=e.target.closest('button');if(b)go(b.dataset.id)};
 if(liveObserver){removeEventListener('scroll',liveObserver);removeEventListener('resize',liveObserver)}
 let entries=Array.from(box.querySelectorAll('button'),b=>[b,$(b.dataset.id)]),previous=null;
 liveObserver=()=>{let cutoff=document.body.classList.contains('expanded')?0:$('head').offsetHeight;let rail=document.querySelector('.rail').offsetHeight;let found=entries[0][0];
  for(let [b,e] of entries){if(e&&e.getBoundingClientRect().top<=cutoff+(b.classList.contains('subJump')?rail+13:25))found=b}
  if(scrollY+innerHeight>=document.documentElement.scrollHeight-2)found=entries.at(-1)[0];
  if(found===previous)return;previous?.removeAttribute('aria-current');found.setAttribute('aria-current','location');previous=found};
 addEventListener('scroll',liveObserver,{passive:true});addEventListener('resize',liveObserver);liveObserver();
}

function supplement(){
 if(route=='diagnostics')return `<section class="card" id="coverage"><h3>首末记录${hint('覆盖范围','各来源记录的起止时间，可能有空档。')}</h3><p class="muted">归档时区</p>${['radio','snap','speed','flow','event','pl','acct','rrc','power','bbdetail','energy','upstream','hi','cond','sfaq','sfar','screen','reporting','extraSignal','failures'].filter(x=>rows(x).length).map(x=>`<div class="kv"><span>${D[x][0]}${hint(D[x][0],sourceHelp(x))}</span><b>${clock(rows(x)[0][0]).slice(0,14)}　–　${clock(rows(x).at(-1)[0]).slice(0,14)}</b></div>`).join('')}</section>`;
 if(route=='performance'){let list=rows('apps').slice(0,5);return `<section class="card" id="rank"><div class="title"><h3>进程流量排行${hint('流量归属',sourceHelp('apps'))} <small class="muted">整份诊断</small></h3><button class="link" onclick="showTable('apps')">全部进程 ${ic('right',13)}</button></div>${list.length?list.map(r=>`<div class="rank"><b>${esc(r[0])}</b><div><i style="width:${100*(ratio(r[4],list[0][4])??0)}%"></i></div><span>${(r[4]/1e6).toFixed(2)} MB</span></div>`).join(''):'<p class="muted">无进程流量记录。</p>'}</section>`}
 return ''
}
function showTable(k){$('which').value=k;$('which').onchange();go('records')}
function make(){hideTip();view?.dispose();view=new Chart();view.finish(true);anchorButtons()}
function switchKeys(keys){current().keys=keys;make()}
const trackHelp=(r,rat='')=>sourceHelp(r.src,r.key,rat);
function pick(){dlg.innerHTML=`<div class="title"><h3>选择轨道</h3>${button('close','关闭',"dlg.close()")}</div><div class="choices">${app().groups.map(g=>`<section><div class="title"><b>${g[0]}</b><button class="link" onclick="toggleGroup(this)">全选 / 清空</button></div>${keysFor(g).map(k=>{
 const r=tracks[k],summary=k==='histnr'?`${nrModeLabels[nrMode]} · ${fmt(nrByMode[nrMode].length)} 有效窗`:`${unitText(r)||TYPES[r.kind]} · ${fmt(r.pts.length)} 条`;
 return `<div class="trackChoice"><label><input type="checkbox" ${current().keys.includes(k)?'checked':''} value="${k}"><div>${r.name}<small>${summary}</small></div></label>${hint(r.name,trackHelp(r))}</div>`;
 }).join('')}</section>`).join('')}</div><div class="title"><button class="link" onclick="dlg.close();switchKeys([...app().defaults])">恢复默认</button><button id="apply" class="primary" onclick="applyTracks()">应用</button></div>`;dlg.onchange=()=>{$('apply').disabled=!dlg.querySelector(':checked')};dlg.showModal()}
function toggleGroup(el){let inputs=Array.from(el.closest('section').querySelectorAll('input')),on=inputs.some(i=>!i.checked);inputs.forEach(i=>i.checked=on);dlg.onchange()}
function applyTracks(){let keys=Array.from(dlg.querySelectorAll(':checked'),b=>b.value);if(keys.length){dlg.close();switchKeys(keys)}}
function locate(i){const {k,data}=tableState;locateRecord(k,data[i])}
function locateRecord(k,r){
 const tr=trackOf(k==='config'?'pcc':k,r),p=tracks[tr]?.byRow.get(k==='config'?configPcc.get(r):r);
 if(!p){eventTime(k,r);return}
 const has=page=>sections[page].groups.some(g=>keysFor(g).includes(tr));
 const dest=route!=='diagnostics'&&has(route)?route:has('diagnostics')?'diagnostics':has('performance')?'performance':'wireless';
 const options={allowCoverage:true};
 if(dest===route)focusRecord(tr,p,options);else{destination=()=>focusRecord(tr,p,options);location.hash=dest}
}
function quick(v){if(!v)return;let k=v=='peak'?'rx':'changes',r=v=='peak'?peak:sw[+v.slice(1)];focusRecord(k,tracks[k].byRow.get(r),{allowCoverage:true})}
 const durationKind=r=>['bar','win','hour','state','amount'].includes(r.kind);
 const exactOverlapLimit=4; // Keep a few wide overlapping intervals individually visible.
const distanceTo=(p,t)=>t<p.t?p.t-t:t>p.end?t-p.end:0;
const closestTo=(records,t)=>records.reduce((a,b)=>distanceTo(b,t)<distanceTo(a,t)?b:a);
function showEmpty(r){
 const closest=r.records.length?closestTo(r.pts.length?r.pts:r.records,view.t??(view.a+view.b)/2):null;
 const message=closest?`所选时段没有记录。最近的记录位于 ${clock(closest.t)}。`:`此诊断包没有可识别的${r.name}记录。`;
 dlg.innerHTML=`<div class="title"><h3>${r.name}${hint(r.name,trackHelp(r))}</h3>${button('close','关闭','dlg.close()')}</div><p class="muted">${message}</p>${closest?'<button class="primary" id="nearest">前往该记录</button>':''}`;
 if(closest)$('nearest').onclick=()=>{dlg.close();focusRecord(r.key,closest,{allowCoverage:true})};dlg.showModal();
}
function showEmptyNr(){
 const list=nrByMode[nrMode],closest=list.length?closestTo(list,view.t??(view.a+view.b)/2):null;
  const hasRaw=rows('nrhist').length>0;
  const message=closest?`所选时段无有效窗口。最近窗口：${clock(closest.t)}。`:hasRaw?'当前分组无有效窗口。':'此诊断包没有 NR 分档记录。';
  const actions=hasRaw?`<div class="moves">${closest?'<button class="primary" id="nearest">前往有效窗口</button>':''}<button class="link" onclick="dlg.close();browseUnit('nrhist')">查看原始记录</button></div>`:'';
  dlg.innerHTML=`<div class="title"><h3>${tracks.histnr.name} <small>${nrModeLabels[nrMode]}</small>${hint(tracks.histnr.name,trackHelp(tracks.histnr))}</h3>${button('close','关闭','dlg.close()')}</div><p class="muted">${message}</p>${actions}`;
 if(closest)$('nearest').onclick=()=>{dlg.close();focusRecord('histnr',closest,{allowCoverage:true})};
 dlg.showModal();
}
let browsing;
function browse(r,p,records,notice=null,t=null,{keepCursor=false,evidence=null}={}){
 browsing={r,records,index:records.indexOf(p),notice,keepCursor,evidence};
 dlg.className='detail';detailAt(browsing.index,t);if(!dlg.open)dlg.showModal();
}
function step(n){
  if(browsing.spanDetail){view.openStateEndpoint(n<0?'start':'end',browsing.spanDetail);return}
  if(browsing.snapshotDetail){view.openSnapshotEndpoint(n<0?'start':'end');return}
  detailAt(browsing.index+n);
}
const detailFacts=(key,r)=>`<div class="facts">${D[key][1].map((h,j)=>`<div><span>${esc(h.replace('_',' / '))}</span><b>${esc(cellText(key,r[j],j,true))}</b></div>`).join('')}</div>`;
function detailAt(i,t=null){let {r,records,notice}=browsing,p=records[i];if(!p)return;browsing.index=i;const name=D[r.src][0];let from=Math.max(0,Math.min(i-2,records.length-5));
 const evidence=browsing.evidence?.point?.p===p?browsing.evidence:statePlan(r)?.byRecord.get(p);
 const keepCursor=browsing.keepCursor;
 if(keepCursor)Object.assign(browsing,{keepCursor:false,notice:null});
 const rawNr=r.key==='histnr'&&!nrWindow(p.r).fractions;
 const outside=!inScope(p,view.domain),shown=inScope(p,current().range),outsideRange=keepCursor&&!shown&&!outside;
 if(!keepCursor&&!rawNr&&shown)view.pin(scopeTime(p,current().range,t),p,null,evidence);
 const navigation=rawNr?'':`<div class="moves"><button class="plain" onclick="step(-1)" ${i?'':'disabled'}>${ic('left',15)}上一条</button><span>${fmt(i+1)} / ${fmt(records.length)}</span><button class="plain" onclick="step(1)" ${i+1<records.length?'':'disabled'}>下一条${ic('right',15)}</button></div><div class="neighbors">${records.slice(from,from+5).map((q,j)=>`<button class="${q===p?'sel':''}" onclick="detailAt(${from+j})"><time>${clock(q.t)}</time><b>${esc(metricReadout(r,q))}</b></button>`).join('')}</div>`;
 const statePoint=evidence?`<p class="muted" data-state-point-detail="${esc(evidence.lane.id)}">${esc(stateSourceLabel(r,evidence,p))} · ${esc(statePointText(r,evidence))}</p>`:'';
 hideTipIn(dlg);
 const note=r.detail||tableNotes[r.src];
 dlg.innerHTML=`<div class="title"><h3>${r.name} ${name===r.name?'':`<small>${name}</small>`}${hint(r.name,trackHelp(r,sourceHint(r.src,p.r).rat??''))}</h3>${button('close','关闭','dlg.close()')}</div>${notice?`<p class="muted">${esc(notice)}</p>`:''}${outside||outsideRange?`<p class="muted" role="status">${outside?outOfScope:'该记录在当前选区外。'}</p>`:''}<div class="detailHero"><strong>${esc(evidence?stateValue(evidence):metricReadout(r,p))}</strong><span>${clock(p.t)}${p.t!=p.end?' 至 '+clock(p.end):''}</span></div>${statePoint}${navigation}${r.key=='histnr'?binRows(p.r):''}${note?`<p class="explain">${esc(note)}</p>`:''}${detailFacts(r.src,p.r)}${rawNr||outside?'':`<div class="moves"><button class="link" onclick="dlg.close();view.release()">返回浏览</button><button class="primary" id="detailPin">${shown?'固定在时间线':'在时间线中定位'} ${ic('pin',15)}</button></div>`}`;
 if($('detailPin'))$('detailPin').onclick=()=>{dlg.close();if(!shown)focusRecord(r.key,p,{evidence});else if(keepCursor)view.pin(scopeTime(p,current().range,t),p,null,evidence)};
 dlg.scrollTop=0;
}
const rsColors=['#963538','#d56938','#f1b650','#aaca8d','#4aab98','#10645f'];
const rsLabels=['< −120','−120 ~ −110','−110 ~ −100','−100 ~ −90','−90 ~ −80','≥ −80'];
const nrByMode=Object.fromEntries(Object.keys(nrModeLabels).map(mode=>[mode,tracks.histnr.records.filter(p=>nrWindows.get(p.r)[mode].fractions)]));
const nrRangeRecords=(a,b)=>Timeline.range(nrByMode[nrMode],a,b);
const nrSelector=()=>`<select id="binMode" aria-label="NR 信号分档分组">${Object.entries(nrModeLabels).map(([mode,label])=>`<option value="${mode}" ${mode===nrMode?'selected':''}>${label}</option>`).join('')}</select>`;
const lteHistoryKeys=['lte816656','lte816657'];
const lteHistoryWeights=new Map();
const lteHistory=Object.fromEntries(lteHistoryKeys.map(k=>[k,tracks[k].records.filter(p=>{
 const weights=p.r.slice(3,15),total=sum(weights);
 if(weights.length!==12||!weights.every(v=>nonnegative(v)!=null)||!Number.isFinite(total)||total<=0)return false;
 lteHistoryWeights.set(p,weights);return true;
})]));
const lteHistorySources=lteHistoryKeys.filter(k=>lteHistory[k].length);
const pointRat=p=>knownSubscription(p.r[6])?p.r[1]:null;
const signalPoints=Object.fromEntries(['NR','LTE'].map(rat=>[rat,tracks.rs.pts.filter(p=>pointRat(p)===rat)]));
const hasNrHistory=Object.values(nrByMode).some(list=>list.length);
const nrPointSource=signalPoints.NR.length?signalPoints.NR:tracks.extraSignal.pts;
const overviewRats=[...(hasNrHistory||nrPointSource.length?['NR']:[]),...(signalPoints.LTE.length||lteHistorySources.length?['LTE']:[])];
const wirelessRats=overviewRats.concat(['NR','LTE'].filter(rat=>!overviewRats.includes(rat)&&
 (radio.some(r=>Number.isFinite(r[0])&&r[1]===rat&&knownSubscription(r[6])&&
  (hasQmiMeasurement(r,2,5)||radioValue(r[5])<0))||rows('snap').some(r=>Number.isFinite(r[0])&&r[2]===rat))));
const ratLabel=rat=>rat==='NR'?'5G NR':'LTE';
const ratOptions=(rats,selected)=>rats.map(rat=>`<option value="${rat}" ${rat===selected?'selected':''}>${ratLabel(rat)}</option>`).join('');
state.wireless.rat=wirelessRats[0]??null;
state.wireless.overviewRat=overviewRats[0]??null;
state.wireless.lteHistoryKey=lteHistorySources[0];
if(!hasNrHistory){
 const defaults=sections.wireless.defaults;
 const replacement=!signalPoints.NR.length&&nrPointSource.length?['extraSignal']:[];
 if(wirelessRats.length===1&&wirelessRats[0]==='LTE'&&tracks.rssi.pts.some(p=>pointRat(p)==='LTE'&&p.v<0))replacement.push('rssi');
 defaults.splice(defaults.indexOf('histnr'),1,...replacement);
 state.wireless.keys=[...defaults];
}
function changeWirelessRat(rat){
 const s=state.wireless;
 if(!wirelessRats.includes(rat))return;
 s.rat=rat;if(s.stat==='rssi'&&rat!=='LTE')s.stat='rs';
 if(overviewRats.includes(rat)){
  s.overviewRat=rat;
  if($('overviewRat'))$('overviewRat').value=rat;
  view.refreshDomain();
 }
 renderStats();
}
function changeNrMode(mode,chart){
  nrMode=mode;
  const unavailable=p=>p?.key==='histnr'&&!nrWindow(p.r).fractions;
  for(const s of Object.values(state))if(unavailable(s.target))Object.assign(s,{t:null,target:null});
  chart.refreshDomain();renderStats();
}
const recordExtents=new WeakMap();
function recordExtent(records){
 if(!recordExtents.has(records))recordExtents.set(records,records.length?
  [records[0].t,records.reduce((end,p)=>Math.max(end,p.end),-Infinity)]:null);
 return recordExtents.get(records);
}
function extent(keys){
 const ranges=keys.map(k=>recordExtent(k==='histnr'?nrByMode[nrMode]:tracks[k].pts)).filter(Boolean);
 return ranges.length?[Math.min(...ranges.map(r=>r[0])),Math.max(...ranges.map(r=>r[1]))]:null;
}
const startRange=()=>view.domain;
for(let key in state){Object.assign(state[key],{undo:[],stat:key=='wireless'?'rs':key=='performance'?'rtt':'power',pane:true,statMode:'hist'})}
const visible=(t,a,b)=>Number.isFinite(t)&&a!=null&&t>=a&&t<=b,overlap=(l,h,a,b)=>a!=null&&Math.max(l,a)<Math.min(h,b);
const inScope=(p,range)=>!!range&&(p.t===p.end?visible(p.t,...range):overlap(p.t,p.end,...range));
function scopeTime(p,[a,b],t){
 if(p.t===p.end)return p.t;
 const first=Math.max(a,p.t),last=Math.min(b,p.end);
 return clamp(t??first,first,last<p.end?last:Math.max(first,last-1));
}
const outOfScope='该记录超出当前首图范围，无法在时间线中定位。';
const dateShort=t=>clock(t).slice(0,14),stampShort=t=>clock(t).slice(6);
function spanText(ms){if(ms<10000)return (ms/1000).toFixed(3)+' 秒';let n=Math.round(ms/1000),h=Math.floor(n/3600),m=Math.floor(n%3600/60),s=n%60;return [h?h+' 小时':'',m?m+' 分':'',s?s+' 秒':''].filter(Boolean).join(' ')}
function browseUnit(k){$('inRange').checked=false;showTable(k)}
function openPeriod(ids){let keys=ids.split(' '),range=extent(keys);
 let lane=view.domain&&keys.find(k=>Timeline.range(tracks[k].pts,...view.domain).length);
 if(range&&!same(range,intersectRange(range,view.domain))){
  const key=keys.find(k=>coverageSource(route,k));
  if(key){switchCoverage(key);lane=key}
 }
 if(!lane){
  const r=tracks[keys.find(k=>tracks[k].pts.length)??keys[0]],src=r.src;
  if(app().tabs.includes(src)){
    browseUnit(src);
    if(range)$('grid').insertAdjacentHTML('beforebegin','<p class="muted" id="tableCoverageStatus" role="status">超出当前首图范围。</p>');
  }else if(range)focusRecord(r.key,r.pts[0]);
  return;
 }
 const [a,b]=range,pad=Math.min(30*min,Math.max(2000,(b-a)*.015));
 if(Array.from($('statKey')?.options||[]).some(o=>o.value===lane))current().stat=lane;
 if(keys.some(k=>!current().keys.includes(k)))switchKeys([...new Set([...current().keys,...keys])]);
 view.release();view.set([a-pad,b+pad]);go('lane-'+lane)}
function dataGuide(){
 const link=(txt,key)=>`<button class="link" onclick="browseUnit('${key}')">${txt}${ic('right',12)}</button>`;
 const row=(title,desc,keys,key)=>{
  const trackKey=keys.includes(' ')?'':keys;
  const help=trackKey?trackHelp(tracks[trackKey]):sourceHelp(key);
  return `<div class="unitRow"><div class="unitLabel"><b>${title}</b>${hint(title,help)}</div><div class="unitInfo">${desc}</div><div class="unitActions">${keys?`<button class="jumpTrack" onclick="openPeriod('${keys}')">${ic('time',15)}查看时段</button>`:''}${key?link('明细',key):''}</div></div>`;
 };
 let html='',title='';
 if(route==='performance'){
  title='速率与延迟的单位';
  html+=row('上游估值与接口设置','上游原值：Kbps；接口原值：bps。','sdDown estimate sdUp upest','upstream');
  html+=row('连接路径带宽','原值 Bps（字节/秒），图表用 Mbps。','pathDown pathUp','flow');
  html+=row('高带宽事务','kbps','afterRx afterTx','hi');
  html+=row('SFA 排队延迟','ms','qBE qVI qVO qAV','sfaq');
  html+=row('SFA 蜂窝 TCP','RTT：ms','sfar','sfar');
 }else if(route==='diagnostics'){
  title='功率与能量的单位';
  html+=row('基带功率','mW（模型）','power','power');
  html+=row('顶层能量','mWh（模型）','bbEnergy','bbdetail');
  html+=row('BB 小时能量','mWh（模型）','bbHour','energy');
  html+=row('BB 日能量','mWh（模型）','bbDay','energy');
  html+=row('BB-Pssi 能量','mWh（模型）','pssiHour pssiDay','energy');
 }else{
  title='使用时长与分档';
  html+=row('应用信号等级使用时间','秒 · 多应用时长可重叠','app0 app1 app2 app3 app4','cond');
  html+=row('LTE 原始分档','816656 / 816657','lte816656 lte816657','ltehist');
 }
 return `<section class="card unitGuide" id="units"><div class="title"><h3>${title}</h3></div>${html}</section>`
}
function energyNavigator(nav){
 nav.energy=true;nav.el.classList.add('energyNav');nav.lanes=[['bbHour','小时能量'],['bbDay','每日能量'],['power','基带功率'],['bbEnergy','能量明细']];
 nav.el.querySelector('.title').innerHTML=`<h3><span class="overviewName"></span><span class="overviewHelp"></span><span class="badge">BB · mWh</span></h3><select aria-label="能量汇总粒度" id="energyMode"><option value="bbDay">按日</option><option value="bbHour">按小时</option></select>`;
 $('energyMode').value=energyMode(current());$('energyMode').onchange=e=>{current().energyMode=e.target.value;nav.owner.refreshDomain();renderStats()};
}
 function pageLayout(){document.body.classList.remove('expanded');statData=null;$('page').innerHTML=`<section class="card overview" id="overview"></section><section class="card timeline" id="timeline"><div id="chart"></div></section>`+(route=='wireless'?`<section id="mobility" class="card"></section>`:'')+`<section class="card metrics" id="metrics"></section><section id="insights" class="card"></section>`+dataGuide()+(route==='diagnostics' && typeof qualitySection==='function'?qualitySection():'')+supplement()+'<div id="records"></div>';if(typeof renderInsights!=='function')$('insights').hidden=true}
function anchors(){return [['overview',route=='performance'?'数据覆盖':route=='diagnostics'?'能量历史':'全局导航'],['timeline','时间线'],...app().groups.map(([title],i)=>['group'+i,title]).filter(([id])=>$(id)),...(route=='wireless'?[['mobility','事件关联']]:[]),['metrics','选区统计'],...($('insights').hidden?[]:[['insights',route==='diagnostics'?'异常通知核查':'专业分析']]),['units',route=='wireless'?'时长与分档':route=='performance'?'速率与延迟单位':'功率与能量单位'],...(route=='performance'?[['rank','进程流量排行']]:route=='diagnostics'?[...($('quality')?[['quality','数据质量']]:[]),['coverage','首末记录']]:[]),['records',route=='diagnostics'?'全部数据明细':'记录明细']]}
function filterRows(){let s=tableState,q=$('query').value.toLowerCase().trim(),[a,b]=current().range??[];let timed=D[s.k][4].includes(0);$('scopeLabel').hidden=!timed;
 s.data=rows(s.k).filter(r=>{if(timed&&$('inRange').checked){let l=r[0],h=l;
  if(s.k=='speed'){const bounds=speedBounds(r);if(!bounds)return false;[l,h]=bounds}if(s.k=='usage'||s.k=='bbdetail')h=r[1];if(['dns','push'].includes(s.k))h=Math.min(last,h+hour);
 if(['nrhist','ltehist'].includes(s.k))l-=r[2];if(s.k=='acct')l-=r[1];if(s.k=='rrc')l-=r[3];
 if(l===h?!visible(l,a,b):!overlap(l,h,a,b))return false}
 return !q||r.some((v,j)=>cellText(s.k,v,j).toLowerCase().includes(q))});s.page=0;sortRows()}
function focusRecord(k,p,{center,width,allowCoverage=false,evidence}={}){
 if(!p)return false;
 const r=tracks[k];
  if(k==='histnr'&&!nrWindow(p.r).fractions){browse(r,p,[p]);return false}
 if(allowCoverage&&!inScope(p,view.domain)){
  const alternate=coverageSource(route,k);
  if(alternate&&inScope(p,recordExtent(alternate.records)))switchCoverage(k);
 }
 if(!inScope(p,view.domain)){browse(r,p,k==='histnr'?nrByMode[nrMode]:r.records);return false}
 if(!current().keys.includes(k)){current().keys.push(k);make()}
 const t=scopeTime(p,view.domain,p.t+(p.end-p.t)/2);
 view.set(constrain(center??t,width??Math.max(Math.min(90000,view.w),(p.end-p.t)*3)));
 view.pin(scopeTime(p,current().range,t),p,null,evidence);go('lane-'+k);return true;
}
function focusEvent(i){
 const r=sw[i];eventView(i);
 if(focusRecord('changes',tracks.changes.byRow.get(r),{center:r[0]+7000,width:48000,allowCoverage:true}))go('timeline');
}
function togglePanel(){current().pane=!current().pane;view.el.classList.toggle('noPanel',!current().pane);$('panelBtn').setAttribute('aria-pressed',current().pane);view.redraw()}
function expand(){document.body.classList.toggle('expanded');go('timeline');view.redraw()}
addEventListener('keydown',e=>{if(e.key==='Escape'&&!tipTarget&&document.body.classList.contains('expanded')&&!dlg.open)expand()});
function pointGroupTools(){return `<div class="pointGroupTool"><label for="pointGroup">测量点分组</label><select id="pointGroup"><option value="0">自动</option><option value="-1">原始点</option><option value="1000">1 秒</option><option value="5000">5 秒</option><option value="10000">10 秒</option><option value="30000">30 秒</option><option value="60000">1 分钟</option></select>${hint('测量点分组','仅影响显示。')}<span id="pointGroupStatus" role="status" hidden></span></div>`}
const displayPeriod=ms=>ms<1000?`${fmt(ms)} ms`:ms<min?`${fmt(ms/1000)} 秒`:ms<hour?`${fmt(ms/min)} 分钟`:`${fmt(ms/hour)} 小时`;
function rangeTools(){return `<div class="rail"><div class="title"><h3>${ic('time',20)}${app().name}时间线 ${hint('时间线操作','滚轮缩放，拖动平移，Shift 拖选放大。点击固定读数。')}</h3><div class="flex">${pointGroupTools()}<select aria-label="定位关键时刻" id="moments" onchange="let v=this.value;this.selectedIndex=0;if(v=='peak')quick(v);else if(v)focusEvent(+v)"><option value="">定位关键时刻</option>${peak&&route!='diagnostics'?'<option value="peak">'+hms(peak[0])+' 下行峰值</option>':''}${route=='wireless'?sw.map((r,i)=>`<option value="${i}">${hms(r[0])} ${r[1]} → ${r[2]}</option>`).join(''):''}</select><button class="plain" onclick="pick()">${ic('filter',15)}轨道 ${current().keys.length}</button><button class="ib" id="panelBtn" aria-pressed="${current().pane}" title="显示或收起读数" aria-label="显示或收起读数" onclick="togglePanel()">${ic('inspect')}</button>${button('expand','切换专注视图','expand()')}</div></div><div class="controls"><button class="link" id="bounds" onclick="datePicker()"></button><span id="span"></span><div class="toolgroup"><button class="ib" id="back" title="撤销上次缩放或平移" aria-label="撤销" onclick="view.back()">${ic('undo',17)}</button>${button('minus','缩小','view.zoom(1.6)')}${button('plus','放大','view.zoom(1/1.6)')}<button class="ib" title="默认范围" aria-label="默认范围" onclick="view.reset()">${ic('reset',16)}</button><button class="allBtn" onclick="view.set(startRange())">全时段</button></div></div><p class="muted" id="coverageStatus" hidden><span role="status"></span> <button class="link" onclick="switchCoverage('')">返回默认首图 ${ic('right',12)}</button></p><div class="axis"><div>归档时区</div><div class="ticks"></div><button id="focusTime" onclick="view.release()"></button></div></div>`}
function eventJump(){if(route!='wireless')return;if(!sw.length){const mobility=$('mobility');if(!mobility.firstElementChild)mobility.innerHTML=`<h3>制式变化前后 ${hint('事件对齐',sourceHelp('changes','changesAround'))}</h3><p class="muted">未观测到明确的制式变化通知。</p>`;return}let target=view.t??(view.a+view.b)/2;let i=sw.reduce((j,r,i)=>Math.abs(r[0]-target)<Math.abs(sw[j][0]-target)?i:j,0);let selector=$('eventWhich');if(!selector||visible(sw[i][0],view.a,view.b)&&!visible(sw[+selector.value][0],view.a,view.b))eventView(i)}
function eventView(i){
 const anchor=sw[i],z=anchor[0],{sub}=sourceHint('changes',anchor),sources=[['snap','服务小区'],['radio','信号测量'],['changes','制式通知'],['voice','语音 / IMS'],['registration','承载注册']],seq=[];
 for(const [k,name] of sources)rows(k).forEach((r,j)=>{
  if(Math.abs(r[0]-z)>5000)return;
  const rowSub=sourceHint(tableSource(k),r).sub;
  if(rowSub!=null&&sub!==rowSub)return;
  const signal=k==='radio'?[[qmiRsrp(r[2]),'dBm'],[radioValue(r[3]),'dB'],[radioValue(r[4]),'dB']].map(([v,u])=>v==null?'—':v+' '+u).join(' · '):'';
  const value=k==='snap'?`${r[3]} · ${r[4]} · ${r[1]} · ${r[15]}`:k==='radio'?`${r[1]} · ${signal}`:k==='changes'?r[1]+' → '+r[2]:k==='voice'?r[3]:`serviceOpt ${r[2]} · ${r[5]??'—'}`;
  seq.push({t:r[0],k,j,name,text:`${rowSub==null?'订阅未标 · 仅时间对照':'SIM '+rowSub} · ${value}`,anchor:r===anchor});
 });
 seq.sort((a,b)=>a.t-b.t);
 const sourceColumns=sources.map(([key,name])=>{
  const help=key==='radio'?sourceHelp(key,'eventSignal','',sub):sourceHelp(key);
  return `<th>${name}${key==='radio'?'<small>RSRP / RSRQ / SNR</small>':''}${hint(name,help)}</th>`;
 }).join('');
 hideTipIn($('mobility'));
 $('mobility').innerHTML=`<div class="title"><h3>制式变化前后 ${hint('事件对齐',sourceHelp('changes','changesAround'))}</h3><select id="eventWhich" aria-label="制式变化事件" onchange="eventView(+this.value)">${sw.map((r,j)=>`<option value="${j}" ${i===j?'selected':''}>${stampShort(r[0])}　${esc(r[1])} → ${esc(r[2])} · ${sourceHint('changes',r).sub==null?'订阅未标':'SIM '+esc(sourceHint('changes',r).sub)}</option>`).join('')}</select><button class="link" onclick="focusEvent(${i})">在时间线中定位 ${ic('right',13)}</button></div><p class="muted">前后各 5 秒 · 共 ${sw.length} 次通知</p><div class="wide"><table class="eventTable"><thead><tr><th>时间</th><th>相对时间</th>${sourceColumns}</tr></thead><tbody>${seq.map(e=>`<tr class="${e.anchor?'zero':''}"><td><button class="stamp" onclick="locateRecord('${e.k}',rows('${e.k}')[${e.j}])">${stampShort(e.t)}</button></td><td>${e.t-z>0?'+':''}${e.t-z} ms</td>${sources.map(([,n])=>`<td>${e.name===n?esc(e.text):''}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function eventTime(k,r){
 const t=r[0];
 if(view.domain&&visible(t,...view.domain)){view.set(constrain(t,30000));view.pin(t,null);go('timeline');return}
 dlg.innerHTML=`<div class="title"><h3>${D[k][0]}${hint(D[k][0],sourceHelp(k))}</h3>${button('close','关闭','dlg.close()')}</div><p class="muted" role="status">${outOfScope}</p>${detailFacts(k,r)}`;
 dlg.showModal();
}

function surface(cv){let w=cv.clientWidth,h=cv.clientHeight,scale=Math.min(devicePixelRatio||1,2);cv.width=Math.round(w*scale);cv.height=Math.round(h*scale);let c=cv.getContext('2d');c.scale(scale,scale);return {c,w,h}}
function ticksFor(a,b,w){
 if(a==null)return [];
 if(a===b)return [{t:a,f:.5,text:clock(a)}];
 const span=b-a,day=24*hour,wide=span>12*hour,minimum=span*(wide?96:62)/Math.max(1,w);
 const steps=[1,2,5,10,20,50,100,200,500,1000,2000,5000,10000,15000,30000,min,2*min,5*min,10*min,15*min,30*min,hour,2*hour,3*hour,6*hour,12*hour,day,2*day,7*day,14*day,28*day];
 const step=steps.find(x=>x>=minimum)||day*Math.ceil(minimum/day),origin=step%(7*day)===0?4*day:0,ticks=[];
 for(let t=Math.ceil((a+zone-origin)/step)*step+origin-zone;t<=b;t+=step){
  const f=(t-a)/span,at=full(t),text=step>=day?(span>300*day?at.slice(0,10):at.slice(5,10)):wide?at.slice(5,16):step>=min?at.slice(11,16):step>=1000?at.slice(11,19):at.slice(11,23);
  if(Math.min(f,1-f)*w>=Math.min(w/2,text.length*3.2))ticks.push({t,f,text});
 }
 return ticks;
}
const rawLteColors=[...rsColors,'#463398','#7151be','#ab69ce','#c56da6','#92507f','#562961'];
const rawLteLabels=rawLteColors.map((_,i)=>'档'+i);
const powerThresholds=[-120,-110,-100,-90,-80];
const pointWeights=p=>{
 const index=powerThresholds.findIndex(value=>p.v<value);
 return rsColors.map((_,i)=>Number(i===(index<0?rsColors.length-1:index)));
};
function wirelessOverview(s){
 const {overviewRat:rat,lteHistoryKey}=s;
 if(rat==='NR'&&hasNrHistory)return {kind:'nrHistory',title:'历史 NR 信号强度分布',src:'nrhist',key:'histnr',rat,records:nrByMode[nrMode],labels:rsLabels,colors:rsColors,unit:'dBm'};
 const points=rat==='NR'?nrPointSource:rat==='LTE'?signalPoints.LTE:[];
 if(points.length){
  const extra=points===nrPointSource&&!signalPoints.NR.length;
  return {kind:'points',title:rat+' 接收功率测量分布',src:extra?'extraSignal':'radio',key:'pointDistribution',rat,records:points,labels:rsLabels,colors:rsColors,unit:'dBm',weights:pointWeights,
   source:extra?'未标订阅':'QMI 信号测量',note:'测量点占比，非驻留时长。'};
 }
 if(rat==='LTE')return {kind:'lteHistory',title:'LTE 原始分档权重',src:'ltehist',key:'lteBins:'+lteHistoryKey,rat,records:lteHistory[lteHistoryKey],labels:rawLteLabels,colors:rawLteColors,weights:p=>lteHistoryWeights.get(p),
  source:'AWD '+lteHistoryKey.slice(3),note:'档位未标定，权重无时间单位。'};
 return {kind:'empty',title:'蜂窝记录覆盖',records:[]};
}
const energyMode=s=>s.energyMode||'bbDay';
const counterKeys=['counter','out'];
const signalTrack=row=>['rs','sn','rq','rssi'].find(k=>tracks[k].byRow.get(row)?.v!=null)??'rs';
let simCoverage;
function signalCoverage(sim){
 if(!simCoverage){
  simCoverage=new Map();
  for(const row of radio){
   const sub=row[6];
   if(!Number.isFinite(row[0])||!knownSubscription(sub)||!hasQmiMeasurement(row,2,6))continue;
   if(!simCoverage.has(sub)){
    const track={key:'sim:'+sub,name:`SIM ${sub} 信号测量`,kind:'event',src:'radio',source:'radio',unit:'',color:blue,records:[]};
    simCoverage.set(sub,{track,records:track.records,sim:sub});
   }
   const p=tracks[signalTrack(row)].byRow.get(row);
   simCoverage.get(sub).records.push(p);
  }
  for(const {records} of simCoverage.values())records.sort((a,b)=>a.t-b.t);
 }
 return simCoverage.get(sim);
}
function coverageSource(page,key){
 if(page==='wireless'&&key?.startsWith('sim:'))return signalCoverage(+key.slice(4));
 const track=tracks[key];
 if(!track||track.kind==='hour')return null;
 const records=key==='histnr'?nrByMode[nrMode]:lteHistory[key]??track.pts;
 return records.length?{track,records}:null;
}
function coverageChoices(s){
 const keys=new Set([...app().defaults,...s.keys,s.coverage].filter(Boolean));
 return [...keys].map(k=>coverageSource(route,k)).filter(Boolean);
}
function switchCoverage(key,range){
 const source=key?coverageSource(route,key):null;
 if(key&&!source)return false;
 const s=current();s.coverage=key||null;
 if([...($('statKey')?.options??[])].some(o=>o.value===key))s.stat=key;
 if(source&&tracks[key]&&!s.keys.includes(key)&&app().groups.some(g=>keysFor(g).includes(key)))switchKeys([...s.keys,key]);
 view.refreshDomain(range??overviewExtent(route));renderStats();return true;
}
function primaryExtent(page){
 if(page==='wireless')return recordExtent(wirelessOverview(state.wireless).records);
 return extent(page==='performance'?counterKeys:[energyMode(state.diagnostics)]);
}
function overviewExtent(page){
 const alternate=coverageSource(page,state[page].coverage);
 if(alternate)return recordExtent(alternate.records);
 const primary=primaryExtent(page);
 if(primary)return primary;
 // Other evidence supplies navigation only when the main series has no valid record.
 if(page==='wireless')return (state.wireless.overviewRat==='NR'?recordExtent(nrPointSource):null)??
  extent(['rs','sn','rq','rssi','band','bw','upbw','freq','upfreq','cc','changes','net','voice','duplex','reg','services','system','app0','app1','app2','app3','app4','sfa','lqm','reporting','screen','failures'])??extent(['rx','tx','rtt','state']);
 if(page==='performance')return extent(['rx','tx'])??
  extent(['rtt','dns','tls','duration','retrans','flow','estimate','upest','afterRx','afterTx','sdDown','sdUp','usage','queue','pathDown','pathUp','advice','srtt','jitter','sfar','failures']);
 return extent(['power','bbEnergy','state','acct','histnr','cc','voices','pssi','reporting','screen','failures'])??
  extent(['bbHour','bbDay','pssiHour','pssiDay']);
}
function overviewLegend(source){
 return (source.labels??[]).map((label,i)=>`<span><i style="background:${source.colors[i]}"></i>${label}${source.unit?' '+source.unit:''}</span>`).join('');
}
function paintOverviewBins(c,source,time,x,w,top,height,label,marks){
 c.fillStyle=plotGrid();
 for(const pc of [0,25,50,75,100]){
  const y=top+height*(1-pc/100);c.fillRect(0,Math.round(y),w,1);label(pc+'%',y);
 }
 const bins=new Map();
 // Measurements use their timestamps; AWD buckets use the report end, retaining the original whole-window weights.
 for(const p of source.records){
  if(p.end<time.a||p.end>time.b)continue;
  const i=time.index(p.end);
  if(!bins.has(i))bins.set(i,{i,records:[],weights:source.colors.map(()=>0)});
  const group=bins.get(i);
  group.records.push(p);source.weights(p).forEach((v,j)=>group.weights[j]+=v);
 }
 for(const group of bins.values()){
  const [start,end]=Timeline.binBounds(time,group);
  const [binStart,binEnd]=time.bounds(group.i);
  const l=clamp(x(start),0,Math.max(0,w-1)),r=Math.max(l+1,Math.min(w,x(end))),total=sum(group.weights);
  let base=top+height;
  group.weights.forEach((weight,j)=>{
   if(!weight)return;
   const bar=height*weight/total;c.fillStyle=plotColor(source.colors[j]);c.fillRect(l,base-bar,r-l,bar);base-=bar;
  });
  Object.assign(group,{start:binStart,end:binEnd,total,overviewSource:source});
   hitMark(marks,l,r,top,top+height,{group,y:()=>0,rx:start===end?2:0,ry:0});
 }
}
function overviewBinRows(group,p){
 const {overviewSource:source,records,weights,total,start,end}=group,points=source.kind==='points';
 const bins=source.labels.map((label,i)=>`<span><i style="background:${source.colors[i]}"></i>${label}${source.unit?' '+source.unit:''} <strong>${points?'':fmt(weights[i])+' · '}${(100*weights[i]/total).toFixed(1)}%</strong></span>`).join('');
 const denominator=points?`${fmt(total)} 个有效测量点`:`${fmt(records.length)} 窗 · 总权重 ${fmt(total)}`;
 const record=points?`${sourceLabel(tracks[p.key],p)} · ${metricReadout(tracks[p.key],p)}`:`原窗 ${clock(p.t)} – ${hms(p.end)}`;
 return `<b>${clock(start)} – ${clock(end)}</b><br>${source.source} · ${denominator}<div class="overviewBinValues">${bins}</div><small>${points?clock(p.end)+' · ':''}${esc(record)}</small>`;
}
function paintCoverage(c,r,records,time,x,w,h,label,marks){
 if(r.key==='histnr')return paintHistory(c,records,time,x,w,2,h-4,label,marks);
 let y=()=>h/2;
 if(!['event','cat','state'].includes(r.kind)&&!layers[r.key]){
  let low=Infinity,high=-Infinity;
  for(const {v} of records){low=Math.min(low,v);high=Math.max(high,v)}
  const scale=numericScale(c,w,h,low,high,label,{zero:durationKind(r)||r.kind==='bucket'||r.src==='counter'});
  y=p=>scale(p.v);
 }
 return durationKind(r)?paintIntervals(c,r,records,time,x,w,y,marks):paintPoints(c,r,records,time,x,y,marks);
}
class Overview{
 constructor(owner){this.owner=owner;this.el=$('overview');this.rf=route==='wireless';this.lanes=route=='performance'?[['rx','实测吞吐'],['rtt','连接 RTT'],['estimate','接口设置'],['afterRx','历史事务']]:[['rs','信号测量'],['band','服务小区'],['bw','载波配置'],['rx','实测吞吐']];
   const s=current(),rfControls=`<div class="overviewControls">${overviewRats.length>1?`<label for="overviewRat">首图制式 <select id="overviewRat" aria-label="首图制式">${ratOptions(overviewRats,s.overviewRat)}</select></label>`:''}${hasNrHistory?`<label id="overviewNrMode" for="binMode">周期分组 ${nrSelector()}</label>`:''}${lteHistorySources.length>1&&!signalPoints.LTE.length?`<label id="overviewLteHistory" for="overviewLteMetric">AWD 指标 <select id="overviewLteMetric">${lteHistorySources.map(k=>`<option value="${k}" ${k===s.lteHistoryKey?'selected':''}>${k.slice(3)}</option>`).join('')}</select></label>`:''}</div>`;
   this.el.classList.toggle('wirelessNav',this.rf);
     this.el.innerHTML=`<div class="title"><h3><span class="overviewName"></span><span class="overviewHelp"></span><span class="badge"></span></h3>${this.rf?rfControls:`<span class="quiet">Powerlog · ${esc(counterInterface||'无可用接口')}</span>`}</div><label class="overviewScope" for="overviewScope">数据覆盖 <select id="overviewScope" aria-label="数据覆盖"></select></label><div class="legend3"></div><div class="whole"><div class="leftAxis"></div><div class="navigator" id="navBox"><canvas></canvas><div class="frame"><b data-act="a"></b><b data-act="b"></b></div><div class="guideLine" hidden></div><div class="navTip" hidden></div></div><div class="fullTicks"></div></div><div class="navFoot"><button class="unitLink" onclick="go('units')">${ic('info',14)} ${route=='wireless'?'时长与分档':route=='performance'?'速率与延迟单位':'功率与能量单位'} ${ic('right',12)}</button><button class="link" id="coverageJump">查看时间线 ${ic('right',12)}</button></div>`;
   if(route=='diagnostics')energyNavigator(this);
   if(this.rf&&!tracks.rs.pts.length&&tracks.extraSignal.pts.length)this.lanes[0]=['extraSignal','未标订阅 NR'];
    if($('overviewRat'))$('overviewRat').onchange=e=>changeWirelessRat(e.target.value);
    if($('overviewLteMetric'))$('overviewLteMetric').onchange=e=>{s.lteHistoryKey=e.target.value;owner.refreshDomain();renderStats()};
    $('overviewScope').onchange=e=>switchCoverage(e.target.value);
  $('coverageJump').onclick=()=>{if(!this.rf)owner.reset();go('timeline')};this.box=$('navBox');this.frame=this.box.querySelector('.frame');this.tip=this.box.querySelector('.navTip');this.guide=this.box.querySelector('.guideLine');this.box.onpointerleave=()=>this.hide();this.box.onpointerdown=e=>this.down(e);this.box.onpointermove=e=>this.move(e);this.box.onpointerup=e=>this.up(e);this.box.onpointercancel=()=>{this.drag=null;this.sync()};this.box.ondblclick=()=>owner.reset();this.box.addEventListener('wheel',e=>{if(e.ctrlKey||!owner.domain)return;e.preventDefault();const t=this.time(this.pos(e));owner.wheel(e,owner.w?clamp((t-owner.a)/owner.w,0,1):.5,t);this.hide()},{passive:false});
  }
  x(t){return this.length?(t-this.start)/this.length*this.w:this.w/2}
  time(x){return x<=0?this.start:x>=this.w?this.end:clamp(Math.round(this.start+x/this.w*this.length),this.start,this.end)}
  pos(e){return clamp(e.clientX-this.box.getBoundingClientRect().left,0,this.w)}
    draw(){
     const cv=this.box.querySelector('canvas');if(!cv.clientWidth)return;
      const s=current(),alternate=coverageSource(route,s.coverage),source=this.rf&&!alternate?wirelessOverview(s):null;
      const [start,end]=this.owner.domain??[null,null];
      const layout=[start,end,cv.clientWidth,cv.clientHeight,devicePixelRatio,dark,s.coverage,alternate?.records,source?.kind,s.overviewRat,s.lteHistoryKey,nrMode,s.energyMode];
     if(this.layout?.every((value,i)=>value===layout[i])){this.sync();return}
     this.layout=layout;
     this.start=start;this.end=end;this.length=end-start;
     const {c,w,h}=surface(cv);this.w=w;this.hh=h-76;const hh=this.hh;
    const time=Timeline.grid(start,end,w,zone),x=t=>this.x(t),marks=this.marks=[];
    c.fillStyle=dark?'#272a30':'#f7f9fc';c.fillRect(0,0,w,hh);for(let i=0;i<4;i++)c.fillRect(0,hh+13+17*i,w,8);
    const ticks=ticksFor(start,end,w);
    const endpoints=this.length?`<span class="first">${clock(start)}</span><span class="last">${clock(end)}</span>`:'';
    const labelsBetween=ticks.filter(({f,text})=>!this.length||Math.min(f,1-f)*w>=116+text.length*3.2);
    this.el.querySelector('.fullTicks').innerHTML=endpoints+labelsBetween.map(({f,text})=>`<span style="left:${f*100}%">${text}</span>`).join('');
   c.fillStyle=plotGrid();for(const {f} of ticks)c.fillRect(Math.round(f*w),0,1,h);
    let labels=[],note='';
    const label=(text,y)=>labels.push([text,y]);
    const keys=this.energy?[energyMode(s)]:counterKeys;
    const choices=coverageChoices(s),selector=$('overviewScope'),badge=this.el.querySelector('.badge');
    selector.innerHTML='<option value="">默认首图</option>'+choices.map(({track:r})=>`<option value="${r.key}">${esc(r.name)}</option>`).join('');
    selector.value=alternate?s.coverage:'';selector.parentElement.hidden=!choices.length;
    const controls=this.el.querySelector('.overviewControls, #energyMode, .title .quiet');
    if(controls)controls.hidden=!!alternate;
    badge.hidden=false;
      if(alternate){
       const {track:r,records,sim}=alternate;
       this.el.querySelector('.overviewName').textContent=r.name+' · 数据覆盖';
       const body=knownSubscription(sim)?sourceHelp(r.src,'signalCoverage','',sim):trackHelp(r);
       setHelp(this.el.querySelector('.overviewHelp'),r.name,body);
       this.el.querySelector('.legend3').innerHTML=`<span><i style="background:${r.color}"></i>${esc(unitText(r)||TYPES[r.kind])}</span>`;
       badge.textContent=`${fmt(records.length)} ${r.key==='histnr'?'有效窗':'条有效记录'}`;
        paintCoverage(c,r,records,time,x,w,hh,label,marks);
      }else if(source){
      const nr=source.kind==='nrHistory',empty=source.kind==='empty';
      this.el.querySelector('.overviewName').textContent=source.title;
       setHelp(this.el.querySelector('.overviewHelp'),source.title,empty?'':sourceHelp(source.src,source.key,source.rat));
      this.el.querySelector('.legend3').innerHTML=overviewLegend(source);
      if($('overviewNrMode'))$('overviewNrMode').hidden=!nr;
      if($('overviewLteHistory'))$('overviewLteHistory').hidden=source.kind!=='lteHistory';
       badge.hidden=empty;
      if(nr){
        const list=nrRangeRecords(time.a,time.b);paintHistory(c,list,time,x,w,2,hh-4,label,marks);
       badge.textContent=`RSRP · ${fmt(list.length)} 有效窗`;
        if(!list.length)note='当前分组无有效窗口。';
      }else if(empty){
       c.fillStyle=plotInk();c.font='12px Segoe UI, sans-serif';c.textAlign='center';c.fillText('无可绘制的信号分布',w/2,hh/2);
      }else{
       paintOverviewBins(c,source,time,x,w,2,hh-4,label,marks);
       badge.textContent=`${fmt(source.records.length)} ${source.kind==='points'?'个有效点':'有效窗'}`;
        note=source.note;
      }
    }else{
     this.el.querySelector('.overviewName').textContent=this.energy?'基带模型能量历史':'接口累计流量与数据覆盖';
     setHelp(this.el.querySelector('.overviewHelp'),this.energy?'能量历史':'累计流量',this.energy?trackHelp(tracks[keys[0]]):sourceHelp('counter'));
     badge.textContent=this.energy?'BB · mWh':'累计 MB';
     if(!this.energy){
      const legend=this.el.querySelector('.legend3');hideTipIn(legend);
       legend.innerHTML=counterKeys.map((key,i)=>`<span><i style="background:${tracks[key].color}"></i>${i?'发送':'接收'}${hint(tracks[key].name,trackHelp(tracks[key]))}</span>`).join('')+'<span>▲ 计数回退</span>';
     }
     let minValue=0,maxValue=0;
     for(const k of keys)for(const p of Timeline.range(tracks[k].pts,time.a,time.b)){minValue=Math.min(minValue,p.v);maxValue=Math.max(maxValue,p.v)}
    const Y=numericScale(c,w,hh,minValue,maxValue,label,{zero:true});
      for(const k of keys){const r=tracks[k];paintPoints(c,r,Timeline.range(r.pts,time.a,time.b),time,x,p=>Y(p.v),marks)}
     paintCollisions(c,marks);
     if(this.energy){const r=tracks[keys[0]];this.el.querySelector('.legend3').innerHTML=`<span><i style="background:${r.color}"></i>${r.name} · ${fmt(r.pts.length)} 条</span><span>○ 近似时间</span>`}
   }
   this.lanes.forEach(([k,name],j)=>{
     const y=hh+17+j*17,r=tracks[k],list=Timeline.range(r.pts,time.a,time.b);label(name,y);c.fillStyle=plotColor(r.color);c.strokeStyle=c.fillStyle;
    if(durationKind(r)){
      const plan=Timeline.intervals(list,time,w,undefined,false,exactOverlapLimit);
     for(const span of plan.spans)c.fillRect(x(span.start),y-3,x(span.end)-x(span.start),6);
     for(const group of plan.bins){const [a,b]=Timeline.binBounds(time,group),middle=(x(a)+x(b))/2;c.fillRect(middle-1,y-3,2,6)}
     }else{
      const plan=Timeline.points(list,time,()=>0);
     for(const p of plan.exact)c.fillRect(x(p.t)-.6,y-3,1.2,6);
     for(const group of plan.bins){const [a,b]=Timeline.binBounds(time,group),middle=(x(a)+x(b))/2;c.fillRect(middle-1,y-3,2,6)}
    }
   });
   this.el.querySelector('.leftAxis').innerHTML=labels.map(([text,y])=>`<span style="top:${y}px">${esc(text)}</span>`).join('');
    const noData=start==null?'无可导航的记录。':!alternate&&!primaryExtent(route)&&source?.kind!=='empty'?'首图无有效记录。':'';
    this.el.querySelector('.overviewNote')?.remove();
    if(note||noData)this.el.insertAdjacentHTML('beforeend',`<p class="footNote overviewNote" role="status">${note||noData}</p>`);
    this.sync();
  }
  sync(a=this.owner.a,b=this.owner.b){
   this.frame.hidden=a==null;if(this.frame.hidden)return;
   const width=this.length?Math.max(2,this.x(b)-this.x(a)):this.w;
   this.frame.style.left=clamp(this.x(a),0,this.w-width)+'px';this.frame.style.width=width+'px';this.frame.classList.toggle('thin',width<26);
  }
  hide(){this.tip.hidden=this.guide.hidden=true}
  down(e){if(e.button!==0||!this.owner.domain)return;let x=this.pos(e),v=this.owner,a=v.a,b=v.b;this.box.setPointerCapture(e.pointerId);this.hide();this.drag={x,a,b,mode:e.shiftKey?'new':e.target.dataset.act||(this.time(x)>=a&&this.time(x)<=b?'pan':'new')};}
  move(e){
   const v=this.owner;if(!v.domain)return;
   const x=this.pos(e),t=this.time(x),d=this.drag;
   if(d){
    if(Math.abs(x-d.x)<3&&!d.moving)return;
    d.moving=true;
    const anchor=this.time(d.x),delta=t-anchor,w=d.b-d.a,minimum=Math.min(w,minZoom(v.domain));
    switch(d.mode){
     case 'pan':d.range=fitRange((d.a+d.b)/2+delta,w,v.domain);break;
     case 'new':d.range=constrain((t+anchor)/2,Math.abs(delta),v.domain);break;
     case 'a':d.range=[clamp(d.a+delta,this.start,d.b-minimum),d.b];break;
     case 'b':d.range=[d.a,clamp(d.b+delta,d.a+minimum,this.end)];break;
    }
    v.schedule(d.range);this.sync(...d.range);return;
   }
  let tip=this.tip;tip.hidden=this.guide.hidden=false;this.guide.style.left=x+'px';let msg='';const y=e.clientY-this.box.getBoundingClientRect().top;
   const hit=this.pick(x,y,t),p=hit?.record;
     if(y>this.hh){const [k,label]=this.lanes[clamp(Math.round((y-this.hh-17)/17),0,3)],list=Timeline.range(tracks[k].pts,this.start,this.end),range=recordExtent(list);msg=!range?'首图范围内未观测':`${label} · ${fmt(list.length)} 条<br>${dateShort(Math.max(range[0],this.start))} – ${dateShort(Math.min(range[1],this.end))}`}
   else if(hit?.group?.overviewSource)msg=overviewBinRows(hit.group,p);
    else if(p){const r=tracks[p.key];msg=`<b>${clock(p.t)}${p.end>p.t?' – '+hms(p.end):''}</b><br>${esc(r.name)} · ${esc(metricReadout(r,p))}${rollbackDot(r,p)?' · 计数回退':''}`+(p.key==='histnr'?binRows(p.r):'')+(hit.group?`<br>${groupSummary(hit.group)}`:'');}
   else msg=dateShort(t)+' · 附近无有效记录';
 tip.innerHTML=msg;tip.style.left=clamp(x<this.w/2?x+12:x-12-tip.offsetWidth,0,Math.max(0,this.w-tip.offsetWidth))+'px'
 }
  up(e){let d=this.drag;if(!d)return;this.drag=null;const x=this.pos(e),t=this.time(x),y=e.clientY-this.box.getBoundingClientRect().top;if(d.moving){this.owner.commit(d.range,[d.a,d.b]);return}
    if(y>this.hh){const [k]=this.lanes[clamp(Math.round((y-this.hh-17)/17),0,3)];openPeriod(k);return}
    const p=this.pick(x,y,t)?.record;
    if(p&&this.energy&&!current().coverage){const k=p.key;if(!current().keys.includes(k))switchKeys([...current().keys,k]);current().stat=k;view.set(constrain(p.t,(p.r[1]=='日'?72:6)*hour));view.pin(p.t,p);go('lane-'+k);return}
    if(p?.key==='histnr'){this.owner.set(constrain((p.t+p.end)/2,p.end-p.t));this.owner.pin(recordTime(p,t),p);return}
    if(p){focusRecord(p.key,p);return}this.owner.set(fitRange(t,d.b-d.a,this.owner.domain));
   }
  pick(x,y,t){
   const hit=Timeline.pick(this.marks,x,y,t),group=hit?.group;
   if(group?.overviewSource?.kind==='lteHistory')hit.record=group.records.reduce((a,b)=>Math.abs(b.end-t)<Math.abs(a.end-t)?b:a);
   return hit;
  }
}

 const modes={rs:'RSRP',sn:'SNR',rq:'RSRQ',rssi:'RSSI',bw:'PCC',freq:'PCC',dns:'DNS',rtt:'RTT',tls:'TLS 1.3'};
const channelId=(band,channel)=>band+':'+channel;
const valueLayers=(key,label)=>[...new Map(tracks[key].pts.map(p=>[p.v,label(p.v)]))].sort(([a],[b])=>String(a).localeCompare(String(b),'zh-CN',{numeric:true}));
const layers={channel:rows('chan').slice().sort((a,b)=>Number(!!b[0]?.startsWith('n'))-Number(!!a[0]?.startsWith('n'))||a[1]-b[1]).map(r=>[channelId(r[0],r[1]),(r[0]??'频段未知')+' · '+r[1]]),band:bands.map(b=>[b,b??'频段未知']),cell:valueLayers('cell',v=>v),state:valueLayers('state',v=>'状态 '+v),cc:[...new Map(tracks.cc.pts.map(p=>[channelId(p.r[2],p.v),p.r[2]+' · '+p.v]))]};
 if(tracks.lqm.pts.some(p=>!Number.isFinite(p.v)))layers.lqm=valueLayers('lqm',v=>v);
 layers.bwp=valueLayers('bwp',v=>'原码 '+v);
function categoryKey(r,p){return r.key==='channel'?channelId(p.r[3],p.v):r.key==='cc'?channelId(p.r[2],p.v):p.v}
 const stateRowHeight=lane=>lane.kind==='step'?52:25;
 function traceLane(r){const strata=layers[r.key],stateRows=stateTimelines[r.key]?.lanes,modeled=!!stateRows?.length;
   const unit=modeled?'':r.key=='histnr'?'权重占比':(modes[r.key]?modes[r.key]+' · ':'')+(unitText(r)||TYPES[r.kind]);
   const h=modeled?Math.max(38,8+sum(stateRows.map(stateRowHeight))):strata?.length?Math.max(58,strata.length*(r.key=='cell'?17:21)+10):r.kind=='event'?45:r.kind=='state'||r.kind=='cat'?50:r.key=='histnr'?129:105;
   return `<div class="lane${modeled?' stateLane':''}" id="lane-${r.key}" style="--h:${h}px;--lane:${r.color}"><div class="param"><div class="laneName"><b>${r.name}${hint(r.name,trackHelp(r))}</b>${unit?`<small>${unit}</small>`:''}</div><button class="laneOpen" title="${r.key==='histnr'?'浏览有效窗口':`浏览${r.name}记录`}"><strong></strong>${ic('right',12)}</button></div><div class="plot" tabindex="0" role="group" aria-label="${r.name}，左右键定位，回车查看明细"><canvas></canvas><i class="hit" hidden></i></div></div>`
 }
function titleGroup(g,i){let legend=g[0]=='信号质量'?`<span class="leg"><i class="dot" style="--c:${blue}"></i>NR${hint('NR 信号测量',sourceHelp('radio','','NR'))}<i class="dot" style="--c:${orange}"></i>LTE${hint('LTE 信号测量',sourceHelp('radio','','LTE'))}</span>`:'';return `<div class="grouptitle" id="group${i}">${ic(g[1],16)}${g[0]}${legend}</div>`}
const rfColor=(r,p)=>r.src==='radio'||r.src==='pcc'?(p.r[1]==='LTE'?orange:p.r[1]==='NR'?blue:p.c):p.c;
const plotColor=color=>`color-mix(in srgb,${color||blue} ${dark?74:77}%,${dark?'#f1f5ff':'#101728'})`;
const plotGrid=()=>dark?'#3e424b':'#e6eaf1';
const plotInk=()=>dark?'#c6ccd9':'#526176';
const tickText=v=>Number.isInteger(v)?fmt(v):String(+v.toPrecision(10));
const recordTime=(p,t)=>p.t===p.end?p.t:clamp(t,p.t,Math.max(p.t,p.end-1));
const rollbackDot=(r,p)=>r.key==='counter'&&p.r[3]===1||r.key==='out'&&p.r[4]===1;
 const groupExtent=(r,time,g,extrema=false)=>{const [start,end]=Timeline.binBounds(time,g);return Object.assign(Object.create(g),{r,start,end,extrema})};
 const groupSummary=g=>`${clock(g.start)} – ${clock(g.end)} · ${fmt(g.count??g.records.length)} 条原记录`+
   (g.extrema?` · 最低 ${metricReadout(g.r,g.low)} · 最高 ${metricReadout(g.r,g.high)}`:'');
function numericScale(c,w,h,lo,hi,label,options={}){
 const scale=Timeline.axis(lo,hi,options),pad=12,Y=v=>h-pad-(v-scale.lo)/(scale.hi-scale.lo)*(h-2*pad);
 c.fillStyle=plotGrid();for(const t of scale.ticks){const y=Y(t);c.fillRect(0,Math.round(y),w,1);label(tickText(t)+(options.fixed?.[1]===100?'%':''),y)}
 return Y;
}
  function hitMark(marks,x1,x2,y1,y2,data){
   const mark={x1,x2,y1,y2,rx:5,ry:7,...data};
   if(mark.group)Object.defineProperty(mark,'records',{get:()=>mark.group.records});
   marks.push(mark);
  }
  const snapshotPlotPlans=new WeakMap();
  const snapshotDash=[5,3],snapshotStrokeWidth=1.5,snapshotPointHalfWidth=1.6,snapshotPointHalfHeight=4;
  function visibleSnapshotSpans(model,a,b){
   if(!model?.spans.length)return [];
   if(!snapshotPlotPlans.has(model)){
    const spans=model.spans.map(span=>({t:span.start,end:span.end,span}));
    snapshotPlotPlans.set(model,spans);
   }
   return Timeline.range(snapshotPlotPlans.get(model),a,b);
  }
  function paintSnapshotSpans(c,r,spans,a,b,x){
   const marks=[],paths=new Map(),bySim=new Map();
   for(const {span} of spans){
    const left=x(Math.max(a,span.start)),right=x(Math.min(b,span.end)),y=r.y(span.from);
    // Subpixel pairs cannot be distinguished beneath the snapshot glyphs.
    if(right-left<1||!Number.isFinite(y))continue;
    const color=rfColor(r,span.from);
    const previous=bySim.get(span.sim);
    // Preserve the dash rhythm at shared endpoints, without filling a gap.
     const segment=previous?.to===span.from?previous:{left,right,y};
     segment.right=right;segment.to=span.to;
     if(segment!==previous){
      if(!paths.has(color))paths.set(color,[]);
      paths.get(color).push(segment);bySim.set(span.sim,segment);
     }
     hitMark(marks,left,right,y,y,{record:span.from,series:span,snapshotSpan:span,inkDash:[segment.left,...snapshotDash],inkY:snapshotStrokeWidth/2,rx:0,ry:4,endOpen:span.end<=b});
   }
   if(marks.length){
     c.save();c.setLineDash(snapshotDash);c.lineWidth=snapshotStrokeWidth;c.globalAlpha=dark?.56:.50;
    for(const [color,segments] of paths){
     c.beginPath();c.strokeStyle=plotColor(color);
     for(const {left,right,y} of segments){c.moveTo(left,y);c.lineTo(right,y)}
     c.stroke();
    }
    c.restore();
   }
   return marks;
  }
 const statePlotPlans=new WeakMap();
 const statePalette=[['#1764ae','#6bb6ff'],['#ac4924','#f6a374'],['#087b72','#67cfbd'],['#7047b0','#bda0ff'],
  ['#a53063','#ef91bc'],['#556e20','#b3ce77'],['#36579c','#94a8ed'],['#885b20','#dab875']];
 function statePlotPlan(model,track){
  if(statePlotPlans.has(model))return statePlotPlans.get(model);
  const colors=new Map();
  const rows=model.lanes.map(lane=>{
   let lo=Infinity,hi=-Infinity,integer=true;
   const collect=({value})=>{
    if(lane.kind==='band'&&!colors.has(value))colors.set(value,statePalette[colors.size%statePalette.length]);
    if(lane.kind==='step'&&Number.isFinite(value)){
     lo=Math.min(lo,value);hi=Math.max(hi,value);integer&&=Number.isInteger(value);
    }
   };
   lane.points.forEach(collect);lane.spans.forEach(collect);
   const fixed=track.range&&lo>=track.range[0]&&hi<=track.range[1]?track.range:undefined;
   const scale=lo<=hi?Timeline.axis(lo,hi,{count:3,integer,fixed}):null;
   const points=lane.points.map(point=>({t:point.p.t,end:point.p.t,point}));
   const spans=lane.spans.map(span=>({t:span.start,end:span.end,span}));
   return {lane,scale,points,spans};
  });
  const plan={rows,colors};statePlotPlans.set(model,plan);return plan;
 }
 function paintStateGlyphs(c,glyphs){
  for(const [shape,colors] of glyphs)for(const [color,points] of colors){
   c.beginPath();c.fillStyle=c.strokeStyle=color;c.lineWidth=1.5;
   for(const {x,y} of points.values()){
    if(shape==='event'){c.moveTo(x,y-5);c.lineTo(x,y+5)}
    else if(shape==='diamond'){
     c.moveTo(x-4,y);c.lineTo(x,y-4);c.lineTo(x+4,y);c.lineTo(x,y+4);c.closePath();
    }else{c.moveTo(x+2,y);c.arc(x,y,2,0,2*Math.PI)}
   }
   if(shape==='event')c.stroke();
   else{
    c.strokeStyle=dark?'#171a20':'#fff';c.lineWidth=1.5;c.stroke();c.fill();
   }
  }
 }
 function paintStateTimeline(c,r,model,a,b,x,w,h,label,marks){
  const {rows,colors}=statePlotPlan(model,r),centers=new Map();
  let top=(h-sum(rows.map(({lane})=>stateRowHeight(lane))))/2;
  c.font='11px Segoe UI, sans-serif';c.textAlign='left';c.textBaseline='middle';
  for(const [i,{lane,scale,points,spans}] of rows.entries()){
   const height=stateRowHeight(lane),middle=top+height/2,step=lane.kind==='step';
   const Y=value=>step&&scale&&Number.isFinite(value)?top+height-9-(value-scale.lo)/(scale.hi-scale.lo)*(height-18):middle;
   const color=value=>lane.kind==='band'?colors.get(value)[dark?1:0]:plotColor(r.color);
   c.fillStyle=plotGrid();
   if(i)c.fillRect(0,Math.round(top),w,1);
   label(lane.label,middle,'stateRowLabel');
   if(scale)for(const value of [scale.hi,scale.lo]){
    const y=Y(value);
    c.fillRect(0,Math.round(y),w,1);label(tickText(value)+(lane.unit?' '+lane.unit:''),y,'stateTick');
   }
   const locators=new Set();let previous;
   for(const {span} of Timeline.range(spans,a,b)){
    const left=x(Math.max(a,span.start)),right=x(Math.min(b,span.end)),width=right-left,y=Y(span.value),narrow=width<1;
    const mark={record:span.from,series:span,stateLane:lane,stateSpan:span,rx:0,ry:step?(narrow?8:4):(narrow?3:0),endOpen:span.end<=b};
    c.fillStyle=c.strokeStyle=color(span.value);c.globalAlpha=span.explicit?1:step?.76:dark?.28:.20;
    if(step){
     c.lineWidth=1.5;
     if(previous?.end===span.start&&previous.value!==span.value){
      Timeline.stroke(c,left,Y(previous.value),left,y);
     }
     Timeline.stroke(c,left,y,right,y);
    }else c.fillRect(left,y-6,width,12);
    c.globalAlpha=1;
    if(!step&&width>=30){
     const text=String(span.label??span.value);
     if(c.measureText(text).width+17<width){
      c.fillStyle=span.explicit?(dark?'#151c27':'#fff'):(dark?'#f1f5ff':'#182741');c.fillText(text,left+8,y);
     }
    }
    if(narrow){
     // This tick stays outside the point target; a span still requires its true x bounds.
     const mid=(left+right)/2,column=Math.round(mid);
     if(!locators.has(column)){
      locators.add(column);c.fillStyle=color(span.value);c.fillRect(mid-.5,step?y-8:y+7,1,2);
     }
    }
    hitMark(marks,left,right,step?y:y-6,step?y:y+6,mark);
    if(!centers.has(span.from))centers.set(span.from,y);
    previous=span;
   }
   const glyphs=new Map([['dot',new Map()],['diamond',new Map()],['event',new Map()]]);
   for(const {point} of Timeline.range(points,a,b)){
    const {p,value,transition}=point,px=x(p.t),y=Y(value),ink=color(value);
    const shape=lane.kind==='event'?'event':transition?'diamond':'dot',byColor=glyphs.get(shape);
    if(!byColor.has(ink))byColor.set(ink,new Map());
    // Coalesce overdraw at display resolution only. Every original point retains a mark.
    const pixels=byColor.get(ink),pixel=`${Math.round(px*2)}:${Math.round(y*2)}`;
    if(!pixels.has(pixel))pixels.set(pixel,{x:px,y});
    hitMark(marks,px,px,y,y,{record:p,series:point,stateLane:lane,statePoint:point,rx:shape==='dot'?4:5,ry:shape==='event'?6:5});
    centers.set(p,y);
   }
   paintStateGlyphs(c,glyphs);
   top+=height;
  }
  r.y=p=>centers.get(p)??h/2;
 }
 function paintCollisions(c,marks,start=0){
  const columns=new Map();
  for(let i=start;i<marks.length;i++){
   const mark=marks[i],column=Math.round((mark.x1+mark.x2)/8);
   if(!columns.has(column))columns.set(column,[]);
   columns.get(column).push(mark);
  }
  c.fillStyle=plotInk();c.font='bold 10px sans-serif';c.textAlign='left';c.textBaseline='bottom';
  for(const list of columns.values()){
   if(list.length<2)continue;
   list.sort((a,b)=>a.y1-b.y1);
   let bottom=-Infinity,first=null,added=false;
   for(const mark of list){
    if(mark.y1>bottom){first=mark;added=false;bottom=-Infinity}
    else if(!added&&mark.series!==first.series){c.fillText('+',first.x2+2,Math.max(10,first.y1));added=true}
    bottom=Math.max(bottom,mark.y2+5);
   }
  }
 }
  function paintSnapshotPoints(c,r,list,x,marks){
   const colors=new Map();
   for(const p of list){
    const px=x(p.t),y=r.y(p),color=rfColor(r,p);
    if(!colors.has(color))colors.set(color,plotColor(color));
     c.fillStyle=colors.get(color);c.fillRect(px-snapshotPointHalfWidth,y-snapshotPointHalfHeight,2*snapshotPointHalfWidth,2*snapshotPointHalfHeight);
     hitMark(marks,px,px,y,y,{record:p,series:p,inkX:snapshotPointHalfWidth,inkY:snapshotPointHalfHeight,rx:6});
   }
  }
  const pointPlans=new WeakMap();
  function paintPoints(c,r,list,time,x,Y,marks,mode=0){
  const event=r.kind==='event',point=r.plot&&r.kind==='pt',fixed=mode>0;
    const discrete=r.kind==='cat'||!!layers[r.key]||(!mode&&(r.src==='pcc'||r.src==='bw'||r.src==='upstream'||r.key==='bars'));
  const ratColumn=fixed?D[r.source][1].indexOf('制式'):-1;
  const scope=Timeline.groupOf(r,p=>discrete?categoryKey(r,p):'',ratColumn),series=p=>r.key+'·'+scope(p),start=marks.length;
  const detail=g=>groupExtent(r,time,g,point&&!discrete);
  let plan={exact:list,bins:[]};
  if(mode!==-1){
   const first=list[0],last=list.at(-1),cached=pointPlans.get(r.records);
   // The valid slice is immutable; clipping changes geometry, not membership.
   if(cached&&cached.first===first&&cached.last===last&&cached.step===time.step&&cached.mode===mode)plan=cached.plan;
   else{
    plan=Timeline.points(list,time,series,r.src==='counter'?p=>rollbackDot(r,p):undefined);
    pointPlans.set(r.records,{first,last,step:time.step,mode,plan});
   }
  }
  if(point)r.groupAt=plan.bins.length?p=>{
   const group=plan.groupFor(time.index(p.t),series(p));
   return group?detail(group):null;
  }:null;
 const color=p=>plotColor(rfColor(r,p));
 for(const group of plan.bins){
   const [a,b]=Timeline.binBounds(time,group),n=group.records.length;
    const middle=!fixed&&group.records[0].t===group.records[n-1].t?x(group.records[0].t):(x(a)+x(b))/2;
  const low=Y(group.low),high=Y(group.high),size=Math.min(3,Math.max(1,(x(b)-x(a))*.3));
  c.strokeStyle=c.fillStyle=color(group.low);c.globalAlpha=Timeline.countAlpha(n);c.lineWidth=1.5;
  if(event){
   Timeline.dot(c,middle,low,8);c.globalAlpha=1;c.font='10px sans-serif';c.textAlign='center';c.textBaseline='middle';
   if(x(b)-x(a)>16){c.fillStyle=dark?'#171a20':'white';c.fillText(n>99?'99+':n,middle,low)}
  }else if(discrete){c.fillRect(middle-size,low-4,2*size,8)}
  else{Timeline.binRange(c,middle,low,high,size);if(r.kind==='bucket'&&group.records.some(p=>p.r[7]==='近似'))Timeline.dot(c,middle,high,2.4,true)}
    hitMark(marks,middle-size,middle+size,Math.min(low,high),Math.max(low,high),{y:Y,series:group.series,group:detail(group)});
 }
 c.globalAlpha=1;
   const rollbacks=mode===-1?null:new Set();
  for(const p of plan.exact){
   const px=x(p.t),y=Y(p),rollback=rollbackDot(r,p);
    if(rollback&&rollbacks){
     const key=`${Math.round(px*2)}\0${Math.round(y*2)}`;
    if(rollbacks.has(key))continue;
    rollbacks.add(key);
   }
   c.strokeStyle=c.fillStyle=color(p);c.lineWidth=1.4;
   if(rollback){
   c.beginPath();c.moveTo(px-4,y-3);c.lineTo(px+4,y-3);c.lineTo(px,y+4);c.closePath();c.fill();
  }else if(discrete)c.fillRect(px-1.6,y-4,3.2,8);
  else Timeline.dot(c,px,y,event?3.7:2.6,r.kind==='bucket'&&p.r[7]==='近似');
   hitMark(marks,px,px,y,y,{record:p,series:series(p),rx:event?8:6});
  }
  if(r.plot)paintCollisions(c,marks,start);
 return plan.bins.length>0;
}
function paintSpeedBar(c,p,l,h,zero,Y){
 const y=Y(p),bottom=p.v===0?zero+2:zero;
 c.fillStyle=plotColor(p.c);c.fillRect(l,y,h-l,bottom-y);
 return [l,h,y,bottom];
}
function paintSpeedIntervals(c,r,plan,time,x,Y,marks){
 const zero=Y({v:0}),exact=[];
 c.globalAlpha=.82;
 for(const {p,start,end} of plan.spans){
  const bar=paintSpeedBar(c,p,x(start),x(end),zero,Y);
  hitMark(exact,...bar,{record:p,series:p,rx:0,ry:.01,endOpen:end===p.end});
 }
 c.globalAlpha=1;
 // On overlaps, the topmost painted interval is picked first; clicks can cycle.
 for(let i=exact.length-1;i>=0;i--)marks.push(exact[i]);
 let previousLow;
 for(const group of plan.bins){
  const [a,b]=Timeline.binBounds(time,group),left=x(a),right=x(b);
  const bounds=p=>{
   const l=x(Math.max(a,p.t)),h=x(Math.min(b,p.end)),mid=(l+h)/2;
   return h-l>=1?[l,h]:[Math.max(left,mid-.5),Math.min(right,mid+.5)];
  };
  const {low,high}=group,detail=groupExtent(r,time,group),[peakStart,peakEnd]=bounds(high);
  const peak=paintSpeedBar(c,high,peakStart,peakEnd,zero,Y);
  if(low.v<high.v){
   const [l,h]=bounds(low),y=Y(low),bottom=low.v===0?zero+2:Math.min(y+1,zero);
   c.fillStyle=low.v===0?plotColor(low.c):dark?'#f1f5ff':'#101728';
   c.fillRect(l,y,h-l,bottom-y);
   // A lower endpoint spanning consecutive bins is one continuous hit target.
   if(previousLow?.record===low&&previousLow.x2===l)previousLow.x2=h;
   else{
    hitMark(marks,l,h,y,bottom,{record:low,series:low,rx:0,ry:.01,endOpen:true});
    previousLow=marks.at(-1);
   }
  }
  hitMark(marks,...peak,{record:high,group:detail,y:Y,series:high,rx:0,ry:.01,endOpen:true});
 }
}
function paintIntervals(c,r,list,time,x,w,Y,marks){
 const state=r.kind==='state',energy=r.kind==='amount';
  const plan=Timeline.intervals(list,time,w,p=>state?p.v:'',false,exactOverlapLimit);
 if(r.kind==='bar'){
  paintSpeedIntervals(c,r,plan,time,x,Y,marks);
  return plan.bins.length>0;
 }
 for(const {p,start,end} of plan.spans){
  const y=Y(p),l=x(start),h=x(end);c.strokeStyle=c.fillStyle=plotColor(p.c);c.lineWidth=state?8:energy?1:2;
  if(energy){
   c.globalAlpha=.6;Timeline.stroke(c,l,y,h,y);
   if(start<=p.t)Timeline.stroke(c,l,y-3,l,y+3);
   if(end>=p.end)Timeline.stroke(c,h,y-3,h,y+3);
   // The line encodes time support, and a fixed-size diamond marks the total.
   const middle=(p.t+p.end)/2;if(middle>=start&&middle<end){const mid=x(middle);c.globalAlpha=1;c.beginPath();c.moveTo(mid,y-4);c.lineTo(mid+4,y);c.lineTo(mid,y+4);c.lineTo(mid-4,y);c.closePath();c.fill()}
  }else Timeline.stroke(c,l,y,h,y);
  c.globalAlpha=1;hitMark(marks,l,h,y,y,{record:p,rx:2,ry:state?7:12});
 }
 for(const group of plan.bins){
  const [a,b]=Timeline.binBounds(time,group),l=x(a),h=x(b),middle=(l+h)/2,low=Y(group.low),high=Y(group.high),size=Math.min(3,Math.max(1,(h-l)*.3));
   c.strokeStyle=c.fillStyle=plotColor(group.low.c);c.globalAlpha=state?.36+.64*group.covered/(b-a):Timeline.countAlpha(group.count);c.lineWidth=1.5;
  if(state)c.fillRect(l,low-4,h-l,8);
  else Timeline.binRange(c,middle,low,high,size);
   hitMark(marks,state?l:middle-size,state?h:middle+size,Math.min(low,high),Math.max(low,high),{y:Y,series:group.series,group:groupExtent(r,time,group)});
 }
 c.globalAlpha=1;
 return plan.bins.length>0;
}
function historyBlocks(list,time){
 const blocks=[];let block;
 for(const p of list){
  const start=Math.max(time.a,p.t),end=Math.min(time.b,p.end),fractions=nrWindow(p.r).fractions;
  if(start>=end||!fractions)continue;
  if(!block||start>=block.end){
   block={end,windows:[],overlaps:[]};blocks.push(block);
  }else{
   const overlapEnd=Math.min(block.end,end),previous=block.overlaps.at(-1);
   if(previous&&previous.end>=start)previous.end=Math.max(previous.end,overlapEnd);
   else block.overlaps.push({start,end:overlapEnd});
   block.end=Math.max(block.end,end);
  }
  block.windows.push({p,start,end,fractions,row:0});
 }
 return blocks;
}
function historyRows(windows){
 if(windows.length===1)return 1;
 // Keep each window in one row for its full width. Only reuse rows once their window has ended.
 const byEnd=windows.slice().sort((a,b)=>a.end-b.end),free=[];
 let rows=0,finished=0;
 for(const win of windows){
  while(byEnd[finished]?.end<=win.start)free.push(byEnd[finished++].row);
  win.row=free.pop()??rows++;
 }
 return rows;
}
function paintHistory(c,list,time,x,w,top,height,label,marks){
 c.fillStyle=plotGrid();
 for(const pc of [0,25,50,75,100]){
  const y=top+height*(1-pc/100);c.fillRect(0,Math.round(y),w,1);label(pc+'%',y);
 }
 let dense=false;
 for(const {windows,overlaps} of historyBlocks(list,time)){
  const rows=historyRows(windows),gap=rows>1?Math.min(1,height/(2*rows)):0,rowHeight=(height-gap*(rows-1))/rows;
  for(const {p,start,end,fractions,row} of windows){
   const left=x(start),right=x(end),width=right-left,y=top+row*(rowHeight+gap),bottom=y+rowHeight;
   let base=bottom;
   for(const [j,fraction] of fractions.entries())if(fraction>0){
    const bar=fraction*rowHeight;c.fillStyle=rsColors[j];c.fillRect(left,base-bar,width,bar);base-=bar;
   }
   hitMark(marks,left,right,y,bottom,{record:p,series:p,rx:0,ry:rowHeight<1?.5:0,endOpen:end===p.end});
   if(width<1){
    // The separate locator is clickable; the stack itself keeps its exact time width.
    const middle=(left+right)/2,markerY=top+height;
    c.fillStyle=plotInk();c.fillRect(middle-1,markerY,2,2);
    hitMark(marks,middle-1,middle+1,markerY,markerY+2,{record:p,series:p,rx:2,ry:0,locator:true});
    dense=true;
   }
  }
  for(const {start,end} of overlaps){
   const left=x(start),right=x(end),width=Math.max(2,right-left);
   c.fillStyle=plotInk();c.fillRect((left+right-width)/2,top-2,width,2);
  }
  dense=dense||rows>1;
 }
 return dense;
}
function timeNote(r,p,t){if(r.kind=='bucket')return dataTime(r.src,p.r)+' · '+pointNote(p,t);if(p.t==p.end)return pointNote(p,t);return `起点 ${pointNote(p,t)} · ${fmt((p.end-p.t)/1000)} s`}
function metricReadout(r,p){
 if(r.key==='histnr'){
  const {strong,reason}=nrWindow(p.r);
   return strong==null?reason:'≥ −90 dBm · '+strong.toFixed(1)+'%';
 }
 if(p.v!=null)return readout(r,p);
 const field=flowColumns[r.key];
 return r.src==='flow'&&field!=null&&p.r[field]!=null?'无效':'—';
}
function binRows(r){const {fractions}=nrWindow(r);return `<div class="binValues"><small>${nrModeLabels[nrMode]} · 原窗 ${fmt(r[2]/1000)} 秒</small>${rsLabels.map((label,i)=>`<div><i style="background:${rsColors[i]}"></i>${esc(label)} dBm <b>${fractions?(fractions[i]*100).toFixed(1)+'%':'—'}</b></div>`).join('')}</div>`}
function sourceLabel(r,p){
  const {sub,rat}=sourceHint(r.source,p.r);
   return [D[r.src][0],r.src==='counter'?counterInterface:null,r.src==='counter'&&p.r[5]!=null?'数据库 '+p.r[5]:null,sub==null?'':'SIM '+sub,rat].filter(Boolean).join(' · ');
}
const statePlans=new WeakMap(),stateMarks=new WeakMap();
const stateScope=(r,p)=>({...sourceHint(r.source,p.r),state:true});
function statePlan(r){
 const timeline=stateTimelines[r.key];
 if(!timeline)return null;
 if(!statePlans.has(timeline)){
  const byRecord=new Map();
  const lanes=timeline.lanes.map(lane=>sourceRecords([
   ...lane.points.map(point=>{
    const {p}=point,evidence={lane,point};
    byRecord.set(p,byRecord.has(p)?null:evidence);
    return {t:p.t,end:p.t,evidence,scope:stateScope(r,p)};
   }),
   ...lane.spans.map(span=>({t:span.start,end:span.end,evidence:{lane,span},scope:stateScope(r,span.from)}))
  ]));
  statePlans.set(timeline,{lanes,byRecord});
 }
 return statePlans.get(timeline);
}
const stateRecord=evidence=>evidence.point?.p??evidence.span.from;
const sameState=(a,b)=>a?.lane===b?.lane&&a?.point===b?.point&&a?.span===b?.span;
const stateHit=mark=>mark?.stateLane?{lane:mark.stateLane,point:mark.statePoint,span:mark.stateSpan}:null;
function stateMark(marks,evidence){
 if(!stateMarks.has(marks))stateMarks.set(marks,new Map(marks.map(mark=>[mark.statePoint??mark.stateSpan,mark])));
 return stateMarks.get(marks).get(evidence.point??evidence.span);
}
const stateValue=({lane,point,span})=>{
 const {label,value}=point??span;
 return `${label??(typeof value==='number'?fmt(value):value)}${lane.unit?' '+lane.unit:''}`;
};
const stateOrigins={changes:'CommCenter · sig',registration:'Powerlog',so:'DATA.QMIDriver'};
const stateSourceLabel=(r,evidence,p)=>{
 const lane=evidence.lane.label.split(' · '),source=sourceLabel(r,p).split(' · ');
 return [...new Set([...lane,...source]),p.r[D[r.src][1].indexOf('来源')]??stateOrigins[r.src]].filter(Boolean).join(' · ');
};
function statePointText(r,evidence){
 const original=metricReadout(r,evidence.point.p);
 const kind=evidence.point.transition?'变化通知':'独立通知';
 return `${kind}${original!=='—'&&original!==stateValue(evidence)?` · 原始：${original}`:''} · 仅此时刻`;
}
const stateSpanType=span=>span.explicit?'日志明确时长':'两次通知间隔';
const stateSpanText=span=>`${stateSpanType(span)} · ${fmt(span.end-span.start)} ms`;
function stateEndpoints(span){
  return `<div class="stateEndpoints">${span.from?'<button class="link" data-state-endpoint="start" onclick="view.openStateEndpoint(\'start\')">开始原始记录</button>':''}${span.to?'<button class="link" data-state-endpoint="end" onclick="view.openStateEndpoint(\'end\')">结束原始记录</button>':''}</div>`;
}
const snapshotCaveat='两端观测一致，不代表连续驻留';
const snapshotTrack=r=>!!snapshotTimelines[r.key];
const inSnapshot=(t,span)=>span.start<t&&t<span.end;
const snapshotValue=(r,span)=>span.label??(typeof span.value==='number'?`${fmt(span.value)}${r.unit?' '+r.unit:''}`:span.value);
const snapshotIdentity=span=>`${span.sim==null?'SIM 未标':'SIM '+span.sim} · ${span.rat??'制式未标'}`;
function snapshotClock(t){
 const ms=Math.floor(t),fraction=Math.round((t-ms)*1000);
 return clock(ms+Number(fraction===1000))+(fraction>0&&fraction<1000?String(fraction).padStart(3,'0').replace(/0+$/,''):'');
}
const snapshotBounds=span=>`${snapshotClock(span.start)} 至 ${snapshotClock(span.end)}`;
const snapshotCount=span=>`间隔 ${fmt(span.end-span.start)} ms · ${fmt(span.count)} 条观测${span.runCount>span.count?` · 同值快照 ${fmt(span.runCount)} 条`:''}`;
function snapshotEndpoints(){
 return `<div class="stateEndpoints"><button type="button" class="link" data-snapshot-endpoint="start" onclick="view.openSnapshotEndpoint('start')">开始原始记录</button><button type="button" class="link" data-snapshot-endpoint="end" onclick="view.openSnapshotEndpoint('end')">结束原始记录</button></div>`;
}
function stateReadings(plan,t,scope,selected){
 if(!plan)return [];
 const readings=selected?[selected]:[];
 for(const {points,intervals,maxEnds} of plan.lanes){
  const start=readings.length;
  for(let i=lowerTime(points,t);points[i]?.t===t;i++){
   const {evidence,scope:identity}=points[i];
   if(evidence.lane!==selected?.lane&&compatibleSource(identity,scope))readings.push(evidence);
  }
  if(readings.length!==start)continue;
  const first=lowerTime(intervals,t);
  for(let i=first-1;i>=0&&maxEnds[i]>t;i--){
   const {end,evidence,scope:identity}=intervals[i];
   if(end>t&&evidence.lane!==selected?.lane&&compatibleSource(identity,scope))readings.push(evidence);
  }
  for(let i=first;intervals[i]?.t===t;i++){
   const {evidence,scope:identity}=intervals[i];
   if(evidence.lane!==selected?.lane&&compatibleSource(identity,scope))readings.push(evidence);
  }
 }
 return readings;
}
class Chart{
 constructor(){let s=current();this.el=$('chart');this.rows=[];this.grouped=[];this.el.classList.toggle('noPanel',!s.pane);this.el.classList.remove('tight');this.updateDomain();
  let blocks=app().groups.map((g,i)=>{let a=keysFor(g).filter(k=>s.keys.includes(k)).map(k=>({...tracks[k]}));if(!a.length)return '';this.rows.push(...a);this.grouped.push([g[0],a]);return titleGroup(g,i)+a.map(traceLane).join('')}).join('');
   this.el.classList.toggle('singleTrack',this.rows.length===1);
   this.el.innerHTML=rangeTools()+`<div class="work"><div class="plots">${blocks}<div class="cursor" hidden></div><div class="brush" hidden></div></div><div class="inspector" id="readoutPanel"><div class="insHeader"><div class="insHead"><b>同步读数</b><button class="link" id="unlock" onclick="view.release()">解锁</button></div><div class="stampBig" id="readClock"></div></div><div class="readoutScroll" role="region" aria-label="同步读数列表"><div class="readoutBody"><div id="selectedItem"></div><div class="insList">${this.grouped.map(([n,a])=>`<div class="insTitle">${n}</div>${a.map(r=>`<button data-key="${r.key}"><span>${r.name}</span><b></b><em></em></button>`).join('')}`).join('')}</div></div></div></div></div>`;
   if(route=='diagnostics')$('moments').hidden=true;this.root=this.el.querySelector('.plots');this.work=this.root.parentElement;this.rail=this.el.querySelector('.rail');this.ticks=this.el.querySelector('.ticks');this.line=this.root.querySelector('.cursor');this.brush=this.root.querySelector('.brush');this.nav=new Overview(this);this.nav.el.insertAdjacentHTML('beforeend','<div class="scopeTotals" id="scopeTotals"></div>');
    if(this.rows.some(r=>stateTimelines[r.key]?.lanes.length))this.el.insertAdjacentHTML('beforeend',`<p class="footNote stateLegend"><b>状态图例</b><span><i class="solid"></i>明确起止</span><span><i class="inferred"></i>相邻通知之间</span><span><i class="step"></i>离散数值</span><span><i class="diamond"></i>状态变化</span><span><i class="snapshot"></i>快照</span><span><i class="instant"></i>瞬时事件</span></p>`);
    if(this.rows.some(r=>snapshotTimelines[r.key]?.spans.length))this.el.insertAdjacentHTML('beforeend',`<p class="footNote snapshotLegend"><span>▪ 快照</span><i aria-hidden="true"></i><span>${snapshotCaveat}</span></p>`);
    const symbols=[this.rows.some(r=>r.key==='counter'||r.key==='out')?'▲ 计数回退':'',this.rows.some(r=>r.kind==='amount')?'◆ 区间总量':''].filter(Boolean);
    if(symbols.length)this.el.insertAdjacentHTML('beforeend',`<p class="footNote">${symbols.join(' · ')}</p>`);
   this.snapshotPopup=document.createElement('div');this.snapshotPopup.className='snapshotPopup';this.snapshotPopup.hidden=true;this.snapshotPopup.setAttribute('role','group');this.snapshotPopup.setAttribute('aria-label','两端一致的快照');this.rail.append(this.snapshotPopup);
   for(let r of this.rows){let el=$('lane-'+r.key),p=el.querySelector('.plot'),out=el.querySelector('.laneOpen'),ib=this.el.querySelector(`[data-key="${r.key}"]`);Object.assign(r,{el,cv:el.querySelector('canvas'),plot:p,out,ib,b:ib.querySelector('b'),note:ib.querySelector('em'),lab:out.querySelector('strong'),hit:el.querySelector('.hit')});
   p.onpointerdown=e=>{if(!e.target.closest('[data-help]'))this.down(r,e)};p.onpointermove=e=>this.move(r,e);p.onpointerup=e=>this.up(r,e);p.onpointercancel=()=>{this.drag=null;this.brush.hidden=true;this.root.classList.remove('dragging')};p.ondblclick=e=>{if(!e.target.closest('[data-help]'))this.reset()};
   p.addEventListener('wheel',e=>{if(e.ctrlKey)return;e.preventDefault();this.wheel(e,this.pos(r,e)/this.px,null,r)},{passive:false});
   p.onkeydown=e=>this.key(r,e);
   if(snapshotTimelines[r.key]?.spans.length)p.setAttribute('aria-label',p.getAttribute('aria-label')+'，Shift 加左右键查看两端一致的区间');
  ib.onclick=out.onclick=()=>this.open(r);el.querySelector('.laneName').onclick=e=>{if(!e.target.closest('.hint'))this.open(r)};
 }
   if(route==='diagnostics')this.rail.querySelector('.title .flex').insertAdjacentHTML('afterbegin',nrSelector());
   if($('binMode'))$('binMode').onchange=e=>changeNrMode(e.target.value,this);
   const pointGroup=$('pointGroup');
   pointGroup.value=String(pointGroupMs);
   pointGroup.onchange=()=>{pointGroupMs=Number(pointGroup.value);this.draw()};
  this.ticks.addEventListener('wheel',e=>{if(e.ctrlKey)return;e.preventDefault();this.wheel(e,clamp((e.clientX-this.ticks.getBoundingClientRect().left)/this.px,0,1))},{passive:false});
   this.setupReadout();
   this.apply(s.range);this.ro=new ResizeObserver(()=>this.redraw());this.ro.observe(this.rail);this.ro.observe(this.root);this.ro.observe(this.nav.box);this.ro.observe($('metrics'));
  }
    setupReadout(){
     const panel=this.inspector=this.el.querySelector('.inspector');
     this.readoutScroll=panel.querySelector('.readoutScroll');
     this.readoutBody=panel.querySelector('.readoutBody');
     this.readoutSelection=panel.querySelector('#selectedItem');
     panel.querySelector('.insHeader').insertAdjacentHTML('afterend','<div class="readoutCurrent" hidden><button type="button" class="link"><span></span><b></b></button></div>');
     this.readoutCurrent=panel.querySelector('.readoutCurrent');
     this.readoutShortcut=this.readoutCurrent.firstElementChild;
     this.readoutShortcut.onclick=()=>{
      const detail=this.readoutSelection.querySelector('.readoutDetails');
      if(!detail)return;
      this.readoutBrowsing=true;
      this.alignReadout=false;
      detail.focus({preventScroll:true});
      this.revealReadout(this.readoutSelection);
      this.revealReadout(detail);
     };
     this.readoutOffsets=current().readoutOffsets??=[0,0];
     this.alignReadout=true;
     $('panelBtn').insertAdjacentHTML('afterend',`<button type="button" class="plain" id="readoutMode" aria-controls="readoutPanel">${current().readoutAll?'跟随当前':'全部读数'}</button>`);
     const mode=$('readoutMode');
     mode.onclick=()=>{
      const s=current();s.readoutAll=!s.readoutAll;
      mode.textContent=s.readoutAll?'跟随当前':'全部读数';
      if(!s.readoutAll){this.readoutBrowsing=false;this.alignReadout=true}
      this.updateReadout();
     };
    this.readoutEvents=new AbortController();
    this.queueReadout=()=>{
     if(this.readoutFrame)return;
     this.readoutFrame=requestAnimationFrame(()=>{this.readoutFrame=null;this.updateReadout()});
    };
     const options={passive:true,signal:this.readoutEvents.signal};
     const scroll=this.readoutScroll;
     const scrolling=()=>panel.classList.contains('scrollReadout');
     const browseReadout=()=>{this.readoutBrowsing=true;this.alignReadout=false};
     scroll.addEventListener('scroll',()=>{
      if(scrolling()&&scroll.clientHeight)this.readoutOffsets[this.readoutMode]=scroll.scrollTop;
     },options);
     scroll.addEventListener('wheel',e=>{
      if(!scrolling()||!e.cancelable||e.ctrlKey||Math.abs(e.deltaX)>Math.abs(e.deltaY)||!e.deltaY)return;
      const remaining=e.deltaY<0?scroll.scrollTop:scroll.scrollHeight-scroll.clientHeight-scroll.scrollTop;
      if(remaining>1){browseReadout();return}
      // Some browsers latch successive wheel events to the inner scroller even
      // at its boundary. Only hand off once the current direction is exhausted.
      e.preventDefault();
      const unit=e.deltaMode===1?16:e.deltaMode===2?innerHeight:1;
      window.scrollBy({top:e.deltaY*unit,behavior:'instant'});
     },{passive:false,signal:options.signal});
     scroll.addEventListener('keydown',e=>{
      if(!scrolling()||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;
      if(['Home','End','ArrowUp','ArrowDown','PageUp','PageDown',' '].includes(e.key))browseReadout();
      if(e.key==='Enter'&&e.target.matches('button')){
       e.preventDefault();
       if(!e.repeat)e.target.click();
       return;
      }
      if(!['Home','End'].includes(e.key))return;
      e.preventDefault();
      scroll.scrollTop=e.key==='Home'?0:scroll.scrollHeight;
     },{signal:options.signal});
     scroll.addEventListener('pointerdown',browseReadout,options);
     scroll.addEventListener('touchmove',browseReadout,options);
     const pointer=e=>{
      if(e.pointerType==='touch')return;
      const lane=e.target.closest('.lane');
      if(this.readoutLane===lane)return;
      this.readoutLane=lane;
      this.queueReadout();
     };
     let pageY=scrollY;
     addEventListener('scroll',()=>{
      if(pageY===scrollY)return;
      pageY=scrollY;
      this.readoutBrowsing=false;
      this.alignReadout=true;
      this.queueReadout();
     },options);
     addEventListener('resize',this.queueReadout,options);
     for(const type of ['scroll','resize']){
      window.visualViewport?.addEventListener(type,this.queueReadout,options);
     }
     document.addEventListener('fullscreenchange',this.queueReadout,options);
     this.root.addEventListener('pointerover',pointer,options);
     this.root.addEventListener('pointermove',pointer,options);
     this.root.addEventListener('pointerleave',()=>{this.readoutLane=null;this.queueReadout()},options);
     scroll.addEventListener('click',e=>{
      const trigger=e.target.closest('button');
      if(!trigger)return;
      this.readoutTrigger=trigger;
      setTimeout(()=>{if(this.readoutTrigger===trigger&&!dlg.open)this.readoutTrigger=null});
     },{...options,capture:true});
     dlg.addEventListener('close',()=>{
      const trigger=this.readoutTrigger;
      this.readoutTrigger=null;
      if(!trigger)return;
      // Record navigation can replace the button that opened the dialog.
      const active=document.activeElement;
      if(active!==document.body&&active!==trigger&&!dlg.contains(active))return;
      const action=trigger.getAttribute('onclick');
      const replacement=trigger.isConnected?trigger:[...this.readoutSelection.querySelectorAll('button')]
       .find(button=>button.getAttribute('onclick')===action)??$('panelBtn');
      if(!replacement.checkVisibility({visibilityProperty:true}))return;
      replacement.focus({preventScroll:true});
      this.revealReadout(replacement);
     },options);
    }
    updateReadout(){
     const panel=this.inspector,scroll=this.readoutScroll,body=this.readoutBody;
     const all=!!current().readoutAll,mode=Number(all);
      const follow=!this.el.classList.contains('noPanel')&&matchMedia('(width > 735px)').matches&&this.rows.length>0;
     const wasScrolling=panel.classList.contains('scrollReadout');
     const previousOffset=wasScrolling&&scroll.clientHeight&&this.readoutMode===mode?scroll.scrollTop:this.readoutOffsets[mode];
     this.readoutMode=mode;
     panel.classList.toggle('followReadout',follow);
     panel.classList.remove('briefReadout','tightReadout');
      if(!follow){
       panel.classList.remove('scrollReadout');
       scroll.removeAttribute('tabindex');
       return;
     }

     const viewport=window.visualViewport,viewTop=viewport?.offsetTop??0,viewBottom=viewTop+(viewport?.height??innerHeight);
     const rail=this.rail.getBoundingClientRect(),header=$('head').parentElement.getBoundingClientRect();
       const plots=this.root.getBoundingClientRect(),stickyTop=Math.max(viewTop,rail.bottom,header.bottom+rail.height);
     const height=el=>el.getBoundingClientRect().height;
     const chrome=()=>height(panel)-height(scroll);
      // When the toolbar has scrolled over the plots, the sticky card must
      // fit the space remaining inside its grid row as well as the viewport.
      const viewEnd=viewBottom-4;
      const start=plots.top<viewEnd?Math.max(stickyTop,plots.top):stickyTop;
      const bottom=plots.top<stickyTop?Math.min(viewEnd,this.rows.length===1?this.work.getBoundingClientRect().bottom:plots.bottom):viewEnd;
     let gap=10;
     const available=()=>bottom-start-gap;
     // Measure intrinsic height at the no-scrollbar width without unmounting
     // the scrollport. Keep the prior offset even if the measurement clamps it.
     if(wasScrolling)body.style.inlineSize=`${scroll.offsetWidth}px`;
     const headerHeight=()=>chrome()-height(this.readoutCurrent);
     const naturalHeight=()=>headerHeight()+height(body);
     const fits=()=>naturalHeight()<=available()+1;
     if(!fits())panel.classList.add('briefReadout');
     if(!fits())panel.classList.add('tightReadout');
     if(available()<headerHeight()+28)gap=2;
     const needsScroll=!fits();
     const selected=this.target?.key??this.gapKey;
     const selectedRow=selected&&this.rows.find(r=>r.key===selected);
     const hovered=!this.lock&&this.rows.find(r=>r.el===this.readoutLane);
     const pinned=needsScroll&&(hovered||selectedRow);
     this.readoutCurrent.hidden=!pinned;
     if(pinned){
      const details=selectedRow===pinned&&this.readoutSelection.querySelector('.readoutDetails');
      const label=this.readoutShortcut.firstElementChild,value=this.readoutShortcut.lastElementChild;
      if(label.textContent!==pinned.name)label.textContent=pinned.name;
      const reading=(selectedRow===pinned&&this.readoutSelection.querySelector('strong')?.textContent)||pinned.b.textContent;
      if(value.textContent!==reading)value.textContent=reading;
      if(value.title!==reading)value.title=reading;
      this.readoutShortcut.disabled=!details;
      const name=`${pinned.name}：${reading}${details?'，定位读数详情':''}`;
      if(this.readoutShortcut.getAttribute('aria-label')!==name)this.readoutShortcut.setAttribute('aria-label',name);
     }
     body.style.removeProperty('inline-size');
     panel.classList.toggle('scrollReadout',needsScroll);
     // Keep a positive scrollport while the sticky card leaves with the charts.
     const scrollHeight=Math.max(24,available()-chrome());
     const setLength=(element,name,length)=>{
      const value=`${length}px`;
      if(element.style.getPropertyValue(name)!==value)element.style.setProperty(name,value);
     };
     setLength(panel,'--readout-top',stickyTop+gap);
     setLength(panel,'--readout-gap',gap);
     if(needsScroll)setLength(scroll,'--readout-height',scrollHeight);
      const overflows=needsScroll&&scroll.scrollHeight-scroll.clientHeight>1;
      panel.classList.toggle('scrollReadout',overflows);
     if(overflows){
      if(scroll.tabIndex!==0)scroll.tabIndex=0;
      if(scroll.scrollTop!==previousOffset)scroll.scrollTop=previousOffset;
      if(!all&&!dlg.open){
       const top=Math.max(viewTop,rail.bottom,header.bottom,plots.top);
       if(this.alignReadout){
        this.alignReadoutToPlots(top,viewBottom,selectedRow,hovered);
       }else if(!this.readoutBrowsing&&selectedRow&&selected!==this.readoutContextKey){
        this.revealReadout(this.readoutSelection);
       }
      }
     }else scroll.removeAttribute('tabindex');
     this.alignReadout=false;
     this.readoutContextKey=selected;
    }
    alignReadoutToPlots(top,bottom,selected,hovered){
     const scroll=this.readoutScroll,active=document.activeElement;
     if(active!==scroll&&scroll.contains(active)&&active.matches(':focus-visible')){
      this.revealReadout(active);
      return;
     }
     const visible=row=>{
      if(!row)return false;
      const rect=row.el.getBoundingClientRect();
      return rect.bottom>top&&rect.top<bottom;
     };
     const last=this.rows.at(-1);
     if(visible(last)&&last.el.getBoundingClientRect().bottom<=bottom){
      scroll.scrollTop=scroll.scrollHeight;
      return;
     }
     const current=visible(selected)?selected:visible(hovered)?hovered:null;
     if(current){
      // Prefer the selected track itself when it shares the page viewport;
      // the pinned shortcut keeps its details reachable from the aligned list.
      this.revealReadout(current.ib);
      return;
     }

     // The plots are vertically ordered. Find the first track below the rail
     // without measuring every track or touching any readout row's layout.
     let lo=0,hi=this.rows.length;
     while(lo<hi){
      const mid=(lo+hi)>>>1;
      if(this.rows[mid].el.getBoundingClientRect().bottom<=top)lo=mid+1;
      else hi=mid;
     }
     const first=this.rows[lo],next=this.rows[lo+1];
     if(!visible(first))return;
     if(lo===0&&first.el.getBoundingClientRect().top>=top){scroll.scrollTop=0;return}
     const row=visible(next)&&first.el.getBoundingClientRect().top<top&&next.el.getBoundingClientRect().bottom<=bottom?next:first;
     this.revealReadout(row.ib);
    }
    revealReadout(control){
     if(!this.inspector.classList.contains('scrollReadout')||!this.readoutScroll.contains(control))return;
     const bounds=this.readoutScroll.getBoundingClientRect(),box=control.getBoundingClientRect();
     if(box.top<bounds.top)this.readoutScroll.scrollTop+=box.top-bounds.top;
     else if(box.bottom>bounds.bottom)this.readoutScroll.scrollTop+=Math.min(box.bottom-bounds.bottom,box.top-bounds.top);
    }
  updateDomain(){
   const s=current();
   if(s.coverage&&!coverageSource(route,s.coverage))s.coverage=null;
   const domain=overviewExtent(route);
   if(!same(s.domain??null,domain)){
    s.range=transferRange(s.range,s.domain??null,domain);s.domain=domain;s.undo=[];
   }
   this.domain=domain;
     if(s.evidence?.span||s.snapshotSpan){
       if(!domain||!visible(s.t,...domain)||s.snapshotSpan&&!s.keys.includes(s.target?.key))Object.assign(s,{t:null,target:null,evidence:null,gapKey:null,snapshotSpan:null});
     }else if(s.target&&inScope(s.target,domain))s.t=scopeTime(s.target,domain,s.t);
      else if(s.target||!domain||!visible(s.t,...domain))Object.assign(s,{t:null,target:null,evidence:null,gapKey:null,snapshotSpan:null});
      this.t=s.t;this.target=s.target;this.evidence=s.evidence??null;this.gapKey=s.gapKey??null;this.snapshotSpan=s.snapshotSpan??null;this.lock=s.t!=null;
  }
  refreshDomain(range){
   this.nav.hide();this.nav.drag=this.drag=null;this.lastWheel=null;this.wheelAt=null;
   this.brush.hidden=true;this.root.classList.remove('dragging');
   this.updateDomain();this.commit(range??current().range);
   if($('inRange').checked)filterRows();
  }
  dispose(){this.ro.disconnect();this.readoutEvents.abort();cancelAnimationFrame(this.readoutFrame);cancelAnimationFrame(this.frame);clearTimeout(this.timer)}
  redraw(){this.nav.draw();this.draw();statsSize()}
  remember(prev){if(!prev)return;let h=current().undo;if(!same(h.at(-1),prev))h.push(prev.slice());if(h.length>60)h.shift()}
  set(range){this.lastWheel=null;return this.commit(range,current().range)}
  commit(range,prev=null){
   cancelAnimationFrame(this.frame);this.queued=null;
   const next=intersectRange(range,this.domain);
   if(!next&&this.domain)return false;
   if(prev&&!same(prev,next))this.remember(prev);
   this.apply(next);this.finish();return true;
  }
  reset(){this.release();this.set(startRange())}
  back(){this.lastWheel=null;let prev=current().undo.pop();if(prev)this.commit(prev)}
  schedule(range){const next=intersectRange(range,this.domain);if(!next)return;this.queued=next;if(this.frame)cancelAnimationFrame(this.frame);this.frame=requestAnimationFrame(()=>{this.frame=null;if(this.queued){this.apply(this.queued);this.queued=null}})}
   finish(immediate=false){
    clearTimeout(this.timer);
    const refresh=()=>{renderStats();eventJump();if($('inRange').checked)filterRows()};
    if(immediate)refresh();else this.timer=setTimeout(refresh,80);
   }
   apply(range){
    const [a,b]=intersectRange(range,this.domain)??[null,null];
      this.a=a;this.b=b;this.w=b-a;current().range=a==null?null:[a,b];if(!this.lock){this.t=null;this.target=null;this.evidence=null;this.gapKey=null;this.snapshotSpan=null}
    let label='没有可选时段';
    if(a!=null){const short=clock(a).slice(0,5)===clock(b).slice(0,5),fine=this.w<10000;label=a===b?clock(a):(fine?clock(a):dateShort(a))+' – '+(fine?stampShort(b):short?hms(b):dateShort(b));}
    $('bounds').innerHTML=label+ic('chev',13);$('bounds').disabled=a==null;
    const coverage=coverageSource(route,current().coverage),status=$('coverageStatus');
    status.hidden=!coverage;
    if(coverage){const message=`当前数据覆盖：${coverage.track.name}`;if(status.firstElementChild.textContent!==message)status.firstElementChild.textContent=message}
    $('span').textContent=a==null?'':spanText(this.w);$('back').disabled=!current().undo.length;this.draw();this.nav.draw();
  }
   wheel(e,f,masterTime,r){
   if(!this.domain||!this.px)return;
   const [a,b]=this.queued||current().range,w=b-a;
   const delta=clamp((Math.abs(e.deltaX)>Math.abs(e.deltaY)?e.deltaX:e.deltaY)*(e.deltaMode==1?16:e.deltaMode==2?250:1),-250,250);
   const t=masterTime??(a+w*f),scaled=w*Math.exp(delta*.00245);
   const size=clamp(delta>0?Math.ceil(scaled):Math.round(scaled),minZoom(this.domain),this.domain[1]-this.domain[0]);
   const next=constrain(t+(0.5-f)*size,size,this.domain);
   if(same(next,[a,b]))return;
   const now=performance.now();if(!this.lastWheel||now-this.lastWheel>390)this.remember([a,b]);this.lastWheel=now;
    this.schedule(next);
    if(!this.lock)this.wheelAt={t:Math.round(t),r,x:f*this.px,y:r&&e.clientY-r.plot.getBoundingClientRect().top};
    this.finish();
  }
 zoom(scale){let t=this.t??((this.a+this.b)/2);this.set(constrain(t,this.w*scale))}
  x(t){return this.w?(t-this.a)/this.w*this.px:this.px/2}
  from(x){return x<=0?this.a:x>=this.px?this.b:clamp(Math.round(this.a+this.w*x/this.px),this.a,this.b)}
  pos(r,e){return clamp(e.clientX-r.plot.getBoundingClientRect().left,0,this.px)}
 draw(){this.px=this.ticks.getBoundingClientRect().width;if(!this.px)return;let cuts=ticksFor(this.a,this.b,this.px);this.cuts=cuts.map(z=>z.t);this.ticks.innerHTML=cuts.map(({text,f})=>`<span style="left:${f*100}%">${text}</span>`).join('')+'<i id="timeTag" hidden></i>';
    const slices=new Map();
     for(let r of this.rows){
      this.paint(r);
      if(!slices.has(r.source))slices.set(r.source,[]);
      slices.get(r.source).push(r.shownRecords);
     }
     this.updatePointGroupStatus();
    this.el.style.setProperty('--sticky',this.rail.offsetHeight+10+'px');
    this.sources??=new Map();
   for(const [source,lists] of slices){
    const previous=this.sourceSlices?.get(source);
    if(previous&&lists.every((list,i)=>list===previous[i]))continue;
    const records=new Map();
    for(const list of lists)for(const p of list)if(!records.has(p.r))records.set(p.r,{...p,...sourceHint(source,p.r)});
    this.sources.set(source,sourceRecords([...records.values()]));
   }
   this.sourceSlices=slices;
    if(this.wheelAt!=null&&!this.lock){
     const {t,r,x,y}=this.wheelAt;this.wheelAt=null;
     if(this.a!=null&&r&&snapshotTrack(r)){
      const {p,t:time,group,evidence,gapKey,snapshotSpan}=this.pointAt(r,x,y);
      this.inspect(time,p,group,evidence,gapKey,snapshotSpan);return;
     }
     this.inspect(visible(t,this.a,this.b)?t:null);return;
    }
     this.inspect(this.t,this.target,null,this.evidence,this.gapKey,this.snapshotSpan)}
     updatePointGroupStatus(){
      const status=$('pointGroupStatus');
      const steps=[...new Set(this.rows.map(r=>r.pointStep).filter(Boolean))].sort((a,b)=>a-b);
      const message=pointGroupMs>0?(steps.length&&pointGroupMs*this.px<2*this.w?'密集':''):
       steps.length===1?displayPeriod(steps[0]):steps.length>1?`${displayPeriod(steps[0])}–${displayPeriod(steps.at(-1))}`:'';
      if(status.textContent!==message)status.textContent=message;
      status.hidden=!message;
     }
    paint(r){
      const {c,w,h}=surface(r.cv),model=stateTimelines[r.key],hasState=!!model?.lanes.length,x=t=>this.x(t),marks=r.marks=[];
      const snapshot=snapshotTrack(r),mode=!hasState&&!snapshot&&r.kind==='pt'?pointGroupMs:0;
      const time=hasState||snapshot||mode===-1?null:mode>0?Timeline.clockGrid(this.a,this.b,mode,zone):Timeline.grid(this.a,this.b,w,zone,r.kind==='event'?17:5);
   const strata=layers[r.key];let grouped=false,empty=false;
   c.fillStyle=plotGrid();for(const t of this.cuts)c.fillRect(Math.round(x(t)),0,1,h);
     r.shownRecords=r.key==='histnr'?nrRangeRecords(this.a,this.b):Timeline.range(r.records,this.a,this.b);
    const list=r.show=r.key==='histnr'?r.shownRecords:r.shownRecords.filter(p=>p.v!=null),labels=[];
    const label=(text,y,kind='')=>labels.push([text,y,kind]);
    if(hasState){
     paintStateTimeline(c,r,model,this.a,this.b,x,w,h,label,marks);empty=!marks.length;
    }else if(r.key==='histnr'){
      grouped=paintHistory(c,list,time,x,w,10,h-20,label,marks);empty=!list.length;
      const centers=new Map(marks.filter(m=>!m.locator).map(m=>[m.record,(m.y1+m.y2)/2]));
      r.y=p=>centers.get(p)??h/2;
    }else{
     const snapshotSpans=visibleSnapshotSpans(snapshotTimelines[r.key],this.a,this.b);
     if(strata?.length){
      const distance=(h-10)/strata.length,levels=new Map();c.fillStyle=plotGrid();
      for(const [i,[key,text]] of strata.entries()){const y=5+(i+.5)*distance;levels.set(key,y);label(text,y);c.fillRect(0,Math.round(y),w,1)}
      r.y=p=>levels.get(categoryKey(r,p));
     }else if(r.kind==='event'||r.kind==='cat'||r.kind==='state'||!list.length&&!snapshotSpans.length)r.y=()=>h/2;
     else{
      let minValue=Infinity,maxValue=-Infinity;
      for(const {v} of list){minValue=Math.min(minValue,v);maxValue=Math.max(maxValue,v)}
      for(const {span:{value}} of snapshotSpans){minValue=Math.min(minValue,value);maxValue=Math.max(maxValue,value)}
      const Y=numericScale(c,w,h,minValue,maxValue,label,{zero:durationKind(r)||r.kind==='bucket'||r.key==='counter'||r.key==='out',integer:r.key==='bars'||r.kind==='hour',fixed:r.key==='bars'||r.unit==='%'?r.range:undefined});r.y=p=>Y(p.v);
      }
      const snapshotMarks=snapshotSpans.length?paintSnapshotSpans(c,r,snapshotSpans,this.a,this.b,x):[];
      if(snapshot)paintSnapshotPoints(c,r,list,x,marks);
      else if(durationKind(r))grouped=paintIntervals(c,r,list,time,x,w,r.y,marks);
     else grouped=paintPoints(c,r,list,time,x,r.y,marks,mode);
     // Draw links below the glyphs, but keep the original marks first for hits.
     for(const mark of snapshotMarks)marks.push(mark);
     empty=!list.length&&!snapshotMarks.length;
   }
    if(empty){c.fillStyle=plotInk();c.textAlign='center';c.textBaseline='middle';c.font='11px Segoe UI, sans-serif';c.fillText(r.key==='histnr'?'当前分组无有效窗口':r.shownRecords.length?'无有效测量':'所选时段无记录',w/2,h/2)}
   const axes=labels.map(([text,y,kind])=>kind?
    `<button type="button" class="tickval ${kind}" data-help="${esc(text)}" style="top:${y}px">${esc(text)}</button>`:
    `<span class="tickval" style="top:${y}px">${esc(text)}</span>`).join('');
    if(r.axes!==axes){
    if(tipTarget?.classList.contains('tickval'))hideTipIn(r.plot);
    r.plot.querySelectorAll('.tickval').forEach(el=>el.remove());
    r.plot.insertAdjacentHTML('beforeend',axes);r.axes=axes;
    }
    r.pointStep=!hasState&&!snapshot&&r.kind==='pt'&&grouped?time.step:0;
    r.plot.dataset.scale=grouped?'grouped':'raw';
  }
    hitTime(r,x){return (statePlan(r)||snapshotTrack(r))&&this.w?this.a+this.w*x/this.px:this.from(x)}
    find(r,x,y){
     const {p,snapshotSpan}=this.pointAt(r,x,y);
     return snapshotSpan?null:p;
    }
     point(r,e,cycle=false){
      return this.pointAt(r,this.pos(r,e),e.clientY-r.plot.getBoundingClientRect().top,cycle);
     }
     pointAt(r,x,y,cycle=false){
      const raw=this.hitTime(r,x),last=this.lastHit;
       const after=cycle&&this.lock&&last?.key===r.key&&(last.marks===r.marks||last.mark?.stateLane||last.mark?.snapshotSpan||last.mark?.inkX!=null)&&Math.hypot(x-this.x(last.raw),y-last.y)<3?last.mark:undefined;
      const hit=Timeline.pick(r.marks,x,y,raw,after),p=hit?.record??null;
      const evidence=stateHit(hit?.mark),snapshotSpan=hit?.mark.snapshotSpan??null;
      if(cycle)this.lastHit={key:r.key,marks:r.marks,raw,y,mark:hit?.mark};
      const gapKey=!p&&(statePlan(r)||snapshotTrack(r))?r.key:null;
      return {p,t:evidence?.span||snapshotSpan||!p?raw:recordTime(p,raw),evidence,gapKey,snapshotSpan,group:hit?.group,collision:hit?.alternatives>1};
   }
  down(r,e){if(e.button!==0||!this.domain)return;r.plot.setPointerCapture(e.pointerId);this.drag={x:this.pos(r,e),id:e.pointerId,range:[this.a,this.b],shift:e.shiftKey}}
  move(r,e){if(!this.domain)return;let x=this.pos(r,e),d=this.drag;if(d){if(Math.abs(x-d.x)<5&&!d.moved)return;d.moved=true;let [a,b]=d.range,w=b-a;if(d.shift){this.brush.hidden=false;this.brush.style.left=`calc(var(--a) + ${Math.min(x,d.x)}px)`;this.brush.style.width=Math.abs(x-d.x)+'px';d.next=constrain(a+(x+d.x)*w/(2*this.px),w*Math.abs(x-d.x)/this.px,this.domain)}else{this.root.classList.add('dragging');d.next=fitRange((a+b)/2+(d.x-x)*w/this.px,w,this.domain);this.schedule(d.next)}return}
      if(this.lock)return;let {p,t,group,evidence,gapKey,snapshotSpan}=this.point(r,e);this.inspect(t,p,group,evidence,gapKey,snapshotSpan)}
    up(r,e){
     const d=this.drag;if(!d||d.id!==e.pointerId)return;
     this.drag=null;this.brush.hidden=true;this.root.classList.remove('dragging');
     if(d.moved){this.commit(d.next,d.range);return}
       const {p,t,group,evidence,gapKey,snapshotSpan,collision}=this.point(r,e,true);
       if(!collision&&this.lock&&Math.abs(this.x(t)-this.x(this.t))<3&&this.target===p&&sameState(this.evidence,evidence)&&this.gapKey===gapKey&&this.snapshotSpan===snapshotSpan)this.release();
       else this.pin(t,p,group,evidence,gapKey,snapshotSpan);
     }
     key(r,e){
      if(e.target!==r.plot)return;
      if(e.key==='Enter'){this.open(r);return}
      if(!['ArrowLeft','ArrowRight'].includes(e.key))return;
      const direction=e.key==='ArrowLeft'?-1:1;
      if(e.shiftKey&&snapshotTimelines[r.key]?.spans.length){
       e.preventDefault();this.keySnapshot(r,direction);return;
      }
      const list=r.shownRecords;
      if(!list.length)return;
      e.preventDefault();
      const active=list.indexOf(r.readRecord),i=active>=0?active:lowerTime(list,this.t??this.a);
      const j=clamp(i+(active>=0||direction<0?direction:0),0,list.length-1),q=list[j];
      this.pin(scopeTime(q,current().range),q);
     }
     keySnapshot(r,direction){
      const spans=r.marks.flatMap(mark=>mark.snapshotSpan?[mark.snapshotSpan]:[]);
      if(!spans.length)return;
      const active=r.activeSnapshot;
      const t=this.t??(direction>0?this.a:this.b);
      let i=spans.indexOf(active);
      if(i>=0)i+=direction;
      else if(direction>0)i=spans.findIndex(span=>span.end>t);
      else i=spans.findLastIndex(span=>span.start<t);
      const next=spans[i];
      if(next)this.pin((Math.max(next.start,this.a)+Math.min(next.end,this.b))/2,next.from,null,null,null,next);
     }
     open(r){
      const list=r.shownRecords,t=this.t;
      if(r.activeSnapshot){this.openSnapshot(r,r.activeSnapshot);return}
      if(r.activeState?.span){this.openStateSpan(r,r.activeState);return}
     if(!list.length){if(r.key==='histnr')showEmptyNr();else showEmpty(r);return}
     const p=r.readRecord;
    if(p&&list.includes(p)){browse(r,p,list,null,p.end>p.t&&p.t<=t&&t<p.end?t:null,{evidence:r.activeState});return}
   const candidates=(this.matches?.get(r.source)||[]).map(q=>r.byRow.get(q.r)).filter(Boolean);
   const near=candidates.length?candidates:list,record=closestTo(near,t??(this.a+this.b)/2);
    const notice=candidates.length>1?`${fmt(candidates.length)} 条同等接近的记录。`:t==null?null:`${clock(t)} 无对应记录，显示最近记录。`;
     browse(r,record,list,notice,null,{keepCursor:t!=null&&(!!statePlan(r)||snapshotTrack(r))});
  }
    openSelected(){
      const p=this.target;if(!p)return;
      const r=tracks[p.key];
      if(this.snapshotSpan){this.openSnapshot(r,this.snapshotSpan);return}
      if(this.evidence?.span){this.openStateSpan(r,this.evidence);return}
     const shown=p.key==='histnr'?nrRangeRecords(this.a,this.b):Timeline.range(r.records,this.a,this.b);
    if(!visible(this.t,this.a,this.b)||!shown.includes(p)){focusRecord(p.key,p,{evidence:this.evidence});return}
    browse(r,p,shown,null,this.t,{evidence:this.evidence});
   }
    openStateSpan(r,evidence){
     const {span,lane}=evidence;
     this.pin(this.t,span.from,null,evidence);
     browsing={spanDetail:evidence};dlg.className='detail stateDetail';
     hideTipIn(dlg);
     dlg.innerHTML=`<div class="title"><h3>${esc(r.name)} <small>${esc(stateSourceLabel(r,evidence,span.from))}</small>${hint(r.name,trackHelp(r))}</h3>${button('close','关闭','dlg.close()')}</div><div class="detailHero" data-state-span-detail="${esc(lane.id)}"><strong>${esc(stateValue(evidence))}</strong><span>${clock(span.start)} 至 ${clock(span.end)}</span></div><p class="muted">${stateSpanText(span)}</p>${stateEndpoints(span)}`;
     dlg.scrollTop=0;if(!dlg.open)dlg.showModal();
    }
     openStateEndpoint(which,evidence=dlg.open?browsing?.spanDetail:this.evidence){
     const span=evidence?.span,p=which==='start'?span?.from:span?.to;
     if(!p)return;
     this.pin(this.t,span.from,null,evidence);
     const r=tracks[p.key];
      browse(r,p,r.records,which==='start'?'开始原始记录':'结束原始记录',null,{keepCursor:true});
     }
     openSnapshot(r,span){
      if(!this.pin(this.t,span.from,null,null,null,span))return;
      browsing={snapshotDetail:span};dlg.className='detail stateDetail';
      hideTipIn(dlg);
      dlg.innerHTML=`<div class="title"><h3>${esc(r.name)} <small>${esc(snapshotIdentity(span))}</small></h3>${button('close','关闭','dlg.close()')}</div><div class="detailHero" data-snapshot-detail="${esc(r.key)}"><strong>${esc(snapshotValue(r,span))}</strong><span>${snapshotBounds(span)}</span></div><p class="muted">${snapshotCount(span)}<br>${snapshotCaveat}</p>${snapshotEndpoints()}`;
      dlg.scrollTop=0;if(!dlg.open)dlg.showModal();
     }
     openSnapshotEndpoint(which){
      const span=dlg.open?browsing?.snapshotDetail:this.snapshotSpan;
      if(!span||!this.pin(this.t,span.from,null,null,null,span))return;
      const p=which==='start'?span.from:span.to,r=tracks[p.key],t=which==='start'?span.start:span.end;
      browse(r,p,r.records,`${which==='start'?'开始':'结束'}原始记录 · ${snapshotClock(t)}`,null,{keepCursor:true});
     }
      pin(t,p,group,evidence=p?statePlan(tracks[p.key])?.byRecord.get(p):null,gapKey=null,snapshotSpan=null){
      if(!this.domain||!visible(t,...this.domain))return false;
      if(snapshotSpan){if(!inSnapshot(t,snapshotSpan)||p!==snapshotSpan.from)return false}
      else if(evidence?.span){if(t<evidence.span.start||t>=evidence.span.end)return false}
      else if(p&&(!inScope(p,this.domain)||p.key==='histnr'&&!nrWindow(p.r).fractions))return false;
       this.lock=true;Object.assign(current(),{t,target:p,evidence,gapKey,snapshotSpan});
      if(route==='wireless'&&p&&sw.includes(p.r))eventView(sw.indexOf(p.r));
       this.inspect(t,p,group,evidence,gapKey,snapshotSpan);return true;
     }
      release(){this.lock=false;this.lastHit=null;this.wheelAt=null;Object.assign(current(),{t:null,target:null,evidence:null,gapKey:null,snapshotSpan:null});this.inspect(null)}
      inspect(t,selected=null,group=null,evidence=null,gapKey=null,snapshotSpan=null){
       this.t=t;this.target=selected;this.evidence=evidence;this.gapKey=gapKey;this.snapshotSpan=snapshotSpan;
    const inRange=t!=null&&visible(t,this.a,this.b),tag=$('timeTag');
    if(!tag)return;
     if(!snapshotSpan&&group==null&&selected?.v!=null&&inRange&&visible(selected.t,this.a,this.b))group=this.rows.find(r=>r.key===selected.key)?.groupAt?.(selected);
   this.line.hidden=tag.hidden=!inRange;
   if(inRange){this.line.style.left='calc(var(--a) + '+this.x(t)+'px)';tag.style.left=clamp(this.x(t),48,this.px-48)+'px';tag.textContent=stampShort(t)}
   $('focusTime').textContent=this.lock?'已固定 · 解锁':t==null?'移动鼠标查看':'点击固定';$('focusTime').disabled=!this.lock;$('unlock').hidden=!this.lock;$('readClock').textContent=t==null?'等待定位':clock(t);
     const chosen=selected&&tracks[selected.key];
     const gapSource=gapKey&&snapshotTrack(tracks[gapKey])?tracks[gapKey].source:null;
     let scope=evidence?stateScope(chosen,selected):chosen?sourceHint(chosen.source,selected.r):{};
     if(snapshotSpan){
      const sub=snapshotSpan.sim==null?scope.sub:String(snapshotSpan.sim),rat=wirelessRat(snapshotSpan.rat)??scope.rat;
      scope={...scope,sub,rat,reportedRat:rat??scope.reportedRat??snapshotSpan.rat,hasSub:sub!=null||scope.hasSub,state:true};
     }
     this.matches=new Map();
     for(const r of this.rows){
      const sameSource=chosen?.source===r.source;
      if(inRange&&!this.matches.has(r.source)){
       // Span endpoints give the comparison scope, but are not contemporary rows.
       const exactPoints=r.source===gapSource||snapshotSpan&&(sameSource||snapshotTrack(r));
       const nearby=sameSource&&!snapshotSpan?((evidence?.span&&selected.t!==t)?[]:[selected]):closestRecords(this.sources.get(r.source),t,scope,exactPoints?0:2000);
       this.matches.set(r.source,nearby);
      }
       const direct=chosen?.key===r.key,chosenState=direct?evidence:null,plan=statePlan(r);
       const readings=inRange&&gapKey!==r.key&&(!direct||chosenState)?stateReadings(plan,t,scope,chosenState):[];
      const matches=this.matches.get(r.source)||[],conflict=!sameSource&&matches.some(p=>p.conflict);
      const row=matches.length===1&&!conflict?r.byRow.get(matches[0].r)??null:null;
      const activeState=r.activeState=chosenState&&inRange?chosenState:readings.length===1?readings[0]:null;
      const activeSnapshot=r.activeSnapshot=direct?snapshotSpan:null;
      // Nearby rows remain available for raw browsing; a state readout needs exact evidence.
      const p=r.readRecord=plan?(activeState?stateRecord(activeState):inRange&&direct&&selected.t===t?selected:null):row;
      r.active=p??(chosen&&!readings.length?row:null);
      const own=inRange&&(direct&&!!(chosenState||activeSnapshot)||!!(p&&sameSource&&p.r===selected.r));
     const hasValue=r.key==='histnr'?!!p:p?.v!=null,c=hasValue?rfColor(r,p):'';
     const mark=activeState?stateMark(r.marks,activeState):null;
     const y=mark?(mark.y1+mark.y2)/2:hasValue&&!activeState?r.y(p):undefined;
     r.hit.hidden=!Number.isFinite(y);r.el.classList.toggle('pointed',own);r.ib.classList.toggle('pointed',own);
     if(!r.hit.hidden){
      r.hit.style.background=c;r.hit.style.top=y+'px';r.hit.style.left=this.x(activeState?.span||p.t!==p.end?t:p.t)+'px';
     }
     r.b.style.color=r.lab.style.color=c?`color-mix(in srgb,${c} ${dark?65:77}%,var(--ink))`:'';
     r.lab.textContent=!inRange?fmt(r.show.length)+(r.key==='histnr'?' 窗':' 条'):readings.length?readings.map(stateValue).join(' / '):p?metricReadout(r,p):'—';
     if(readings.length){
      r.b.innerHTML=readings.map(item=>`<span data-state-readout="${esc(item.lane.id)}">${esc(stateValue(item))}</span>`).join(' / ');
      r.note.textContent=readings.map(item=>`${stateSourceLabel(r,item,stateRecord(item))} · ${item.span?stateSpanText(item.span):statePointText(r,item)}`).join('；');
      }else if(activeSnapshot&&inRange&&!p){
       r.lab.textContent='两端一致';
       r.b.innerHTML=`<span data-snapshot-readout="${esc(r.key)}">${esc(snapshotValue(r,activeSnapshot))}</span>`;
       r.note.textContent=`两端一致 · ${snapshotIdentity(activeSnapshot)}`;
      }else{
       r.b.textContent=r.lab.textContent;
        r.note.textContent=p?`${sourceLabel(r,p)} · ${timeNote(r,p,t)}`:plan||snapshotTrack(r)&&r.key===gapKey?'':conflict?`${D[r.src][0]} · 最近快照批次有冲突`:inRange&&matches.length>1?`${D[r.src][0]} · ${fmt(matches.length)} 条同等接近`:'';
      }
     }
      let selectionHTML;
      if(snapshotSpan){
        selectionHTML=`<div data-snapshot-selection="${esc(chosen.key)}"><div>${esc(chosen.name)}<span class="readoutContext"> · ${esc(snapshotIdentity(snapshotSpan))}</span></div><strong>${esc(snapshotValue(chosen,snapshotSpan))}</strong><small>${snapshotBounds(snapshotSpan)}${inRange?'':' · 选区外'}</small><small class="readoutContext">${snapshotCount(snapshotSpan)}</small><small>${snapshotCaveat}</small>${snapshotEndpoints()}<button type="button" class="link" onclick="view.openSelected()">区间详情 ${ic('right',12)}</button></div>`;
     }else if(evidence){
     const {lane,span,point}=evidence;
       selectionHTML=`<div data-state-selection="${esc(lane.id)}" data-state-kind="${span?'span':'point'}"><div><span class="readoutContext">${esc(stateSourceLabel(chosen,evidence,selected))} · </span>${esc(chosen.name)}</div><strong>${esc(stateValue(evidence))}</strong><small>${span?`${clock(span.start)} 至 ${clock(span.end)}`:clock(point.p.t)}${inRange?'':' · 选区外'}</small><small>${span?stateSpanText(span):esc(statePointText(chosen,evidence))}</small>${span?stateEndpoints(span):''}<button class="link" onclick="view.openSelected()">${span?'区间详情':inRange?'记录详情':'定位固定记录'} ${ic('right',12)}</button></div>`;
      }else selectionHTML=chosen?`<div><span class="readoutContext">${esc(sourceLabel(chosen,selected))} · </span>${esc(chosen.name)}</div><strong>${esc(metricReadout(chosen,selected))}</strong><small>${selected.t===selected.end?clock(selected.t):stampShort(selected.t)+' – '+stampShort(selected.end)}${inRange?'':' · 选区外'}${rollbackDot(chosen,selected)?' · 计数回退':''}</small>${group?`<small class="readoutContext">${esc(groupSummary(group))}</small>`:''}${chosen.key==='histnr'?binRows(selected.r):''}<button class="link" onclick="view.openSelected()">${inRange?'记录详情':'定位固定记录'} ${ic('right',12)}</button></div>`:'';
     if(selectionHTML!==this.selectionHTML){
       const item=$('selectedItem');item.innerHTML=selectionHTML;item.hidden=!selectionHTML;
      item.querySelector('button[onclick="view.openSelected()"]')?.classList.add('readoutDetails');
      this.selectionHTML=selectionHTML;
     }
     this.snapshotPopup.hidden=!snapshotSpan;
     if(snapshotSpan&&selectionHTML!==this.snapshotHTML){
      this.snapshotPopup.innerHTML=selectionHTML;
      this.snapshotPopup.firstElementChild.removeAttribute('data-snapshot-selection');
      this.snapshotHTML=selectionHTML;
     }
     if(!snapshotSpan&&this.snapshotHTML){this.snapshotPopup.replaceChildren();this.snapshotHTML=null}
     this.queueReadout();
  }
}

let statData=null;
function totals(){
 const med=a=>quantile(finiteValues(a),.5),rat=current().rat,rfName=rat?rat+' ':'';
 const n=k=>rangeValues(k).length,rf=k=>rat?rangeValues(k).filter(p=>p.r[1]===rat).map(p=>p.v):[],peakOf=k=>rangeValues(k).reduce((m,p)=>m==null?p.v:Math.max(m,p.v),null);
 const items=route==='wireless'?[
  [rfName+'功率中位数',med(rf('rs')),'dBm','radio','rsMedian',rat],
  [rfName+'信噪比中位数',med(rf('sn')),'dB','radio','snMedian',rat],
  ['全部服务快照',n('band'),'条','snap','bandCount'],['全部制式通知',n('changes'),'次','changes','changeCount']
 ]:route==='performance'?[
  ['下行区间峰值',peakOf('rx'),'Mbps','speed','rxPeak'],['上行区间峰值',peakOf('tx'),'Mbps','speed','txPeak'],
  ['RTT 中位数',med(rangeValues('rtt').map(p=>p.v)),'ms','flow','rttMedian'],['有效 RTT',n('rtt'),'条','flow','rttCount']
 ]:[
  ['基带状态区间',n('state'),'段','rrc','stateCount'],['状态统计',n('acct'),'窗','acct','acctCount'],
  ['NR 分档',nrRangeRecords(view.a,view.b).length,'窗','nrhist','nrCount'],['模型功率峰值',peakOf('power'),'mW','power','powerPeak']
 ];
 if(route==='wireless'&&rat==='NR'&&hasNrHistory)items.push(['NR 分档',nrRangeRecords(view.a,view.b).length,'窗','nrhist','nrCount']);
 const container=$('scopeTotals');
 hideTipIn(container);
 container.innerHTML='<span>当前选区</span>'+items.map(([name,v,u,src,key,mode=''])=>`<div><span>${name}${hint(name,sourceHelp(src,key,mode??''))}</span><b>${v==null?'—':fmt(v)+' <small>'+u+'</small>'}</b></div>`).join('');
}
function statsSize(){if(statData&&$('distribution'))drawStats()}
 function rangeValues(k){return Timeline.range(tracks[k].pts,view.a,view.b)}
function renderStats(){totals();let state=current(),items=route=='wireless'?['rs','sn','rq','rssi',...levelKeys]:route=='performance'?['rtt','dns','tls','rx','tx','duration','retrans','sdDown','sdUp','estimate','upest','pathDown','pathUp','afterRx','afterTx','qBE','qVI','qVO','qAV']:['power','bbEnergy','bbHour','bbDay','pssiHour','pssiDay','acct','voices','pssi'];let k=state.stat,r=tracks[k],rat=state.rat,wire=route=='wireless',points=rangeValues(k);
 const isSpeed=r.src==='speed',weighted=isSpeed&&state.speedWeight==='duration';
 const coverage=isSpeed?intervalCoverage(Timeline.range(r.records,view.a,view.b),view.a,view.b):null;
 if(wire&&r.src==='radio')points=points.filter(p=>rat&&p.r[1]===rat);
 const entries=(weighted?[...coverage.weights].map(([p,weight])=>({v:p.v,weight})):points.map(p=>({v:p.v,weight:1}))).sort((a,b)=>a.v-b.v);
 const values=entries.map(e=>e.v),weight=weighted?coverage.valid:values.length;
 const pct=q=>weighted?weightedQuantile(entries,weight,q):quantile(values,q);
 statData={r,values,entries,weight,weighted};
 const secs=ms=>`${fmt(ms/1000)} 秒`;
 const coverageText=coverage?`<p class="muted">选区 ${secs(view.w)} · 观测区间并集 ${secs(coverage.observed)} · 有效且无重叠 ${secs(coverage.valid)} · 重叠 ${secs(coverage.ambiguous)} · 单条缺值 ${secs(coverage.missing)} · 空档 ${secs(Math.max(0,view.w-coverage.observed))}</p>`:'';
 const ratControl=wire&&wirelessRats.length?`<select aria-label="统计制式" id="statRat" onchange="changeWirelessRat(this.value)">${ratOptions(wirelessRats,rat)}</select>`:'';
 const weightControl=isSpeed?`<select aria-label="速率统计权重" id="speedWeight" onchange="current().speedWeight=this.value;renderStats()"><option value="record">按记录等权</option><option value="duration" ${weighted?'selected':''}>按有效区间时长</option></select>`:'';
 const metricControl=`<select aria-label="统计指标" onchange="current().stat=this.value;renderStats()" id="statKey">${items.filter(i=>i!='rssi'||rat=='LTE').map(i=>`<option value="${i}" ${i==k?'selected':''}>${tracks[i].name} · ${unitText(tracks[i])}</option>`).join('')}</select>`;
 const radioScope=r.src==='radio'?` · ${rat?rat+' · QMI 测量':'未读取到明确制式的信号测量'}`:'';
 const ratNote=wire&&rat&&!overviewRats.includes(rat)?'<p class="muted">所选制式无首图数据。</p>':'';
  const selection=view.domain?`${clock(view.a)} – ${clock(view.b)}`:'没有可选时段';
  hideTipIn($('metrics'));
  $('metrics').innerHTML=`<div class="title"><h3>选区统计 ${hint(r.name,trackHelp(r,rat??''))}</h3><div class="flex">${ratControl}${metricControl}${weightControl}</div></div><p class="muted">${selection} · ${fmt(values.length)} 条${weighted?'贡献有效时长的区间记录':durationKind(r)?'有效相交区间':'有效记录'}${radioScope}${r.src=='cond'?' · 不区分制式':''}${r.src=='sfaq'?' · 队列可重复上报':''}${r.src=='energy'?' · 时间可能为近似值':''}</p>${ratNote}${coverageText}<div class="vitals">${[['最小值',values[0]],['P5',pct(.05)],['P50',pct(.5)],['P95',pct(.95)],['最大值',values.at(-1)]].map(([l,num])=>`<div><span>${l}</span><strong>${num==null?'—':fmt(num)}</strong></div>`).join('')}</div><div class="distGrid"><div><b>直方图</b><canvas id="distribution"></canvas></div><div><b>经验累积分布 · ECDF</b><canvas id="ecdf"></canvas></div></div><div id="statRead" class="muted"></div>`;
   if(!points.length){
    const pack=wire&&r.src==='radio'?r.pts.filter(p=>rat&&p.r[1]===rat):r.pts;
    const message=pack.length?`当前选区没有有效记录；整包此指标有 ${fmt(pack.length)} 条。`:'整包未读到此指标的有效记录。';
    $('metrics').querySelector('.vitals').insertAdjacentHTML('beforebegin',`<p class="muted">${message}${pack.length&&coverageSource(route,k)?` <button class="link" onclick="switchCoverage('${k}')">查看${esc(r.name)}数据覆盖 ${ic('right',12)}</button>`:''}</p>`);
   }
   if(wire){
    $('metrics').insertAdjacentHTML('beforeend',`<div class="distGrid splitStat"><div><h3>信号联合分布</h3>${rat?'<canvas id="density"></canvas><small id="heatLabel"></small>':'<p class="muted">无可配对的信号测量。</p>'}</div><div><h3>服务信道转换矩阵 ${hint('相邻观测',sourceHelp('hops','matrix'))}</h3><div id="matrix"></div></div></div>`);
   matrix();
   const counts=new Map();
   for(const p of Timeline.range(tracks.band.records,view.a,view.b))counts.set(p.v,(counts.get(p.v)??0)+1);
   $('metrics').insertAdjacentHTML('beforeend',`<div class="bandStats"><span>服务快照 ${hint('快照分布',sourceHelp('snap','bandCount'))}</span>${bands.map(b=>`<span><i class="dot" style="--c:${bandColors[b]}"></i>${esc(b??'频段未知')}　<b>${fmt(counts.get(b)??0)}</b></span>`).join('')}<button class="link" onclick="showTable('chan')">全包信道汇总 ${ic('right',13)}</button></div>`);
  }
  drawStats();renderInsights();
}
function matrix(){
  const cells=new Map();let total=0,peak=1;
  const conflicts=Timeline.range(tracks.band.records,view.a,view.b).filter(p=>snapshotConflict(p.r)).length;
 for(const {r} of rangeValues('hops')){
  const [from,to]=hopTimes.get(r),a=channelId(r[10],r[3]),b=channelId(r[11],r[4]);
  if(a===b||to-from>1000||from<view.a||to>view.b)continue;
  const key=a+'>'+b,list=cells.get(key)||[];list.push(r);cells.set(key,list);total++;peak=Math.max(peak,list.length);
 }
 const axis=layers.channel,labels=new Map(axis);
 $('matrix').innerHTML=`<div class="matrix" style="--axis:${axis.length+1}"><b>从 / 到</b>${axis.map(([,label])=>`<b>${esc(label)}</b>`).join('')}${axis.map(([a,label])=>`<b>${esc(label)}</b>`+axis.map(([b,target])=>{
  const n=cells.get(a+'>'+b)?.length??0;
  const summary=`${label} → ${target}：${a===b?'同一信道，不计入转换。':`${n} 次相邻观测变化。`}`;
  return `<button type="button" ${n?'':'data-empty'} aria-label="${esc(summary)}" data-help="${esc(summary)}" style="--frac:${Math.round(100*n/peak)}%" data-x="${esc(a)}" data-y="${esc(b)}">${a===b?'—':n}</button>`;
  }).join('')).join('')}</div><small>各订阅独立 · NR + LTE · ${fmt(total)} 次信道变化${conflicts?' · 排除 '+fmt(conflicts)+' 条冲突记录':''}。观测变化不代表切换成功。</small>`;
 $('matrix').onclick=e=>{
  const el=e.target.closest('button');if(!el||el.hasAttribute('data-empty'))return;
  if(e.pointerType==='touch'&&!(tipTapped&&tipTarget===el))return;
  const {x,y}=el.dataset,list=cells.get(x+'>'+y);
  dlg.innerHTML=`<div class="title"><h3>${esc(labels.get(x))} → ${esc(labels.get(y))}</h3>${button('close','关闭','dlg.close()')}</div><p class="muted">${fmt(list.length)} 次观测变化</p><div class="neighbors">${list.map((r,i)=>`<button data-index="${i}">${clock(r[0])} · SIM ${esc(r[8])}<b>${esc(r[1])} → ${esc(r[2])}</b></button>`).join('')}</div>`;
  dlg.querySelectorAll('[data-index]').forEach(b=>b.onclick=()=>{dlg.close();locateRecord('hops',list[b.dataset.index])});dlg.showModal();
 }
}
function drawStats(){enhanceDistribution(statData)}

start();
