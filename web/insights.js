(() => {
  'use strict';

  const stages = ['全部', 'TCP', 'QUIC', 'UDP'];
  const minGap = 60_000, matchWindow = 2_000, pageSize = 8;
  const mounted = new WeakMap();
  const list = key => Array.isArray(raw[key]) ? raw[key].filter(Array.isArray) : [];
  const knownSim = knownSubscription;
  const simText = x => `SIM ${fmt(x)}`;
  const ratOf = wirelessRat;
  const inRange = (t, a, b) => Number.isFinite(t) && t >= a && t <= b;
  // The embedded report is immutable. Index the original row objects once, so
  // zooming and paging never copy or sort the entire archive again.
  const ordered = new WeakMap();
  function selected(key,a,b) {
    const source = rows(key);
    if (!ordered.has(source)) ordered.set(source, sortedTime(source.filter(r=>Number.isFinite(r[0]))));
    const items = ordered.get(source);
    return items.slice(lower(items,a),lower(items,b,undefined,true));
  }
  const intersects = ([start, end], a, b) => start < b && end > a;
  const seconds = ms => `${fmt(ms / 1000)} 秒`;
  const value = n => Number.isFinite(n) ? fmt(n) : '—';
  const fraction = (n, d) => `${fmt(n)} / ${fmt(d)}`;
  const percent = (n, d) => !d ? '—' : !n ? '0%' : n === d ? '100%' :
    n / d < .0001 ? '<0.01%' : n / d > .9999 ? '>99.99%' : `${fmt(Math.round(n / d * 1e4) / 100)}%`;
  const rate = (n, d) => `${fraction(n, d)} · ${esc(percent(n, d))}`;
  const note = text => `<p class="ins-note">${text}</p>`;
  const region = name => `<div data-ins-part="${name}"></div>`;
  const disclosure = (state, key, label, help, extra = '') => `<div class="ins-disclosure"><details class="ins-detail" data-ins-open="${key}" ${state.open[key] ? 'open' : ''}><summary><span>${label}</span>${ic('chev',14)}</summary>${region(key)}${extra}</details><span class="ins-disclosure-help" data-ins-help="${key}">${help ? hint(label,help) : ''}</span></div>`;
  const scopeText = (a, b) => `${clock(a)} – ${clock(b)}`;

  function table(label, columns, entries) {
    if (!entries.length) return note('所选时段没有符合条件的记录。');
    return `<div class="ins-table" role="region" aria-label="${label}表格区域" tabindex="0"><table aria-label="${label}"><thead><tr>${columns.map(x => `<th scope="col">${x}</th>`).join('')}</tr></thead><tbody>${entries.map(([name, ...cells]) => `<tr><th scope="row">${name}</th>${cells.map(x => `<td>${x}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  }

  function piece(ctx, name, html) {
    if (ctx.html[name] === html) return;
    const node = ctx.root.querySelector(`[data-ins-part="${name}"]`);
    const focused = node.contains(document.activeElement) ? document.activeElement.dataset.insFocus : null;
    const left = node.querySelector('.ins-table')?.scrollLeft ?? 0;
    ctx.html[name] = html;
    hideTipIn(node);
    node.innerHTML = html;
    const scroller = node.querySelector('.ins-table');
    if (scroller) scroller.scrollLeft = left;
    if (focused) {
      const replacement = [...node.querySelectorAll('[data-ins-focus]')].find(x => x.dataset.insFocus === focused);
      const control = replacement?.disabled ? replacement.parentElement.querySelector('button:not(:disabled)') : replacement;
      control?.focus({preventScroll:true});
    }
  }

  function rowButton(ctx, key, row, label = clock(row[0])) {
    const id = ctx.actions.push(() => {
      // The app locates by row identity, including records sharing a millisecond.
      const alternateQueue = key === 'sfaq' && !tracks[trackOf(key,row)] ? tracks.queue?.byRow.get(row) : null;
      if (alternateQueue) focusRecord('queue',alternateQueue); else locateRecord(key,row);
      if (view?.target?.r === row) view.openSelected();
    }) - 1;
    return `<button type="button" class="link" title="查看该条记录" data-ins-action="${id}">${esc(label)}</button>`;
  }

   function gapButton(ctx, a, b, label = '查看空档时段', sim) {
     const id = ctx.actions.push(() => {
       if(sim!=null){window.openWirelessGap(sim,a,b);return;}
       view.release();
      const pad = Math.min(30_000, Math.max(1000, (b-a)*.05));
      view.set(constrain((a+b)/2, b-a+2*pad));
      go('timeline');
    }) - 1;
    return `<button type="button" class="link" data-ins-action="${id}">${label}</button>`;
  }

  function noticeButton(ctx, pair, enabled) {
    const row = pair[enabled ? 4 : 3];
    return rowButton(ctx,'reporting',row,`${enabled ? '启' : '停'} ${clock(row[0])}`);
  }

  function paged(ctx, key, entries, render) {
    return paginate(ctx,key,entries.length,(start,end) => render(entries.slice(start,end)));
  }

  function paginate(ctx, key, count, renderPage) {
    const pages = Math.ceil(count / pageSize);
    const page = ctx.state.pages[key] = Math.min(ctx.state.pages[key] ?? 0, Math.max(0, pages - 1));
    const jump = pages > 2 ? `<label>跳至 <input type="number" inputmode="numeric" min="1" max="${pages}" value="${page+1}" data-ins-jump="${key}" data-ins-focus="${key}-jump"> 页</label>` : '';
    return renderPage(page * pageSize, Math.min(count,(page + 1) * pageSize)) + (pages > 1 ? `<div class="ins-pages"><span role="status">共 ${fmt(count)} 条 · ${fmt(page+1)} / ${fmt(pages)}</span>${jump}${[-1,1].map((step,i) => `<button type="button" class="plain" data-ins-page="${key}" data-step="${step}" data-ins-focus="${key}-${i}" ${step < 0 && !page || step > 0 && page + 1 === pages ? 'disabled' : ''}>${i ? '下一页' : '上一页'}</button>`).join('')}</div>` : '');
  }

  // Keep the frame responsive without scaling type or changing the axes when toggling series.
  function graph(label, path, ticks, xTicks) {
    return `<div class="ins-graph" role="img" aria-label="${esc(label)}"><div class="ins-y">${ticks.map(([y,x]) => `<span style="top:${y}%">${x}</span>`).join('')}</div><div class="ins-plot"><svg viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true">${ticks.map(([y]) => `<path d="M0 ${y}H1000" class="ins-gridline"/>`).join('')}${path}</svg></div><div class="ins-x">${xTicks.map(([x, text, align]) => `<span style="left:${x}%" class="ins-x-${align ?? 'mid'}">${esc(text)}</span>`).join('')}</div></div>`;
  }

  function performanceFrame(s) {
    return `<div class="title"><h3>${app().name}分析</h3></div>${region('scope')}
      <div class="ins-subtitle"><h4>RTT 分位与经验分布 ${hint('RTT 分位与经验分布',`按协议阶段汇总往返时延。${SourceTiming.text('flow')}`)}</h4></div>${region('rtt')}
      <fieldset class="ins-curves"><legend>ECDF 曲线</legend>${stages.map((k,i) => `<label class="ins-stage-${i}"><input type="checkbox" data-ins-curve="${i}" ${s.curves[i] ? 'checked' : ''}><i aria-hidden="true"></i>${k}</label>`).join('')}</fieldset>${region('ecdf')}
      <div class="ins-subtitle"><h4>可靠性与长尾</h4><label>摘要阶段 <select data-ins-select="stage" aria-label="可靠性与长尾阶段">${stages.map((k,i) => `<option value="${i}" ${i===s.stage?'selected':''}>${k}</option>`).join('')}</select></label></div>
      ${disclosure(s,'tail','延迟长尾',`RTT 达到 P95 的连接摘要。${SourceTiming.text('flow')}`)}
      ${disclosure(s,'reliability','重传、乱序与 ECN',`按摘要行统计，未报告不记为 0。${SourceTiming.text('flow')}`)}
      ${disclosure(s,'queues','SFA 队列延迟 · 不分摘要阶段',`按队列汇总排队时延。${SourceTiming.text('sfaq')}`)}`;
  }

  function rttGroups(a, b) {
    const all = selected('flow', a, b);
    return stages.map((stage, i) => {
      const flow = i ? all.filter(r => r[2] === stage) : all;
      const sorted = flow.map(r => [flowValue(r, 4), r]).filter(([v]) => v != null).sort((a,b) => a[0]-b[0]);
      const values = sorted.map(([v]) => v);
      return {flow, sorted, values};
    });
  }

  function ecdf(groups, curves) {
    const active = groups.filter((x,i) => curves[i] && x.values.length);
    if (!active.length) return note(curves.some(Boolean) ? '所选曲线没有有效 RTT。' : '选择至少一条曲线。');
    const all = groups[0].values;
    const start = Math.floor(Math.log10(all[0])), end = Math.max(start + 1, Math.ceil(Math.log10(all.at(-1))));
    const x = value => ((Math.log10(value) - start) / (end - start) * 1000).toFixed(3);
    const ticks = [[0,'100%'],[25,'75%'],[50,'50%'],[75,'25%'],[100,'0%']];
    const stride = Math.ceil((end-start)/4), labels = [[0, fmt(10**start), 'first']];
    for (let i = start + stride; i < end; i += stride) labels.push([(i-start)/(end-start)*100, fmt(10**i)]);
    labels.push([100, fmt(10**end), 'last']);
    const paths = groups.map(({values}, g) => {
      if (!curves[g] || !values.length) return '';
      let parts = ['M0 100'], i = 0;
      while (i < values.length) {
        const v = values[i++];
        while (values[i] === v) i++;
        parts.push(`H${x(v)}V${(100*(1-i/values.length)).toFixed(4)}`);
      }
      return `<path class="ins-curve ins-stage-${g}" data-ins-ecdf="${g}" d="${parts.join('')}H1000"/>`;
    }).join('');
    const legend = stages.flatMap((k,i) => curves[i] && groups[i].values.length ? [`${k} ${fmt(groups[i].values.length)} 条`] : []).join('，');
    const axes = 'RTT（ms，对数）· 不超过该时延的有效摘要占比';
    return graph(`${axes}。${legend}`, paths, ticks, labels) + note(axes);
  }

  function reliability(flow) {
    const fields = [['重传字节',13],['乱序字节',14],['ECN 发送',15],['ECN 确认',16],['ECN 标记',17],['ECN 丢失',18]];
    const entries = fields.map(([label,i]) => {
      const valid = flow.map(r => flowValue(r,i)).filter(x => x != null);
      const nonzero = valid.filter(x => x > 0).length;
      return [label, rate(nonzero, valid.length), fraction(valid.length, flow.length)];
    });
    const ecn = flow.filter(r => fields.slice(2).every(([,i]) => flowValue(r,i) != null)).length;
    return note(`ECN 四项同时有效 ${rate(ecn,flow.length)}`) +
      table('摘要重传、乱序与 ECN', ['字段','非零 / 有效行（占比）','有效 / 摘要总行'], entries) +
      note('仅为摘要行占比，不代表逐包丢包率或空口重传率。');
  }

  function queues(ctx, queueRows) {
    const groups = new Map();
    for (const r of queueRows) {
      const key = typeof r[1] === 'string' && r[1] ? r[1] : '未报告';
      if (!groups.has(key)) groups.set(key, {n:0, fields:[[],[],[]]});
      const g = groups.get(key); g.n++;
      g.fields.forEach((xs,i) => { if (nonnegative(r[5+i]) != null) xs.push(r); });
    }
    const entries = [...groups].sort(([a],[b]) => a.localeCompare(b)).map(([k,g]) => {
      const [mins, avgs, maxs] = g.fields;
      const low = mins.reduce((v,r) => Math.min(v,r[5]), Infinity);
      const avg = avgs.length ? avgs.reduce((v,r) => v+r[6],0)/avgs.length : null;
      const high = maxs.reduce((p,r) => !p || r[7]>p[7] ? r : p, null);
      return [esc(k),fmt(g.n),`${value(low)} · ${fmt(mins.length)} 行`,`${value(avg)} · ${fmt(avgs.length)} 行`,`${value(high?.[7])} · ${fmt(maxs.length)} 行`,high ? rowButton(ctx,'sfaq',high) : '—'];
    });
    return table('SFA 排队延迟', ['队列','报告行','最小值 ms','报告均值 ms','最大值 ms','最大值记录'], entries);
  }

  function performanceInsights(ctx, a, b) {
    if (!ctx.data) ctx.data = {groups:rttGroups(a,b), queues:selected('sfaq',a,b)};
    const {groups, queues:queueRows} = ctx.data, {stage,curves} = ctx.state;
    const {flow,sorted,values} = groups[stage];
    piece(ctx, 'scope', note(`${scopeText(a,b)} · 蜂窝路径连接摘要 · 全部含未标阶段`));
    piece(ctx, 'rtt', table('RTT 分协议阶段汇总', ['摘要阶段','有效 RTT / 摘要行','P50 ms','P90 ms','P95 ms','P99 ms'], groups.map(({flow,values},i) => [stages[i],fraction(values.length,flow.length),...[.5,.9,.95,.99].map(q => value(quantile(values,q)))])) +
      (groups[0].values.length ? note('仅为摘要统计，非协议性能对比') : ''));
    piece(ctx, 'ecdf', ecdf(groups,curves));
    const p95 = quantile(values,.95), count = p95 == null ? 0 : sorted.length - lower(sorted,p95);
    piece(ctx, 'tail', count ? note(`${stages[stage]} · ${rate(count,sorted.length)} RTT ≥ P95（${fmt(p95)} ms，含同值）`) +
      paginate(ctx,'tail',count,(start,end) => table('RTT 长尾摘要', ['RTT ms','日志时间','阶段','路径制式','进程代号'],
        sorted.slice(sorted.length-end,sorted.length-start).reverse().map(([v,r]) => [fmt(v), rowButton(ctx,'flow',r), esc(r[2] || '未标'), esc(r[1] || '—'), esc(r[21] || '—')]))) : note('当前摘要阶段没有有效 RTT。'));
    piece(ctx, 'reliability', reliability(flow));
    piece(ctx, 'queues', queues(ctx,queueRows));
  }

  function by(items, keyOf) {
    const index = new Map();
    for (const item of items) {
      const key = keyOf(item);
      if (!index.has(key)) index.set(key, []);
      index.get(key).push(item);
    }
    return index;
  }

  function lower(items, t, key = x => x[0], after = false) {
    let a = 0, b = items.length;
    while (a < b) {
      const m = (a+b) >>> 1;
      const value = key(items[m]);
      if (value < t || after && value === t) a = m + 1; else b = m;
    }
    return a;
  }

  const sortedTime = items => items.slice().sort((x,y) => x[0]-y[0]);
  const fine = r => knownSim(r[6]) && hasQmiMeasurement(r, 2, 6);
  // The reporting and screen tables normalize labels in source order. Retain
  // original boolean validation and use the corresponding table row for jumps.
  let switches, finePoints, pointsBySim, pauses;
  const reportingRows = () => switches ??= sortedTime(rows('reporting').flatMap((r,i) => {
    const enabled = raw.reporting?.[i]?.[2];
    return Number.isFinite(r[0]) && knownSim(r[1]) && typeof enabled === 'boolean' ? [[r[0],r[1],enabled,r]] : [];
  }));
  const pointSignal = () => finePoints ??= sortedTime(rows('radio').filter(r => Number.isFinite(r[0]) && fine(r)));
  const eventSim = r => eventSubscription(r[4]);

  function reportingIntervals(items) {
    const pairs = [];
    for (const [sim, notices] of by(items, r => r[1])) {
      let stop = null;
      for (let i = 0; i < notices.length;) {
        const [t,,enabled,firstRow] = notices[i++];
        let lastRow = firstRow;
        let conflict = false;
        while (notices[i]?.[0] === t) {
          if (notices[i][2] !== enabled) conflict = true;
          lastRow = notices[i++][3];
        }
        if (conflict) { stop = null; continue; }
        if (!enabled) stop = lastRow;
        else if (stop) { pairs.push([stop[0],t,sim,stop,firstRow]); stop = null; }
      }
    }
    return pairs;
  }

  function wirelessFrame(s) {
    const sims = [...new Set([...pointSignal().map(r => r[6]), ...rows('snap').map(r => r[13]), ...reportingRows().map(r => r[1]), ...rows('event').map(eventSim), ...rows('changes').map(switchSubscription)].filter(knownSim))].sort((a,b)=>a-b);
    const hasExtra = list('extraSignal').some(r => Number.isFinite(r[0]) && hasQmiMeasurement(r, 1, 4));
    return `<div class="title"><h3>${app().name}分析</h3><label>订阅 <select data-ins-select="sim" aria-label="${app().name}分析订阅"><option value="">全部订阅</option>${sims.map(sim => `<option value="${sim}" ${s.sim===sim?'selected':''}>${simText(sim)}</option>`).join('')}</select></label></div>${region('scope')}
      <div class="ins-subtitle"><h4>时间覆盖 ${hint('时间覆盖','选区内的记录与时长覆盖。通知及快照无固定周期。')}</h4></div>${region('coverage')}
      ${disclosure(s,'gaps','精细信号空档','',region('gap-evidence'))}
      ${disclosure(s,'cells','同订阅的频段 / 匿名小区组合')}
      ${disclosure(s,'events','近时事件关联','对照同订阅、同制式的最近小区快照（±2 秒）。事件和快照均无固定周期。')}
      <div class="ins-subtitle ins-extra-control"><label><input type="checkbox" data-ins-extra ${s.extra && hasExtra ? 'checked' : ''} ${hasExtra ? '' : 'disabled'}> 显示未标订阅信号${hasExtra ? '' : '（无可用记录）'}</label><select data-ins-select="field" aria-label="未标订阅信号指标" ${s.extra && hasExtra ? '' : 'hidden'}>${['RSRP','RSRQ','SNR'].map((k,i) => `<option value="${i}" ${i===s.field?'selected':''}>${k}</option>`).join('')}</select></div>${region('extra')}`;
  }

  function wirelessData(a, b) {
    const all = pointSignal(), reporting = reportingRows();
    pointsBySim ??= by(all,r=>r[6]);
    pauses ??= reportingIntervals(reporting);
    const fineRows = all.slice(lower(all,a),lower(all,b,undefined,true));
    const screen = selected('screen',a,b).filter(r=>r[1]!=null);
    const speed = Timeline.range(tracks.rx.records,a,b).map(p=>[p.t,p.end,p.r]);
    const history = ['histnr','lte816656','lte816657'].flatMap(k=>Timeline.range(tracks[k].records,a,b).map(p=>[p.t,p.end]));
    const events = selected('event',a,b).filter(r => !mirroredSwitchRows.has(r)).map(r => ({key:'event',r,sim:eventSim(r),rat:ratOf(r[2])}));
    const changes = selected('changes',a,b).filter(r => !mirroredSwitchRows.has(r)).map(r => ({key:'changes',r,sim:switchSubscription(r),rat:ratOf(r[2])}));
    return {fineRows, pointsBySim, reporting, pairs:pauses, screen, speed, history, events:events.concat(changes),
      snapshots:selected('snap',a,b), extra:selected('extraSignal',a,b)};
  }

  function union(spans, a, b) {
    const clipped = spans.filter(s => intersects(s,a,b)).map(([l,h]) => [Math.max(a,l),Math.min(b,h)]).sort((x,y)=>x[0]-y[0]);
    const merged = [];
    for (const [l,h] of clipped) {
      const last = merged.at(-1);
      if (!last || l > last[1]) merged.push([l,h]); else last[1] = Math.max(last[1],h);
    }
    return merged;
  }
  const duration = spans => spans.reduce((ms,[l,h]) => ms+h-l,0);

  function coverage(ctx, a, b, points, snaps, pairs, selectedSim) {
    const {data} = ctx;
    const sameSim = x => selectedSim == null || x === selectedSim;
    const notices = data.reporting.filter(r => sameSim(r[1]) && inRange(r[0],a,b));
    const screens = data.screen.filter(r => inRange(r[0],a,b));
     const x = t => a===b ? 500 : Math.max(0, Math.min(1000, (t-a)/(b-a)*1000));
    const marks = (times, kind) => {
      // Coalesce display marks in 1/1000-width columns; counts use original rows.
      const columns = [...new Set(times.map(t => Math.round(x(t))))];
      return columns.length ? `<path class="ins-marks ${kind}" d="${columns.map(p => `M${p} 2V12`).join('')}"/>` : '';
    };
    const spans = (merged, kind) => merged.length ? `<path class="ins-span ${kind}" d="${merged.map(([l,h]) => `M${x(l).toFixed(3)} 2H${x(h).toFixed(3)}V12H${x(l).toFixed(3)}Z`).join('')}"/>` : '';
    const lane = (name, content, summary, help) => `<div class="ins-lane"><span>${name}</span><svg viewBox="0 0 1000 14" preserveAspectRatio="none" aria-hidden="true">${content}</svg><span class="ins-lane-readout"><small>${summary}</small>${help}</span></div>`;
    const pointLane = (name, items, help) => lane(name, marks(items.map(r=>r[0]),''), `${fmt(items.length)} 点`, help);
    const intervalLane = (name, items, help) => {
      const extent = union(items,a,b);
      return lane(name, spans(extent,''), `${fmt(items.length)} 条 · ${esc(percent(duration(extent),b-a))}`, help);
    };
    const reportHelp = hint('上报开关',`停报时长限同订阅的停启配对。${SourceTiming.text('reporting','','',selectedSim)}`);
    const reportSims = !Array.isArray(raw.reporting) ? [] : selectedSim == null ? [...new Set([...notices.map(r=>r[1]),...pairs.map(r=>r[2])])] : [selectedSim];
    const reportLanes = reportSims.sort((a,b)=>a-b).map((sim,i) => {
      const n = notices.filter(r => r[1] === sim);
      const off = union(pairs.filter(r => r[2] === sim),a,b);
      return lane(`上报 · ${simText(sim)}`, spans(off,'ins-off')+marks(n.filter(r=>!r[2]).map(r=>r[0]),'ins-off')+marks(n.filter(r=>r[2]).map(r=>r[0]),'ins-on'),
        `${fmt(n.length)} 通知 · ${off.length ? `停报 ${esc(percent(duration(off),b-a))}` : '无配对区间'}`,i === 0 ? reportHelp : '');
    });
    const screenCalibration = [...new Set(screens.map(r => r[2]).filter(x => typeof x === 'string' && x.length))];
    const off = screens.filter(r=>r[1]==='非活动'), on = screens.filter(r=>r[1]==='活动');
    const screenMarks = marks(off.map(r=>r[0]),'ins-off') + marks(on.map(r=>r[0]),'ins-on');
    const screenLane = lane('屏幕通知',screenMarks, screens.length ? `${fmt(on.length)} 活动 / ${fmt(off.length)} 非活动` : Array.isArray(raw.screen) ? '选区无记录' : '来源未提供',
      hint('屏幕通知覆盖',`仅记录状态通知，不推算持续时间。${SourceTiming.text('screen')}`));
    const historySources = [
      ['NR','nrhist',tracks.histnr.records.length],
      ['LTE','ltehist',tracks.lte816656.records.length + tracks.lte816657.records.length]
    ].filter(([, , count]) => count > 0).map(([rat,src]) => [rat,SourceTiming.text(src)]);
    const historyTiming = new Set(historySources.map(([,timing]) => timing)).size < 2
      ? historySources[0]?.[1] ?? SourceTiming.text('nrhist')
      : historySources.map(([rat,timing]) => `${rat} ${timing.replace(/(?:，实际时长可变)?。$/, '')}`).join('；') + '。';
    const calibrationSummary = `屏幕校时：${esc(screenCalibration.slice(0,3).join(' / '))}`;
    return `<div class="ins-coverage" aria-label="按选区对齐的来源覆盖">
      ${pointLane('精细信号',points,hint('精细信号覆盖',`至少一项指标有效的已标订阅记录。${SourceTiming.text('radio','','',selectedSim)}`))}
      ${reportLanes.join('') || lane('上报开关','',Array.isArray(raw.reporting) ? '选区无配对或通知' : '来源未提供',reportHelp)}
      ${screenLane}${intervalLane('接口吞吐',data.speed,hint('接口吞吐覆盖',`原始区间覆盖。${SourceTiming.text('speed')}`))}
      ${pointLane('服务小区',snaps,hint('服务小区覆盖',SourceTiming.text('snap','','',selectedSim)))}${intervalLane('历史分档',data.history,hint('历史分档覆盖',`原始 NR / LTE 窗口。${historyTiming}`))}
      <div class="ins-coverage-axis"><time>${clock(a)}</time><time>${clock(b)}</time></div></div>` +
       `<ul class="ins-coverage-legend" aria-label="时间覆盖图例"><li class="ins-on">启动上报 / 屏幕活动</li><li class="ins-off">停止上报 / 屏幕非活动</li><li>占比按选区时长</li><li>吞吐、历史分档不分订阅</li></ul>` +
       (screenCalibration.length > 3 ? `<details class="ins-note"><summary>${calibrationSummary}（共 ${fmt(screenCalibration.length)} 种说明）</summary><p>${esc(screenCalibration.slice(3).join(' / '))}</p></details>`
         : screenCalibration.length ? note(`${calibrationSummary}。`) : '');
  }

  const hasTraffic = ([,,r]) => (nonnegative(r[2]) ?? 0) > 0 || (nonnegative(r[3]) ?? 0) > 0;

  function gapData(data, a, b) {
    const gaps = [], paired = by(data.pairs,r => r[2]), snaps = by(sortedTime(data.snapshots),r => r[13]);
    const screen = data.screen;
    const screenActive = [0];
    for (const r of screen) screenActive.push(screenActive.at(-1) + Number(r[1] === '活动'));
    const speed = data.speed, byEnd = speed.slice().sort((x,y) => x[1]-y[1]);
    const maxEnds = [];
    for (const [,end] of speed) maxEnds.push(Math.max(end,maxEnds.at(-1) ?? -Infinity));
    const pointBounds = (points,l,h,start,end) => [lower(points,l,undefined,l === start),lower(points,h,undefined,h !== end)];
    // Use consecutive valid timestamps from the full report; without both anchors
    // there is no measurable gap, even if the selected edge has no samples.
    for (const [sim, points] of data.pointsBySim) {
      const pairs = paired.get(sim) ?? [], snapshots = snaps.get(sim) ?? [];
      for (let i = Math.max(1,lower(points,a,undefined,true)); i < points.length; i++) {
        const start = points[i-1][0], end = points[i][0];
        if (start >= b) break;
        if (end-start <= minGap) continue;
        const l = Math.max(start,a), h = Math.min(end,b);
        const pairEnd = lower(pairs,h), pairStart = lower(pairs,l,r => r[1],true);
        const evidence = pairs.slice(pairStart,pairEnd);
        // Same-SIM pairs are chronological and nonoverlapping.
        const off = evidence.reduce((ms,[x,y]) => ms + Math.min(y,h) - Math.max(x,l),0);
        const [screenStart,screenEnd] = pointBounds(screen,l,h,start,end);
        const activeScreen = screenActive[screenEnd]-screenActive[screenStart];
        const [snapStart,snapEnd] = pointBounds(snapshots,l,h,start,end);
        const speedEnd = lower(speed,h), ended = lower(byEnd,l,r => r[1],true);
        let complete = 0, active = 0;
        // Only intervals starting in this gap can be complete. These start ranges
        // are disjoint across the gaps of a subscription, even when speeds overlap.
        for (let j = lower(speed,l); j < speedEnd; j++) {
          if (speed[j][1] > h) continue;
          complete++;
          if (hasTraffic(speed[j])) active++;
        }
        gaps.push({sim,l,h,left:points[i-1],right:points[i],off,evidence,
          screen,screenStart,screenEnd,activeScreen,snapshots,snapStart,snapEnd,
          speedStart:lower(maxEnds,l,x => x,true),speedEnd,traffic:speedEnd-ended,complete,active});
      }
    }
    gaps.sort((x,y) => (y.right[0]-y.left[0])-(x.right[0]-x.left[0]));
    return {gaps, speed};
  }

  function gapEvidence(ctx, g, speed) {
    if (!g) return '';
    const {l,h,left,right} = g, span = (a,b) => `${scopeText(a,b)} · ${seconds(b-a)}`;
    const delta = ms => `${ms > 0 ? '+' : ''}${fmt(ms)} ms`;
    const counts = [g.evidence.length,g.screenEnd-g.screenStart,g.snapEnd-g.snapStart,g.traffic];
    const active = ctx.gapSource ?? Math.max(0,counts.findIndex(n => n > 0));
    const sources = ['停启配对','屏幕通知','同 SIM 快照','接口吞吐区间'];
    const headings = [
      ['停止 → 启动','完整停报','选区内重合','停止−前测量 / 启动−后测量'],
      ['通知时间','状态','校时说明'],
      ['快照时间','制式 / 频段','匿名组合','批次标记'],
      ['接口原区间','选区内重合','区间分类','接收 / 发送字节']
    ];
    const browse = [
      (start,end) => g.evidence.slice(start,end).map(pair => [
        `${noticeButton(ctx,pair,false)} → ${noticeButton(ctx,pair,true)}`,seconds(pair[1]-pair[0]),
        span(Math.max(l,pair[0]),Math.min(h,pair[1])),`${delta(pair[0]-left[0])} / ${delta(pair[1]-right[0])}`
      ]),
      (start,end) => g.screen.slice(g.screenStart+start,g.screenStart+end).map(r => [rowButton(ctx,'screen',r),esc(r[1]),esc(r[2] || '—')]),
      (start,end) => g.snapshots.slice(g.snapStart+start,g.snapStart+end).map(r => [rowButton(ctx,'snap',r),`${esc(r[2] || '—')} / ${esc(r[3] || '—')}`,esc(r[1] || '—'),esc(r[15] || '—')]),
      (start,end) => {
        ctx.gapSpeed ??= speed.slice(g.speedStart,g.speedEnd).filter(([,y]) => y > l);
        return ctx.gapSpeed.slice(start,end).map(s => {
          const [x,y,r] = s;
          const kind = x < l || y > h ? '部分相交' : hasTraffic(s) ? '完整且有收发' : '完整，未见有收发';
          return [`${rowButton(ctx,'speed',r)} – ${clock(y)} · ${seconds(y-x)}`,span(Math.max(l,x),Math.min(h,y)),kind,`${value(nonnegative(r[2]))} / ${value(nonnegative(r[3]))}`];
        });
      }
    ];
    const supplied = [raw.reporting,raw.screen,raw.snap,raw.speed];
    const [source, description] = [
      ['reporting','同订阅停报和恢复通知。'],
      ['screen','屏幕活动状态通知。'],
      ['snap','同订阅的服务小区快照。'],
      ['speed','与空档重合的接口统计区间。']
    ][active];
    const clipped = l !== left[0] || h !== right[0];
    return `<section id="ins-gap-evidence" class="ins-gap-evidence" aria-labelledby="ins-gap-heading">
      <div class="ins-subtitle"><h4 id="ins-gap-heading" tabindex="-1">${simText(g.sim)} · 空档证据</h4><button type="button" class="plain" data-ins-close-gap>收起证据</button></div>
       ${note(`完整空档：${span(left[0],right[0])}${clipped ? ` · ${gapButton(ctx,left[0],right[0],'查看完整空档时段',g.sim)}<br>选区内空档：${span(l,h)}` : ''}`)}
      <div class="ins-gap-source"><label>证据来源 <select data-ins-select="gapSource" data-ins-focus="gap-source">${sources.map((label,i) => `<option value="${i}" ${i===active?'selected':''}>${label}（${Array.isArray(supplied[i]) ? fmt(counts[i]) : '来源未提供'}）</option>`).join('')}</select></label>${hint(sources[active],description+SourceTiming.text(source,'','',source === 'reporting' || source === 'snap' ? g.sim : null))}</div>
      ${counts[active] ? paginate(ctx,'gapEvidence',counts[active],(start,end) => table(`空档${sources[active]}`,headings[active],browse[active](start,end))) : note(Array.isArray(supplied[active]) ? '选区内空档没有符合条件的记录。' : '来源未提供。')}
    </section>`;
  }

  function gapAnalysis(ctx, a, b) {
    const {data,state} = ctx;
    const indexed = data.gapIndex ??= gapData(data,a,b);
    const gaps = state.sim == null ? indexed.gaps : indexed.gaps.filter(g => g.sim === state.sim);
    const active = gaps[ctx.gapIndex];
    const totals = [...by(gaps,g=>g.sim)].map(([sim,items]) => {
      const ms = items.reduce((n,g)=>n+(g.h-g.l),0), off = items.reduce((n,g)=>n+g.off,0);
      return `${simText(sim)} · 选区内空档 ${seconds(ms)} · ${off ? `与停报重合 ${seconds(off)}（${esc(percent(off,ms))}）` : '未见配对覆盖'}`;
    });
    const summary = note(`${fmt(gaps.length)} 段 · 同订阅测量间隔 &gt;60 秒 · 空档不表示断网`);
    piece(ctx,'gaps',summary + (gaps.length ? note(totals.join('<br>')) +
      paginate(ctx,'gaps',gaps.length,(start,end) => table('精细信号空档', ['订阅 / 定位','前 / 后测量','完整 / 选区内','停报（同 SIM）','屏幕活动 / 非活动通知','同 SIM 快照','吞吐 · 相交 / 完整 / 完整且有收发'], gaps.slice(start,end).map((g,i) => [
        `${simText(g.sim)}<br>${gapButton(ctx,g.l,g.h)}<br><button type="button" class="link" data-ins-gap="${start+i}" data-ins-focus="gap-${start+i}" aria-expanded="${g===active}"${g===active?' aria-controls="ins-gap-evidence"':''}>${g===active?'收起证据':'查看证据'}</button>`,
        `${rowButton(ctx,'radio',g.left)} / ${rowButton(ctx,'radio',g.right)}`,
        `${seconds(g.right[0]-g.left[0])} / ${seconds(g.h-g.l)}`,
        !Array.isArray(raw.reporting) ? '来源未提供' : g.off ? `${seconds(g.off)} · ${esc(percent(g.off,g.h-g.l))}<br>${fmt(g.evidence.length)} 对配对通知` : '未见配对覆盖',
        !Array.isArray(raw.screen) ? '来源未提供' : fraction(g.activeScreen,g.screenEnd-g.screenStart-g.activeScreen),
        fmt(g.snapEnd-g.snapStart), [g.traffic,g.complete,g.active].map(fmt).join(' / ')
      ]))) + note('选区内证据 · 屏幕、吞吐不分订阅') : ''));
    piece(ctx,'gap-evidence',gapEvidence(ctx,active,indexed.speed));
  }

  const cellKey = snapshotKey;
  const knownCell = knownSnapshot;

  function cellMatches(ctx, snaps, fineRows, sameSim) {
    const events = ctx.data.events.filter(e => sameSim(e.sim));
    const groups = new Map();
    // An incomplete or conflicting nearest same-SIM, same-RAT snapshot blocks
    // the join; a farther valid snapshot does not resolve that ambiguity.
    const keys = (sim, rat) => `${sim}/${rat}`;
    const candidates = new Map();
    for (const r of snaps) {
      // selected() sorts by time. Collapse equal timestamps once, retaining
      // ambiguity, so a burst need not be rescanned for each nearby signal.
      if (knownSim(r[13]) && ratOf(r[2])) {
        const key = keys(r[13],ratOf(r[2]));
        if (!candidates.has(key)) candidates.set(key,[]);
        const items = candidates.get(key), prev = items.at(-1);
        const uncertain = !knownCell(r) || snapshotConflict(r);
        if (prev?.row[0] === r[0]) prev.uncertain ||= uncertain || cellKey(r)!==cellKey(prev.row);
        else items.push({row:r,uncertain});
      }
      if (!knownCell(r)) continue;
      const key = cellKey(r);
      if (!groups.has(key)) groups.set(key,{r, snaps:0, conflicts:0, fine:0, power:[], events:0});
      const g = groups.get(key); g.snaps++; g.conflicts += Number(snapshotConflict(r));
    }
    function match(t, sim, rat) {
      const items = candidates.get(keys(sim,rat));
      if (!items) return {why:'无近时快照'};
      let best = null, delta = matchWindow, ambiguous = false;
      const at = lower(items,t,x=>x.row[0]);
      for (let i = Math.max(0,at-1); i <= at && i < items.length; i++) {
        const {row:r,uncertain} = items[i], d = Math.abs(r[0]-t);
        if (d > delta) continue;
        if (best == null || d < delta) { best = r; delta = d; ambiguous = uncertain; }
        else if (uncertain || cellKey(r) !== cellKey(best)) ambiguous = true;
      }
      if (ambiguous) return {why:'最近快照有歧义'};
      return best ? {g:groups.get(cellKey(best)), dt:best[0]-t, snap:best} : {why:'无近时快照'};
    }
    function join(items, decode, accept) {
      const stats = {eligible:0, matched:0, ambiguous:0};
      for (const item of items) {
        const [time,sim,rat] = decode(item);
        if (!knownSim(sim) || rat == null) continue;
        stats.eligible++;
        const {g,dt,snap,why} = match(time,sim,rat);
        if (g) { stats.matched++; accept(item,g,dt,snap); }
        else if (why === '最近快照有歧义') stats.ambiguous++;
      }
      return stats;
    }
    const signalStats = join(fineRows,r=>[r[0],r[6],ratOf(r[1])],(r,g)=>{
      g.fine++;
      const p = qmiRsrp(r[2]); if (p != null) g.power.push(p);
    });
    const links = [];
    const eventStats = join(events,e=>[e.r[0],e.sim,e.rat],(e,g,dt,snap)=>{ g.events++; links.push({...e,g,dt,snap}); });
    links.sort((a,b)=>b.r[0]-a.r[0]);
    const grouped = [...groups.values()].sort((a,b)=>a.r[13]-b.r[13] || b.snaps-a.snaps);
    return {sim:ctx.state.sim,events,grouped,links,signalStats,eventStats};
  }

  function cellAnalysis(ctx, snaps, fineRows, sameSim) {
    if (!ctx.data.matches || ctx.data.matches.sim !== ctx.state.sim) ctx.data.matches = cellMatches(ctx,snaps,fineRows,sameSim);
    const {events,grouped,links,signalStats,eventStats} = ctx.data.matches;
    const totals = (stats,n) => `已匹配 ${rate(stats.matched,stats.eligible)} · 订阅与制式明确 ${fraction(stats.eligible,n)} · 歧义 ${fmt(stats.ambiguous)}`;
    piece(ctx,'cells',note(`可分组快照 ${rate(grouped.reduce((n,g)=>n+g.snaps,0),snaps.length)}。精细信号：${totals(signalStats,fineRows.length)}。`) +
      paged(ctx,'cells',grouped, items => table('订阅、频段与匿名小区组合', ['订阅','制式 / 频段','匿名组合','快照行（冲突）','近时信号行','RSRP 中位 dBm（有效行）','近时事件行'], items.map(g=>[
        simText(g.r[13]), `${esc(g.r[2])} / ${esc(g.r[3])}`, esc(g.r[1]), `${fmt(g.snaps)}（${fmt(g.conflicts)}）`, fmt(g.fine), `${value(quantile(g.power.sort((a,b)=>a-b),.5))}（${fmt(g.power.length)}）`, fmt(g.events)
      ]))) + (grouped.length ? note('同订阅、同制式 ±2 秒 · 快照频次不能换算为驻留') : ''));
    piece(ctx,'events',note(`${totals(eventStats,events.length)}${links.length ? ' · 仅作时间对照' : ''}`) +
      paged(ctx,'events',links, items => table('同订阅近时事件', ['事件时间','事件','订阅','频段 / 匿名组合','快照时间','快照−事件 ms'], items.map(e=>[
        rowButton(ctx,e.key,e.r), esc(e.key==='changes' ? `${e.r[1]} → ${e.r[2]}` : e.r[1]==='制式切换' ? e.r[3] : e.r[1]), simText(e.sim), `${esc(e.g.r[3])} / ${esc(e.g.r[1])}`, rowButton(ctx,'snap',e.snap), `${e.dt>0?'+':''}${fmt(e.dt)}`
      ]))));
  }

  function extraPlot(points, field, a, b) {
    const key = ['rs','rq','sn'][field], label = ['RSRP (dBm)','RSRQ (dB)','SNR (dB)'][field];
    const read = field === 0 ? qmiRsrp : radioValue;
    const values = points.map(r=>[r[0],read(r[field+1])]).filter(([,v])=>v != null);
    const help = hint(`未标订阅 ${label}`,SourceTiming.text('extraSignal',key,'NR'));
    if (!values.length) return note(`未标订阅 · 选区没有有效 ${label}。${help}`);
    let lo = Infinity, hi = -Infinity;
    for (const [,v] of values) { lo = Math.min(lo,v); hi = Math.max(hi,v); }
    if (lo === hi) { lo -= 1; hi += 1; }
    const pixels = new Set();
     for (const [t,v] of values) pixels.add(`${a===b ? 500 : Math.round((t-a)/(b-a)*1000)} ${Math.round(98-(v-lo)/(hi-lo)*96)}`);
    const path = `<path class="ins-scatter" d="${[...pixels].map(p=>`M${p}h.01`).join('')}"/>`;
    return graph(`未标订阅 ${label} 时间散点，有效 ${fmt(values.length)} 条`,path,[[2,fmt(hi)],[50,fmt((lo+hi)/2)],[98,fmt(lo)]],[[0,clock(a),'first'],[100,clock(b),'last']]) +
      note(`${label} · ${fmt(values.length)} 条有效点 ${help} · 仅供参考，不计入诊断`);
  }

  function wirelessInsights(ctx, a, b) {
    if (!ctx.data) ctx.data = wirelessData(a,b);
    const {data,state} = ctx, {sim,field} = state;
    const sameSim = x => sim == null || x === sim;
    const points = data.fineRows.filter(r=>sameSim(r[6]) && inRange(r[0],a,b));
    const snaps = data.snapshots.filter(r=>sameSim(r[13]));
    const pairs = data.pairs.filter(r=>sameSim(r[2]) && intersects(r,a,b));
    const radioTiming = SourceTiming.text('radio','','',sim);
    setHelp(ctx.root.querySelector('[data-ins-help="gaps"]'),'精细信号空档',`有前后测量的信号空档。${radioTiming}`);
    setHelp(ctx.root.querySelector('[data-ins-help="cells"]'),'同订阅的频段 / 匿名小区组合',`小区快照和近时信号、事件。快照与事件无固定周期。${radioTiming}`);
    piece(ctx,'scope',note(`${scopeText(a,b)} · 精细信号：CommCenter NAS`));
    piece(ctx,'coverage',coverage(ctx,a,b,points,snaps,pairs,sim));
    gapAnalysis(ctx,a,b);
    cellAnalysis(ctx,snaps,points,sameSim);
    const extra = ctx.root.querySelector('[data-ins-extra]');
    const show = state.extra && !extra.disabled;
    ctx.root.querySelector('[data-ins-select="field"]').hidden = !show;
    piece(ctx,'extra',show ? extraPlot(data.extra,field,a,b) : '');
  }

  function clearGap(ctx) {
    ctx.gapIndex = ctx.gapSource = ctx.gapSpeed = null;
    delete ctx.state.pages.gapEvidence;
  }

  function initialize(root, state) {
    const ctx = {root,state,html:{},actions:[],data:null};
    root.innerHTML = route === 'wireless' ? wirelessFrame(state) : performanceFrame(state);
    root.addEventListener('toggle', e => {
      const key = e.target.dataset?.insOpen;
      if (key) state.open[key] = e.target.open;
    },true);
    root.addEventListener('keydown', e => {
      if (e.target.dataset.insJump && e.key==='Enter') {
        e.preventDefault();
        e.target.dispatchEvent(new Event('change',{bubbles:true}));
      }
    });
    root.addEventListener('change', e => {
      const {insCurve,insSelect,insJump} = e.target.dataset;
      if (insJump) {
        const page = e.target.valueAsNumber;
        if (!Number.isInteger(page) || page<1 || page>Number(e.target.max)) {
          e.target.value = state.pages[insJump]+1;
          return;
        }
        if (state.pages[insJump]===page-1) return;
        if (insJump==='gaps') clearGap(ctx);
        state.pages[insJump]=page-1;
      } else if (insCurve != null) state.curves[+insCurve] = e.target.checked;
      else if (e.target.hasAttribute('data-ins-extra')) state.extra = e.target.checked;
      else if (insSelect === 'gapSource') {
        ctx.gapSource = +e.target.value;
        delete state.pages.gapEvidence;
      } else if (insSelect) {
        state[insSelect] = e.target.value === '' ? null : +e.target.value;
        if (insSelect === 'stage') delete state.pages.tail;
        if (insSelect === 'sim') { state.pages = {}; clearGap(ctx); }
      } else return;
      ctx.dirty = true;
      window.renderInsights();
    });
    root.addEventListener('click', e => {
      const button = e.target.closest('button');
      if (!button) return;
      const {insAction,insPage,insGap,insCloseGap,step} = button.dataset;
      if (insGap != null || insCloseGap != null) {
        const old = ctx.gapIndex, open = insGap != null && +insGap !== old;
        clearGap(ctx);
        if (open) ctx.gapIndex = +insGap;
        ctx.dirty = true;
        window.renderInsights();
        if (open) root.querySelector('#ins-gap-heading')?.focus();
        else root.querySelector(`[data-ins-gap="${old}"]`)?.focus();
      } else if (insAction != null) ctx.actions[+insAction]?.();
      else if (insPage) {
        if (insPage === 'gaps') clearGap(ctx);
        state.pages[insPage] += +step;
        ctx.dirty = true;
        window.renderInsights();
      }
    });
    mounted.set(root,ctx);
    return ctx;
  }

   window.openWirelessGap = (sim, start, end) => {
     if (!knownSim(sim) || !Number.isFinite(start) || !Number.isFinite(end) || end-start<=minGap) return;
     const records=signalCoverage(sim)?.records;
     if(!records||[start,end].some(t=>records[lowerTime(records,t)]?.t!==t))return;
     const showGap=() => {
       if (route !== 'wireless' || !view) return;
       view.release();
       switchCoverage('sim:'+sim,[start,end]);
       const root = $('insights'), chooser = root.querySelector('[data-ins-select="sim"]');
      chooser.value = String(sim);
      chooser.dispatchEvent(new Event('change',{bubbles:true}));
      root.querySelector('[data-ins-open="gaps"]').open = true;
       root.querySelector('[data-ins-gap="0"]')?.click();
       go('insights');
     };
     if(route==='wireless')showGap();
     else{destination=showGap;location.hash='wireless'}
   };

  window.renderInsights = function renderInsights() {
    if (route === 'diagnostics') {
      if (typeof renderFailureReview === 'function') renderFailureReview();
      return;
    }
    if (route !== 'wireless' && route !== 'performance') return;
    const root = document.getElementById('insights'), page = current();
    if (!root || !page) return;
    const a = view?.a ?? page.range?.[0], b = view?.b ?? page.range?.[1];
     if (!Number.isFinite(a) || !Number.isFinite(b)) {
       root.innerHTML=note('此页没有可用于选区分析的有效记录。');return;
     }
    const state = page.p1Insights ??= {stage:0, curves:[true,true,true,true], sim:null, extra:false, field:0, open:{}, pages:{}};
    const ctx = mounted.get(root) ?? initialize(root,state);
    if (a !== ctx.a || b !== ctx.b) {
      Object.assign(ctx,{a,b,data:null,dirty:true});
      state.pages = {};
      clearGap(ctx);
    }
    if (!ctx.dirty) return;
    ctx.dirty = false;
    ctx.actions.length = 0;
    if (route === 'performance') performanceInsights(ctx,a,b);
    else wirelessInsights(ctx,a,b);
  };
})();
