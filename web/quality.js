let paginateQualityGaps;
document.addEventListener('click', event => {
  const button = event.target.closest('#quality button[data-quality-gap-step]');
  if (button && !button.disabled) paginateQualityGaps?.(button);
  const jump = event.target.closest('#quality button[data-wireless-gap]');
  if (jump) window.openWirelessGap?.(...jump.dataset.wirelessGap.split(':').map(Number));
});

function qualitySection() {
  const table = key => Array.isArray(D[key]?.[3]) ? rows(key) : [];
  const input = key => Array.isArray(raw?.[key]) ? raw[key] : [];
  const finite = Number.isFinite;
  const nonnegative = n => finite(n) && n >= 0;
  const positive = n => finite(n) && n > 0;
  const timestamp = n => finite(n) && Math.abs(n) < 8.63e15;
  const number = n => finite(n) ? fmt(n) : '—';
  const count = n => Number.isSafeInteger(n) && n >= 0 ? n : null;
  const rounded = (n, scale) => Math.round(n * scale) / scale;
  const percent = (n, total) => {
    if (!total) return '—';
    const value = rounded(n / total * 100, 100);
    if (n && !value) return '&lt;0.01%';
    if (n < total && value === 100) return '&gt;99.99%';
    return `${number(value)}%`;
  };
  const seconds = ms => finite(ms) ? `${number(rounded(ms / 1000, 1000))} 秒` : '—';
  const fraction = (n, total) => `${number(n)} / ${number(total)}`;
  const stamp = t => timestamp(t) ? esc(clock(t).slice(0, 14)) : '—';
  const bounds = (first, last) => first === last ? stamp(first) : `${stamp(first)} – ${stamp(last)}`;
  const note = (text, info = '') => `<p class="quality-note">${info}${text}</p>`;
  const help = typeof hint === 'function' ? hint : () => '';
  const grid = (label, headings, body) => `<div class="quality-table" role="region" tabindex="0" aria-label="${label}"><table aria-label="${label}"><thead><tr>${headings.map(h => `<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table></div>`;
  const row = (label, cells) => `<tr><th scope="row">${label}</th>${cells.map(c => `<td>${c}</td>`).join('')}</tr>`;
  const disclosure = (label, content) => `<details class="quality-detail"><summary><span>${label}</span>${ic('chev',14)}</summary><div class="quality-content">${content}</div></details>`;
  const highlight = (label, value, description) => `<div class="quality-tile"><span>${label}</span><strong>${value}</strong><small>${description}</small></div>`;

  const quality = raw?.quality;
  const sources = quality?.version === 1 && Array.isArray(quality.sources) ? quality.sources : [];
  const sourceStates = new Map([
    ['ok', ['已解析', 'ready']], ['missing', ['缺源', 'muted']],
    ['empty', ['无目标记录', 'muted']], ['partial', ['部分解析', 'caution']],
    ['error', ['解析失败', 'caution']], ['unsupported', ['不支持', 'muted']],
    ['unknown', ['未报告', 'muted']]
  ]);
  // Match known report wording; retain unrecognized notes and any appended reasons.
  const sourceScopes = [
    ['统计 SFA 快照文件', ''],
    ['每个事件计一次；须有时间及蜂窝 TCP 读数或蜂窝无线指标，其他类型和汇总事件排除', '有时间的蜂窝 TCP 或无线事件；不含汇总'],
    ['统计识别出的蜂窝接口段；无角色和 IP 类型时排除', '排除未标角色及 IP 类型的接口'],
    ['统计蜂窝协议指标行及队列区块；排除非 Internet／IMS 接口', 'Internet / IMS 的协议指标和队列'],
    ['统计蜂窝 TCP 和计数器行；排除非 Internet／IMS 接口及未报告毫秒时延的 TCP 行', 'Internet / IMS 的计数器和已报毫秒时延的 TCP 行'],
    ['SQLite 表结构可读；数据行情况见各表', ''],
    ['已检查；各表记录计入下方来源汇总', '已计入汇总'],
    [
      '逐库读取、独立校时；排除逐字节相同的副本和空库。' +
      '跨库同一精确时间、校时标记及内容相同的记录按库内最大出现次数保留；进程需有名称、应用归属和有效区间，AWD 需有基带时间。' +
      '相同时间桶、粒度和类别的汇总或同时间同接口的累计读数有冲突时保留先读库，不相加。不同库的累计读数不直接作差。',
      '各库独立校时；排除相同副本和空库；跨库冲突不相加，累计值不作差'
    ],
    ['统计含时间戳和系统偏移量的校时行', ''],
    ['统计表的输入行；时间戳和可用字段有效时计入', ''],
    ['统计表的输入行；按蜂窝范围规则排除不匹配行', '仅纳入蜂窝记录'],
    ['按蜂窝范围筛选；计数以各库可统计的输入为准', '仅纳入蜂窝记录'],
    ['仅统计通过蜂窝范围 SQL 筛选的行；排除数未知', '仅计蜂窝，排除数未知'],
    ['按 SQL 分组结果计数，单位为分组行；不是底表记录数', '计分组行'],
    ['按蜂窝 SQL 联接结果计数；不是联接前的底表记录数', '计匹配到蜂窝节点的行'],
    ['统计高吞吐事务输入行；检查时间及至少一个吞吐字段', ''],
    ['统计显示活动表的输入行；只接受 0／1，沿用 Powerlog 的分段系统偏移校时，无适用偏移时标记为近似', '无校时偏移则时间近似'],
    ['每个 ID／数据槽位计一次；检查十六进制和载荷结构，未用槽位排除', '排除未用槽位'],
    ['统计已支持 ID 的 AWD 蜂窝载荷', '仅支持的蜂窝载荷'],
    ['统计 AWD 载波 ID 的载荷；无有效主载波条目时排除', '排除无有效主载波的载荷'],
    ['统计校时文件；无时间同步记录而排除，校时覆盖范围因日志而异', '排除无同步记录的文件；校时覆盖因日志而异'],
    ['统计 tracev3 文件', 'tracev3'],
    ['每条 NAS 指示计一次', ''],
    ['逐条统计 CommCenter 的信号上报启动／停止消息；须有明确数字订阅，首次通知之前的状态未知', '限已标订阅；首条通知前状态未知'],
    ['统计未标订阅的 NAS 指示；仅保留三项指标有效且距所有明确订阅有效点超过 2.1 秒的 NR 点；无参照、过近、同毫秒重复或冲突按规则排除', '三项指标有效，距已标订阅有效点 >2.1 秒；排除无参照、重复或冲突'],
    ['统计蜂窝接口采样消息；检查时间与吞吐字段', ''],
    ['按连接路径摘要计；仅纳入同时明确标注蜂窝接口和 uses cell 的路径', '仅明确经蜂窝接口的路径'],
    ['按指定格式的蜂窝路径不可用及带错误的断开通知计；排除未标明 uses cell 或原因不在支持范围的记录。重复通知逐条保留，不能用作断网次数', '限明确蜂窝路径及支持的异常原因；含重复，不计断网次数'],
    ['检查关键小区字段；排除注册模型消息，保留未标明订阅的服务快照；字典仅用于无歧义对照', '含未标订阅快照；排除注册消息'],
    ['统计 PCC 配置消息；检查下行频率及带宽', ''],
    ['统计带宽估算消息；检查上下行数值', ''],
    ['统计蜂窝接口带宽设置消息；检查上下行数值', '']
  ];
  function sourceReason(source) {
    let message = typeof source?.note === 'string' ? source.note.trim() : '';
    for (const [scope, label] of sourceScopes) {
      if (message === scope || message.startsWith(`${scope}；`)) {
        message = [label, message.slice(scope.length + 1)].filter(Boolean).join('；');
        break;
      }
    }
    const duplicates = count(source?.duplicates) ?? 0, conflicts = count(source?.conflicts) ?? 0;
    if (duplicates || conflicts) {
      const original = `跨库重复排除 ${duplicates}，冲突排除 ${conflicts}`;
      if (message === original) message = '';
      else if (message.endsWith(`；${original}`)) message = message.slice(0, -(original.length + 1));
      message = [message, `跨库重复排除 ${number(duplicates)}，冲突排除 ${number(conflicts)}`].filter(Boolean).join('；');
    }
    return message ? esc(message) : '—';
  }
  const sourceCounts = new Map();
  let outOfBalance = 0;
  const sourceRow = (source,summary) => {
    const key = sourceStates.has(source?.status) ? source.status : 'unknown';
    const [label, tone] = sourceStates.get(key);
    if(summary)sourceCounts.set(key, (sourceCounts.get(key) || 0) + 1);
    const values = ['seen', 'accepted', 'rejected', 'skipped'].map(field => count(source?.[field]));
    const [seen, accepted, rejected, skipped] = values;
    const mismatch = values.every(v => v !== null) && seen - accepted - rejected !== skipped;
    const rate = !mismatch && accepted != null && rejected != null ? percent(accepted, accepted+rejected) : '—';
    if (summary && mismatch) outOfBalance++;
    const text = (value, fallback) => typeof value === 'string' && value.trim() ? esc(value) : fallback;
    return row(text(source?.name, '未命名来源'), [
      `<span class="quality-status ${tone}">${label}</span>`, text(source?.unit, '—'),
      ...values.map(number), rate, `${sourceReason(source)}${mismatch ? '<span class="quality-status caution">计数不守恒</span>' : ''}`
    ]);
  };
  const sourceRows = sources.map(s=>sourceRow(s,true)).join('');
  const headers = ['来源', '状态', '单位', '识别', '成功', '失败', '规则排除', '处理成功率', '范围或原因'];
  const files = sources.filter(s=>Number.isSafeInteger(s?.database)&&Array.isArray(s.sources));
  const details = files.map(file=>{
    const label = `Powerlog 数据库 ${number(file.database)}`;
    return disclosure(label, grid(label,headers,file.sources.map(s=>sourceRow(s,false)).join('')));
  }).join('');
  const sourceBreakdown = [...sourceStates].filter(([key]) => sourceCounts.has(key))
    .map(([key, [label]]) => `${label} ${number(sourceCounts.get(key))}`).join(' · ');
  const noSources = quality == null ? '此报告未提供来源质量统计。' :
    quality.version !== 1 ? '此报告的来源质量统计版本不受支持。' : '此报告未提供来源条目。';
  const sourceInfo = help('来源文件与解析计数','整包解析统计；来源可重叠。');
  const sourceDetail = sources.length ?
    note('成功率不含规则排除。',sourceInfo) + grid('来源与解析计数', headers, sourceRows) + details :
    note(noSources,sourceInfo);

  const radio = table('radio');
  const nr = radio.filter(r => r?.[1] === 'NR');
  const lte = radio.filter(r => r?.[1] === 'LTE');
  const pcc = table('pcc');
  const flow = table('flow');
  const signalSentinel = v => v === -32768 || v === -3276.8;
  const delaySentinel = v => v === 4294967295;
  function metric(label, list, index, {sentinel, validate = finite, zeroValid = true, applies} = {}) {
    const result = {label, total: list.length, valid: 0, zeros: 0, invalidZero: 0, blank: 0, sentinel: 0, other: 0, na: 0};
    for (const r of list) {
      const v = r?.[index];
      if (applies && !applies(r, v)) result.na++;
      else if (v == null) result.blank++;
      else if (sentinel?.(v)) result.sentinel++;
      else if (v === 0 && !zeroValid) result.invalidZero++;
      else if (!validate(v)) result.other++;
      else {
        result.valid++;
        if (v === 0) result.zeros++;
      }
    }
    result.applicable = result.total - result.na;
    return result;
  }
  const nrSnr = metric('NR SNR', nr, 4, {sentinel: signalSentinel});
  const rtt = metric('有效 RTT', flow, 4, {sentinel: delaySentinel, validate: positive, zeroValid: false});
  const metrics = [metric('NR RSRP', nr, 2, {sentinel: signalSentinel}),
    metric('NR RSRQ', nr, 3, {sentinel: signalSentinel}), nrSnr,
    metric('LTE RSRP', lte, 2, {sentinel: signalSentinel}),
    metric('LTE RSRQ', lte, 3, {sentinel: signalSentinel}),
    metric('LTE SNR', lte, 4, {sentinel: signalSentinel}),
    metric('RSSI（精细信号）', radio, 5, {sentinel: signalSentinel, applies: r => r?.[1] !== 'NR'}),
    metric('PCC 上行频率', pcc, 2, {validate: positive, zeroValid: false}),
    metric('PCC 上行带宽', pcc, 3, {validate: positive, zeroValid: false}), rtt,
    metric('DNS 耗时', flow, 5, {sentinel: delaySentinel, validate: nonnegative}),
    metric('TLS 1.3 耗时', flow, 7, {
      sentinel: delaySentinel, validate: nonnegative,
      applies: (r, value) => value != null || r?.[2] !== 'UDP'
    })
  ];
  const metricRows = metrics.map(m => {
    const breakdown = [
      ['空值', m.blank], ['无效哨兵', m.sentinel], ['0（不计）', m.invalidZero],
      ['其他无效', m.other], ['不适用', m.na], ['含有效 0', m.zeros]
    ].filter(([, value]) => value).map(([label, value]) => `${label} ${number(value)}`).join(' · ');
    return row(m.label, [number(m.valid), number(m.total), number(m.applicable), percent(m.valid, m.applicable), breakdown || (m.total ? '—' : '无明细行')]);
  }).join('');
  const metricDetail = note('NR 不适用 RSSI · 无 TLS 记录的 UDP 不计入 TLS · TLS 空值不表明未加密',
    help('关键指标可用率',`载波配置和连接摘要无固定周期。${SourceTiming.text('radio')}`)) +
    grid('关键指标可用率', ['指标', '有效', '总行', '适用', '可用率（有效 / 适用）', '字段情况'], metricRows);

  const nrModes = ['全模式（空闲 + 连接）', '仅空闲', '仅连接'];
  const nrCounts = nrModes.map(() => [0, 0, 0]);
  const nrReported = Array.isArray(raw?.nrhist);
  let invalidNrTime = 0;
  for (const r of table('nrhist')) {
    const [end, , duration] = r, start = end - duration;
    if (!finite(end) || !positive(duration) || !finite(start) || start >= end) {
      invalidNrTime++;
      continue;
    }
    ['all','idle','conn'].forEach((mode, i) => {
      const weight = nrDistribution(r,mode).total;
      nrCounts[i][!finite(weight) ? 2 : weight === 0 ? 1 : 0]++;
    });
  }
  const nrDetail = note(nrReported ? '各模式不可相加' : '未提供 NR 分档记录。',
    help('历史 NR 分档窗口',SourceTiming.text('nrhist'))) +
    grid('整包 NR 分档窗口', ['模式', '有效（窗口）', '无权重（窗口）', '分档缺失或无效（窗口）'],
      nrModes.map((label, i) => row(label, nrCounts[i].map(value => nrReported ? number(value) : '—'))).join('')) +
    (invalidNrTime ? note(`另有 ${number(invalidNrTime)} 条因时间无效未参与统计。`) : '');

  // Both interval lists and measurement points are local copies; never reorder the report tables.
  function lowerBound(list, value, read) {
    let left = 0, right = list.length;
    while (left < right) {
      const mid = Math.floor((left + right) / 2);
      if (read(list[mid]) < value) left = mid + 1;
      else right = mid;
    }
    return left;
  }
  function coverage(intervals) {
    if (!intervals.length) return null;
    const first = intervals[0][0];
    let start = first, end = first, covered = 0;
    for (const [a, b] of intervals) {
      if (a > end) {
        covered += end - start;
        start = a;
      }
      end = Math.max(end, b);
    }
    return {first, end, covered: covered + end - start};
  }
  const speed = table('speed');
  const interfaces = [];
  for (const r of speed) {
    const span = speedBounds(r);
    if (span && span.every(timestamp)) interfaces.push([...span, positive(r[2]) || positive(r[3])]);
  }
  interfaces.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const busy = [];
  for (const interval of interfaces) {
    const previous = busy.at(-1);
    if (interval[2] && (!previous || interval[0] !== previous[0] || interval[1] !== previous[1])) busy.push(interval);
  }
  const bySim = new Map();
  let excludedRadio = 0;
  for (const r of radio) {
    const [t,,,,,,sim] = r;
    if (!finite(t) || !knownSubscription(sim) || !hasQmiMeasurement(r, 2, 6)) {
      excludedRadio++;
      continue;
    }
    if (!bySim.has(sim)) bySim.set(sim, []);
    bySim.get(sim).push(t);
  }
  let allLongGaps = 0, longestGap = null;
  const gapList = [];
  const gapRows = [...bySim].sort((a, b) => a[0] - b[0]).map(([sim, times]) => {
    times.sort((a, b) => a - b);
    let longGaps = 0, longest = null, withTraffic = 0, trafficIntervals = 0;
    for (let i = 1; i < times.length; i++) {
      const start = times[i - 1], end = times[i], gap = end - start;
      longest = Math.max(longest ?? 0, gap);
      if (gap <= 60000) continue;
      longGaps++;
      let active = 0;
      for (let at = lowerBound(busy, start, r => r[0]); at < busy.length && busy[at][0] < end; at++) {
        if (busy[at][1] > end) continue;
        active++;
      }
      trafficIntervals += active;
      if (active) withTraffic++;
      gapList.push({sim, start, end, gap, active: interfaces.length ? active : null});
    }
    allLongGaps += longGaps;
    if (longest !== null) longestGap = Math.max(longestGap ?? 0, longest);
    const canCheckTraffic = longest !== null && (interfaces.length > 0 || !longGaps);
    return row(`SIM ${number(sim)}`, [number(times.length), bounds(times[0], times.at(-1)),
      longest === null ? '—' : number(longGaps), seconds(longest),
      canCheckTraffic ? number(withTraffic) : '—', canCheckTraffic ? number(trafficIntervals) : '—']);
  }).join('');

  gapList.sort((a, b) => b.gap - a.gap || a.sim - b.sim || a.start - b.start);
  const gapPageSize = 10;
  const gapPages = Math.ceil(gapList.length / gapPageSize);
  const gapTime = t => timestamp(t) ? esc(clock(t)) : '—';
  const gapLink = g => typeof window.openWirelessGap === 'function' ?
    `<button class="link" type="button" data-wireless-gap="${g.sim}:${g.start}:${g.end}" title="在「${sections.wireless.name}」中查看此订阅的空档证据">${gapTime(g.start)}</button>` : gapTime(g.start);
  const gapPageRows = page => gapList.slice(page * gapPageSize, (page + 1) * gapPageSize)
    .map(g => row(`SIM ${number(g.sim)}`, [gapLink(g), gapTime(g.end), seconds(g.gap), number(g.active)])).join('');
  const gapPageLabel = page => `共 ${number(gapList.length)} 段 · 第 ${number(page + 1)} / ${number(gapPages)} 页`;
  paginateQualityGaps = button => {
    const pager = button.closest('.quality-gap-pages');
    const page = Number(pager.dataset.page) + Number(button.dataset.qualityGapStep);
    if (page < 0 || page >= gapPages) return;
    const focusButton = document.activeElement === button;
    pager.previousElementSibling.querySelector('tbody').innerHTML = gapPageRows(page);
    pager.querySelector('[role="status"]').textContent = gapPageLabel(page);
    pager.dataset.page = page;
    const [previous, next] = pager.querySelectorAll('button');
    previous.disabled = page === 0;
    next.disabled = page === gapPages - 1;
    if (focusButton && button.disabled) (button === previous ? next : previous).focus({preventScroll: true});
  };
   const gapDetail = gapList.length ? disclosure(`查看全部 ${number(gapList.length)} 段长空档`,
     grid('长空档明细', ['订阅', '前一有效测量', '后一有效测量', '完整间隔', '完整且有收发的区间数'], gapPageRows(0)) +
    (gapPages > 1 ? `<div class="quality-gap-pages" data-page="0"><span role="status">${gapPageLabel(0)}</span><div><button type="button" class="plain" data-quality-gap-step="-1" disabled>上一页</button><button type="button" class="plain" data-quality-gap-step="1">下一页</button></div></div>` : '')) : '';

  const stateTable = table('rrc');
  const states = [];
  for (const [end, state, , duration] of stateTable) {
    if (!timestamp(end) || count(state) === null || !nonnegative(duration)) continue;
    const start = end - duration;
    if (start < end && timestamp(start)) states.push([start, end]);
  }
  states.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const intervalRow = (label, list, total) => {
    const span = coverage(list);
    return row(label, [fraction(list.length, total), span ? bounds(span.first, span.end) : '—',
      span ? seconds(span.end - span.first) : '—', span ? seconds(span.covered) : '—',
      span ? percent(span.covered, span.end - span.first) : '—']);
  };
  const timeDetail = note('同订阅测量间隔 &gt;60 秒 · 信号空档不是断网',
    help('时间覆盖与长空档',SourceTiming.text('radio'))) +
    (gapRows ? grid('精细信号采样与长空档', ['订阅', '有效样本', '首末观测', '长空档', '最长相邻间隔', '有完整收发区间的空档', '完整收发区间'], gapRows) : note('没有可用的精细信号记录。')) +
    (excludedRadio ? note(`另有 ${number(excludedRadio)} 条未计入：时间或订阅未知，或无有效指标。`) : '') +
    (gapList.length ? note('接口流量不分订阅 · 同起止区间仅计一次') : '') +
    gapDetail +
    grid('区间记录覆盖', ['区间来源', '有效区间 / 明细行', '区间起止（归档时区）', '首末跨度', '并集时长', '时长比（并集 / 首末）'],
      intervalRow(`蜂窝接口采样${help('接口区间覆盖',SourceTiming.text('speed'))}`, interfaces, speed.length) +
      intervalRow(`基带状态${help('基带状态区间覆盖',SourceTiming.text('rrc'))}`, states, stateTable.length));

  const acct = table('acct');
  let checked = 0, within2 = 0, maxError = null;
  // Use the reported model's comparison, so the quality counts agree with the detail table.
  for (const r of acct) {
    const error = r[10];
    if (!nonnegative(error)) continue;
    checked++;
    if (error <= 2) within2++;
    maxError = Math.max(maxError ?? 0, error);
  }
  const upstream = table('upstream'), settings = table('bw');
  let paired = 0;
  const rates = [{positive: 0, eight: 0, zero: 0, invalid: 0}, {positive: 0, eight: 0, zero: 0, invalid: 0}];
  for (const r of upstream) {
    if (!nonnegative(r[8]) || r[8] > 1) continue;
    paired++;
    for (const [i, direction] of rates.entries()) {
      const from = r[2 + i], to = r[6 + i];
      if (!nonnegative(from) || !nonnegative(to)) direction.invalid++;
      else if (from === 0 || to === 0) direction.zero++;
      else {
        direction.positive++;
        if (from * 1000 === to * 8) direction.eight++;
      }
    }
  }
  const counters = table('counter');
  let comparisons = 0, rollbacks = 0, rxRollback = 0, txRollback = 0, boundaries = 0;
  for (let i = 1; i < counters.length; i++) {
    const previous = counters[i - 1], current = counters[i];
    if (current.length > 5 && (!Number.isSafeInteger(current[5]) || current[5] <= 0 || current[5] !== previous[5])) {
      boundaries++;
      continue;
    }
    const rx = nonnegative(previous[1]) && nonnegative(current[1]);
    const tx = nonnegative(previous[2]) && nonnegative(current[2]);
    if (!rx && !tx) continue;
    comparisons++;
    const down = rx && current[1] < previous[1], up = tx && current[2] < previous[2];
    if (down || up) rollbacks++;
    if (down) rxRollback++;
    if (up) txRollback++;
  }
  function coincident(key, label, info = '') {
    const list = input(key), perMs = new Map();
    let sameMs = 0, differentRows = 0, repeatedRows = 0;
    for (const record of list) {
      if (!timestamp(record?.[0])) continue;
      const ms = Math.floor(record[0]);
      const group = perMs.get(ms);
      if (!group) perMs.set(ms, {first: record});
      else {
        if (!group.values) {
          sameMs++;
          group.values = new Set([JSON.stringify(group.first)]);
        }
        const serialized = JSON.stringify(record);
        if (group.values.has(serialized)) repeatedRows++;
        else {
          if (group.values.size === 1) differentRows++;
          group.values.add(serialized);
        }
      }
    }
    return row(label + info, [number(list.length), number(sameMs), number(differentRows), number(repeatedRows)]);
  }
  const checkItem = (label, summary, text, description) => `<div class="quality-check"><h4>${label} ${help(label,description)}</h4><div><strong>${summary}</strong><p>${text}</p></div></div>`;
  const rateLine = (label, r) => `${label} ${fraction(r.eight, r.positive)}${r.zero ? `，含零排除 ${number(r.zero)}` : ''}${r.invalid ? `，未知或无效 ${number(r.invalid)}` : ''}`;
  const consistencyDetail = [
     checkItem('基带状态积分', `可核对 ${fraction(checked, acct.length)} · ≤2 ms ${fraction(within2, checked)}`,
       checked ? `端点重叠 ${number(acct.filter(r=>r[13]?.startsWith('边界重叠')).length)} 窗 · 差值 &gt;2 ms ${number(checked - within2)} 窗 · 最大差 ${number(maxError)} ms` : '暂无可比较的窗口。',
       `同窗核对状态 2 时长与原始分桶合计。${SourceTiming.text('acct')}`),
     checkItem('上游带宽与接口设置', `已配对 ${fraction(paired, upstream.length)} 条上游记录 · 接口设置 ${number(settings.length)} 条`,
       `估算值（bps）为接口原值 8 倍的正值配对：${rateLine('上行', rates[0])}；${rateLine('下行', rates[1])} · 非实测速率`,
       '同制式，设置晚 0–1 ms。估计上报周期未知，接口设置无固定周期。'),
     checkItem('历史累计计数', `有回退 ${fraction(rollbacks, comparisons)} 个可比较的相邻点 · 下行 ${number(rxRollback)} · 上行 ${number(txRollback)}`,
       (boundaries ? `另有 ${number(boundaries)} 对相邻记录跨库或来源库不明，未比较 · ` : '') + '计数回退不代表流量丢失',
       `统计相邻读数中收发累计字节减少的次数。${SourceTiming.text('counter')}`)
   ].join('') +
     grid('同毫秒记录检查', ['整包明细', '行数', '同毫秒多行（组）', '其中有不同行（组）', '完全相同行（额外行）'],
       coincident('signal', '精细信号', help('同毫秒信号记录',SourceTiming.text('radio'))) +
       coincident('speed', '接口采样', help('同毫秒接口采样',`按区间起点比较。${SourceTiming.text('speed')}`)) +
       coincident('flow', '连接摘要', help('同毫秒事件记录','同毫秒记录对照。连接摘要、主载波配置和快照均无固定周期。')) +
       coincident('pcc', '主载波配置') + coincident('snap', '服务小区快照')) +
     note('同毫秒不代表重复；制式通知或小区变化不能证明切换成功。');

  const sampleTotals = (m, title) => `${title} ${m.total ? fraction(m.valid, m.total) : '无明细'}`;
  return `<section id="quality" class="card" aria-labelledby="quality-heading">
     <div class="quality-heading"><h3 id="quality-heading">数据完整性与质量 ${help('数据完整性与质量','整包的来源、字段可用性、时间覆盖与一致性。')}</h3><span>整包统计</span></div>
    <div class="quality-tiles">
      ${highlight('来源与解析', sources.length ? `${number(sources.length)} 项` : '未报告', sources.length ? sourceBreakdown + (outOfBalance ? ` · 计数不守恒 ${number(outOfBalance)}` : '') : noSources)}
      ${highlight('字段可用性', sampleTotals(nrSnr, 'NR SNR'), `${sampleTotals(rtt, '有效 RTT')} · 有效 / 总行`)}
       ${highlight('精细信号长空档', longestGap === null ? '无相邻样本' : `${number(allLongGaps)} 段`, longestGap === null ? '按订阅统计' : `按订阅统计 · 最长相邻间隔 ${seconds(longestGap)}`)}
      ${highlight('状态积分核对', acct.length ? fraction(checked, acct.length) : '无统计窗', checked ? `差值 ≤2 ms：${fraction(within2, checked)} 窗` : '暂无可比较的窗口')}
    </div>
    ${disclosure('来源文件与解析计数', sourceDetail)}
    ${disclosure('关键指标可用率', metricDetail)}
    ${disclosure('历史 NR 分档窗口', nrDetail)}
    ${disclosure('时间覆盖与长空档', timeDetail)}
    ${disclosure('跨源一致性与质量检查', consistencyDetail)}
  </section>`;
}
