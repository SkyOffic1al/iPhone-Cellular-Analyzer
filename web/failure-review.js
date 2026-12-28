// All context below is based on observed records, never a synthetic outage interval.
function renderFailureReview() {
  const root = $('insights');
  if (!root || route !== 'diagnostics') return;
  const saved = current().review || (current().review = { category:'', page:0, all:false });
  const scope = saved.all ? 'all' : `${view.a}:${view.b}`;
  if (saved.scope !== scope) { saved.scope = scope; saved.page = 0; }
  const signature = JSON.stringify([scope, saved.category, saved.page]);
  if (root.dataset.review === signature) return;
  root.dataset.review = signature;
  const pack = rows('failures');
  const events = saved.all ? pack : pack.filter(r=>visible(r[0],view.a,view.b));
  const groups = new Map();
  for (const row of events) groups.set(row[2], (groups.get(row[2]) || 0) + 1);
  const categories = [...new Set(pack.map(r=>r[2]))].sort();
  const filtered = saved.category ? events.filter(r=>r[2]===saved.category) : events;
  const pageSize = 8, pages = Math.max(1,Math.ceil(filtered.length/pageSize));
  saved.page = Math.min(saved.page,pages-1);
  const list = filtered.slice(saved.page*pageSize, (saved.page+1)*pageSize);
  const detail = (k,label) => `<button class="link" data-review-table="${k}">${label} · ${fmt(rows(k).length)} ${ic('right',12)}</button>`;
  const totals = ['reporting','screen','extraSignal','failures'].map(k=>detail(k,D[k][0]));
  const rowHtml = list.map(([t,sim,kind,description,source,code],i)=>`<tr>
    <td><button type="button" class="stamp" data-review-event="${i}" title="在时间线中查看前后各 15 秒">${clock(t)}</button></td>
    <td>${esc(sim??'—')}</td><td>${esc(kind)}</td><td>${esc(description)}</td>
    <td>${esc(source)}</td><td>${esc(code??'—')}</td></tr>`).join('');
  const empty = pack.length ? '此范围或分类下没有对应通知。' : '此诊断包未读到支持的异常通知，无法据此排除故障。';
  root.innerHTML=`<div class="review">
    <div class="title"><h3>异常通知核查 ${hint('异常通知',sourceHelp('failures'))}</h3>
      <div class="flex"><select id="reviewRange" aria-label="异常核查时间范围"><option>当前选区</option><option ${saved.all?'selected':''}>整份诊断</option></select>
      <select id="reviewCategory" aria-label="异常通知分类"><option value="">全部类别 · ${fmt(events.length)}</option>
      ${categories.map((key,i)=>`<option value="${i}" ${key===saved.category?'selected':''}>${esc(key)} · ${fmt(groups.get(key)||0)}</option>`).join('')}</select></div>
    </div>
    <p class="muted">${saved.all?'整份诊断':view.domain?`${clock(view.a)} – ${clock(view.b)}`:'没有可选时段'} · ${fmt(filtered.length)} 条通知。异常通知不等于断网。</p>
    ${list.length?`<div class="review-grid" tabindex="0" role="region" aria-label="异常通知列表"><table><thead><tr>${D.failures[1].map(h=>`<th scope="col">${esc(h)}</th>`).join('')}</tr></thead><tbody>${rowHtml}</tbody></table></div>
    <div class="pager"><button id="reviewPrev" ${!saved.page?'disabled':''}>上一页</button>${saved.page+1} / ${pages}<button id="reviewNext" ${saved.page===pages-1?'disabled':''}>下一页</button></div>`:`<p class="muted">${empty}</p>`}
    <div class="review-links"><span>整包明细</span>${totals.join('')}</div></div>`;
  const redraw=()=>{saved.page=0;renderFailureReview()};
  $('reviewRange').onchange=e=>{saved.all=e.target.selectedIndex===1;redraw()};
  $('reviewCategory').onchange=e=>{saved.category=categories[e.target.selectedIndex-1]||'';redraw()};
  if(list.length){
    $('reviewPrev').onclick=()=>{saved.page--;renderFailureReview()};
    $('reviewNext').onclick=()=>{saved.page++;renderFailureReview()};
  }
  root.querySelectorAll('[data-review-table]').forEach(el=>el.onclick=()=>browseUnit(el.dataset.reviewTable));
  root.querySelectorAll('[data-review-event]').forEach(el=>el.onclick=()=>{
    const row=list[Number(el.dataset.reviewEvent)];
    focusRecord('failures',tracks.failures.byRow.get(row),{width:30000,allowCoverage:true});
  });
}
