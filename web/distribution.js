/* Selected-range plots. The statistics and weights themselves are owned by app.js. */
const enhanceDistribution = (() => {
  const choices = new WeakMap();
  const summaries = new WeakMap();
  const interactions = new WeakMap();
  const pairs = {
    'rs-sn': ['rs', 'sn'],
    'rs-rq': ['rs', 'rq'],
    'rq-sn': ['rq', 'sn'],
  };
  const names = {rs: 'RSRP', rq: 'RSRQ', sn: 'SNR'};
  const share = (part, total) => total ? 100 * part / total : 0;
  const exact = value => String(value);
  const percent = value => `${value !== 0 && value < .01 ? Number(value.toPrecision(2)) : +value.toFixed(2)}%`;
  const title = (name, unit) => unit ? `${name} (${unit})` : name;
  const bounded = (value, min, max) => Math.min(max, Math.max(min, value));

  function tickText(value) {
    const magnitude = Math.abs(value);
    if (magnitude >= 1e12 || magnitude > 0 && magnitude < .001) return value.toExponential(1).replace('.0e', 'e');
    if (magnitude >= 1e9) return `${+((value / 1e9).toPrecision(4))}G`;
    if (magnitude >= 1e6) return `${+((value / 1e6).toPrecision(4))}M`;
    if (magnitude >= 1e4) return `${+((value / 1e3).toPrecision(4))}k`;
    return String(+value.toPrecision(5));
  }

  function tickLabels(values) {
    const labels = values.map(tickText);
    return new Set(labels).size === labels.length ? labels : values.map(exact);
  }

  // Right-edge lookup for both half-open bins and right-continuous ECDF steps.
  function upperBound(list, value, read = x => x) {
    let low = 0, high = list.length;
    while (low < high) {
      const mid = (low + high) >>> 1;
      if (read(list[mid]) <= value) low = mid + 1;
      else high = mid;
    }
    return low;
  }

  function summarize(data) {
    if (summaries.has(data)) return summaries.get(data);
    const groups = [];
    let sum = 0;
    for (const {v, weight} of data.entries) {
      sum += weight;
      const last = groups.at(-1);
      if (last?.v === v) {
        last.weight += weight;
        last.count++;
        last.sum = sum;
      } else groups.push({v, weight, count: 1, sum});
    }
    const zero = groups.find(g => g.v === 0);
    const firstPositive = groups.find(g => g.v > 0)?.v;
    const negative = groups[0]?.v < 0;
    const max = groups.at(-1)?.v;
    const p90 = data.weighted ? weightedQuantile(data.entries, data.weight, .9) : quantile(data.values, .9);
    // If zero mass reaches P90 but there are positive readings, start the right tail at the first positive reading.
    const cutoff = p90 === 0 && firstPositive !== undefined ? firstPositive : p90;
    const result = {
      groups, zero, firstPositive, max, p90, cutoff,
      logAllowed: !negative && firstPositive !== undefined,
      tailAllowed: groups.length > 1,
    };
    summaries.set(data, result);
    return result;
  }

  function niceStep(target) {
    if (!(target > 0)) return 1;
    const exp = Math.floor(Math.log10(target));
    const mantissas = [1, 2, 2.5, 5, 10];
    const steps = mantissas.map(n => Number(`${n}e${exp}`));
    return steps.find(step => step >= target) || steps.at(-1);
  }

  function linearEdges(min, max, step) {
    const edges = [];
    // Normalizing the products avoids e.g. assigning a recorded 0.3 to [0.2, 0.30000000000000004).
    const edge = index => +(index * step).toPrecision(15);
    let index = Math.floor(min / step);
    if (edge(index + 1) <= min) index++;
    if (edge(index) > min) index--;
    for (let i = index; i <= index + 64; i++) {
      const v = edge(i);
      if (edges.length && v <= edges.at(-1)) break;
      edges.push(v);
      if (v > max) return edges;
    }
    // Very large offsets with tiny separations can exceed the rounded edge precision.
    return [min, max + Math.max(step, Math.abs(max) * Number.EPSILON)];
  }

  function logEdges(min, max) {
    const edges = [];
    for (let power = Math.floor(Math.log10(min)) - 1; power <= Math.ceil(Math.log10(max)) + 1; power++) {
      for (const mantissa of [1, 2, 5]) {
        const v = Number(`${mantissa}e${power}`);
        if (v <= 0 || !Number.isFinite(v) || v <= edges.at(-1)) continue;
        if (v <= min) edges[0] = v;
        else edges.push(v);
        if (v > max && edges.length > 1) return edges;
      }
    }
    return edges.length > 1 ? edges : [min, max];
  }

  function makeView(data, summary, choice) {
    const {groups, max, firstPositive} = summary;
    const tail = choice.scope === 'tail' && summary.tailAllowed;
    const automatic = choice.scale !== 'linear' && choice.scale !== 'log';
    const automaticLog = summary.logAllowed && Math.log10(max) - Math.log10(firstPositive) >= 2;
    const log = summary.logAllowed && (choice.scale === 'log' || automatic && automaticLog);
    if (!groups.length) return {groups, log, tail};
    const cut = tail ? summary.cutoff : groups[0].v;
    const start = log ? Math.max(cut, firstPositive) : cut;
    const previous = upperBound(groups, start, g => g.v);
    const index = previous && groups[previous - 1].v === start ? previous - 1 : previous;
    const shown = groups.slice(index);
    const below = groups[index - 1]?.sum || 0;
    const points = data.entries.length <= 12;
    const singular = start === max;
    const nominal = singular ? (Math.abs(max) / 10 || 1) : (max - start) / 16;
    const step = niceStep(nominal);
    const edges = log ? logEdges(start, max) : linearEdges(start, max, step);
    // Start the cropped plot at the actual cutoff, not the earlier edge of its first bin.
    let low = tail ? start : edges[0], high = edges.at(-1);
    if (singular && !tail) {
      low = log ? start / 2 : start - step;
      high = log ? start * 2 : start + step;
    }
    const bins = edges.slice(1).map((right, i) => ({left: Math.max(edges[i], low), right, weight: 0}));
    for (const g of shown) {
      if (g.v === 0) continue;
      const bin = bounded(upperBound(edges, g.v) - 1, 0, bins.length - 1);
      bins[bin].weight += g.weight;
    }
    return {groups: shown, low, high, bins, log, tail, start, below, points};
  }

  function paint(canvas) {
    const {c, w, h} = surface(canvas);
    const css = getComputedStyle(canvas);
    const color = key => css.getPropertyValue(`--dist-${key}`).trim();
    c.font = '12px "Segoe UI", sans-serif';
    c.textBaseline = 'middle';
    return {c, w, h, color};
  }

  function tickValues(min, max, target) {
    const step = niceStep((max - min) / Math.max(1, target));
    const edges = linearEdges(min, max, step);
    return edges.filter(v => v >= min && v <= max);
  }

  function axes(scene, domain, xName, yName, gridTicks, suffix = '', xTicks) {
    const {c, w, h, color} = scene;
    const {low, high, log, bottom = 0, top = 1} = domain;
    const right = w - 24, floor = h - 46, ceiling = 13;
    const yLabels = tickLabels(gridTicks).map(t => t + suffix);
    const left = Math.max(47, ...yLabels.map(label => c.measureText(label).width + (yName ? 25 : 10)));
    if (!(right > left && floor > ceiling)) return null;
    const transform = log ? Math.log10 : x => x;
    const a = transform(low), b = transform(high);
    const x = value => left + (transform(value) - a) * (right - left) / (b - a);
    const invertX = px => {
      const ratio = bounded((px - left) / (right - left), 0, 1);
      return ratio === 0 ? low : ratio === 1 ? high : log ? 10 ** (a + ratio * (b - a)) : low + ratio * (high - low);
    };
    const y = value => floor - (value - bottom) * (floor - ceiling) / (top - bottom);
    c.textAlign = 'right';
    for (const [i, value] of gridTicks.entries()) {
      c.fillStyle = color('grid');
      c.fillRect(left, Math.round(y(value)) + .5, right - left, 1);
      c.fillStyle = color('tick');
      c.fillText(yLabels[i], left - 7, y(value));
    }
    c.fillStyle = color('axis');
    c.fillRect(left, ceiling, 1, floor - ceiling);
    c.fillRect(left, floor, right - left, 1);
    let ticks = xTicks ?? (log ? logEdges(low, high) : tickValues(low, high, (right - left) / 62));
    ticks = ticks.filter(v => v >= low && v <= high);
    if (log && ticks.length > (right - left) / 42) {
      const decades = ticks.filter(v => Math.abs(Math.log10(v) - Math.round(Math.log10(v))) < 1e-8);
      if (decades.length) ticks = decades;
    }
    if (!ticks.length) ticks = [low, high];
    let previousEnd = -8;
    c.textAlign = 'center';
    const xLabels = tickLabels(ticks);
    for (const [i, value] of ticks.entries()) {
      const text = xLabels[i], width = c.measureText(text).width;
      const xx = x(value), at = bounded(xx, width / 2 + 2, w - width / 2 - 2);
      if (at - width / 2 < previousEnd + 8) continue;
      c.fillStyle = color('axis');
      c.fillRect(Math.round(xx), floor, 1, 4);
      c.fillStyle = color('tick');
      c.fillText(text, at, floor + 15);
      previousEnd = at + width / 2;
    }
    c.fillStyle = color('tick');
    c.fillText(xName, (left + right) / 2, h - 9, right - left);
    if (yName) {
      c.save();
      c.translate(10, (ceiling + floor) / 2);
      c.rotate(-Math.PI / 2);
      c.fillText(yName, 0, 0, floor - ceiling);
      c.restore();
    }
    return {x, y, invertX, left, right, floor, ceiling};
  }

  function dot(c, x, y, radius, color) {
    c.fillStyle = color;
    c.beginPath();
    c.arc(x, y, radius, 0, 2 * Math.PI);
    c.fill();
  }

  const setText = (node, text) => { if (node.textContent !== text) node.textContent = text; };

  function interaction(canvas, label, readout, items, describe, hit, idleReadout = '') {
    const write = text => setText(readout, text);
    canvas.setAttribute('aria-label', label + '；方向键查看读数');
    canvas.tabIndex = items.length ? 0 : -1;
    if (!interactions.has(canvas)) interactions.set(canvas, {index: 0});
    const active = interactions.get(canvas);
    active.index = bounded(active.index, 0, Math.max(items.length - 1, 0));
    canvas.onpointermove = canvas.onclick = event => {
      const rect = canvas.getBoundingClientRect();
      write(hit(event.clientX - rect.left, (event.clientY ?? rect.top) - rect.top));
    };
    canvas.onpointerleave = () => { if (document.activeElement !== canvas) write(idleReadout); };
    canvas.onfocus = () => { if (items.length) write(describe(items[active.index])); };
    canvas.onblur = () => write(idleReadout);
    canvas.onkeydown = event => {
      if (!items.length || !['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End'].includes(event.key)) return;
      event.preventDefault();
      if (event.key === 'Home') active.index = 0;
      else if (event.key === 'End') active.index = items.length - 1;
      else active.index = bounded(active.index + (event.key === 'ArrowRight' || event.key === 'ArrowUp' ? 1 : -1), 0, items.length - 1);
      write(describe(items[active.index]));
    };
  }

  function blank(canvas, scene, text) {
    const {c, w, h, color} = scene;
    c.fillStyle = color('tick');
    c.textAlign = 'center';
    c.fillText(text, w / 2, h / 2, Math.max(1, w - 20));
    canvas.tabIndex = -1;
    canvas.setAttribute('aria-label', text);
    canvas.onpointermove = canvas.onpointerleave = canvas.onclick = canvas.onfocus = canvas.onblur = canvas.onkeydown = null;
  }

  function drawHistogram(canvas, data, model, readout, amount) {
    const scene = paint(canvas), {c, color} = scene;
    const dots = model.groups.filter(g => g.v !== 0);
    if (!dots.length) {
      blank(canvas, scene, data.entries.length ? '当前视图无非零样本' : '此选区没有有效测量');
      return;
    }
    const peak = Math.max(0, ...model.bins.map(bin => share(bin.weight, data.weight)));
    const step = niceStep(peak / 4), top = Math.min(100, step * Math.ceil(peak / step));
    const ticks = model.points ? [] : tickValues(0, top, 4);
    const geom = axes(scene, {...model, top: model.points ? 1 : top}, title(data.r.name, data.r.unit), '', ticks, '%');
    if (!geom) return;
    const {x, y, invertX, floor, ceiling} = geom;
    const unit = data.r.unit;
    const interval = bin => `[${exact(bin.left)}, ${exact(bin.right)}) ${unit}${bin.left <= 0 && bin.right > 0 ? '（不含 0）' : ''} · ${amount(bin.weight)}`;
    const reading = g => `${exact(g.v)} ${unit} · ${amount(g.weight)}${data.weighted ? ` · ${g.count} 条区间` : ''}`;
    if (model.points) {
      c.fillStyle = color('grid');
      c.fillRect(geom.left, floor - 18, geom.right - geom.left, 1);
      for (const g of dots) {
        const spacing = Math.min(9, (floor - ceiling - 22) / Math.max(1, g.count - 1));
        for (let i = 0; i < g.count; i++) dot(c, x(g.v), floor - 18 - spacing * i, 3.5, color('bin'));
      }
      interaction(canvas, '非零样本点图', readout, dots, reading, px => {
        const following = upperBound(dots, invertX(px), g => g.v);
        const a = dots[following - 1], b = dots[following];
        return reading(!a || b && Math.abs(px - x(b.v)) < Math.abs(px - x(a.v)) ? b : a);
      });
    } else {
      c.fillStyle = color('bin');
      for (const bin of model.bins) {
        if (!bin.weight) continue;
        const left = x(bin.left), width = x(bin.right) - left;
        const yValue = y(share(bin.weight, data.weight));
        c.fillRect(left + Math.min(.5, width / 4), yValue, Math.max(.5, width - 1), floor - yValue);
        if (floor - yValue < 1) c.fillRect(left + width / 2 - .5, yValue - 1, 1, 1);
      }
      interaction(canvas, '非零分档直方图', readout, model.bins, interval, px => {
        // Use the plotted pixel edges so a boundary, including the first tail bin, belongs to the right bin.
        const i = bounded(upperBound(model.bins, px, bin => x(bin.left)) - 1, 0, model.bins.length - 1);
        return interval(model.bins[i]);
      });
    }
  }

  function drawEcdf(canvas, data, model, readout, amount) {
    const scene = paint(canvas), {c, color} = scene;
    if (!model.groups.length) return blank(canvas, scene, '此选区没有有效测量');
    const geom = axes(scene, {...model, top: 100}, title(data.r.name, data.r.unit), '', [0, 25, 50, 75, 100], '%');
    if (!geom) return;
    const {x, y, invertX, left, right} = geom;
    const shareY = sum => y(bounded(share(sum, data.weight), 0, 100));
    c.beginPath();
    let accumulated = model.below;
    c.moveTo(left, shareY(accumulated));
    for (const g of model.groups) {
      c.lineTo(x(g.v), shareY(accumulated));
      accumulated = g.sum;
      c.lineTo(x(g.v), shareY(accumulated));
    }
    c.lineTo(right, shareY(accumulated));
    c.strokeStyle = color('cdf');
    c.lineWidth = 2;
    c.stroke();
    if (model.points) for (const g of model.groups) dot(c, x(g.v), shareY(g.sum), 3, color('cdf'));
    const reading = (value, sum) => `≤ ${exact(value)} ${data.r.unit} · ${amount(sum)}`;
    interaction(canvas, '经验累积分布', readout, model.groups, g => reading(g.v, g.sum), px => {
      const clampedX = bounded(px, left, right);
      const index = upperBound(model.groups, clampedX, g => x(g.v)) - 1;
      const g = model.groups[index];
      // The inverse of a log transform can round back above or below a coincident step.
      if (g && Math.abs(x(g.v) - clampedX) < 1e-8) return reading(g.v, g.sum);
      const next = model.groups[index + 1];
      const rawThreshold = invertX(clampedX);
      const rounded = +rawThreshold.toPrecision(7);
      const safe = rounded >= model.low && rounded <= model.high && (!g || rounded >= g.v) && (!next || rounded < next.v);
      const threshold = safe ? rounded : rawThreshold;
      return reading(threshold, g?.sum ?? model.below);
    });
  }

  function jointGroups(pair, rat) {
    const [a, b] = pairs[pair];
    const groups = new Map();
    let count = 0, minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    // Lookup by the original row's identity; identical timestamps or other SIMs never fill missing fields.
    for (const p of rangeValues(a)) {
      if (p.r[1] !== rat) continue;
      const y = tracks[b].byRow.get(p.r)?.v;
      if (y == null) continue;
      const x = p.v, key = `${x},${y}`;
      const existing = groups.get(key);
      if (existing) existing.count++;
      else groups.set(key, {x, y, count: 1});
      count++;
      minX = Math.min(minX, x);
      maxX = Math.max(maxX, x);
      minY = Math.min(minY, y);
      maxY = Math.max(maxY, y);
    }
    return {groups: [...groups.values()], count, minX, maxX, minY, maxY};
  }

  function jointAxis(min, max, target, points) {
    if (points) {
      const padding = Math.max(.5, (max - min) * .06);
      return {min: min - padding, max: max + padding};
    }
    const step = Math.max(2, niceStep((max - min) / target));
    const edges = linearEdges(min, max, step);
    return {min: edges[0], max: edges.at(-1), step, edges};
  }

  function makeCells(groups, xAxis, yAxis) {
    const cells = new Map();
    for (const g of groups) {
      const i = upperBound(xAxis.edges, g.x) - 1, j = upperBound(yAxis.edges, g.y) - 1;
      const key = `${i},${j}`, existing = cells.get(key);
      if (existing) existing.count += g.count;
      else cells.set(key, {i, j, count: g.count});
    }
    return cells;
  }

  function drawJoint(canvas, pair, joint, rat) {
    const scene = paint(canvas), {c, w, color} = scene;
    const [a, b] = pairs[pair], xn = names[a], yn = names[b], xu = tracks[a].unit, yu = tracks[b].unit;
    const {groups, count, minX, maxX, minY, maxY} = joint;
    const readout = $('heatLabel'), legend = $('dist-legend');
    const clearLegend = () => {
      if (legend.children.length) legend.replaceChildren();
      delete legend.dataset.markup;
    };
    const points = count <= 20 || groups.length <= 6;
    const scope = `${rat} · ${count.toLocaleString('zh-CN')} 条有效配对`;
    if (!count) {
      setText(readout, scope);
      clearLegend();
      return blank(canvas, scene, '此制式在选区内没有有效配对');
    }
    const xa = jointAxis(minX, maxX, w < 360 ? 8 : 13, points), ya = jointAxis(minY, maxY, 8, points);
    const geom = axes(scene, {low: xa.min, high: xa.max, bottom: ya.min, top: ya.max}, title(xn, xu), title(yn, yu), tickValues(ya.min, ya.max, 5));
    if (!geom) return;
    const {x, y} = geom;
    const pairRead = n => `${n} / ${count} 条配对 · ${percent(share(n, count))}`;
    const chartState = `${pair},${rat},${count},${xa.step},${ya.step}`;
    if (canvas.dataset.distState !== chartState) {
      canvas.dataset.distState = chartState;
      interactions.delete(canvas);
      setText(readout, scope);
    }
    if (points) {
      clearLegend();
      const reading = g => `${xn} ${exact(g.x)} ${xu} · ${yn} ${exact(g.y)} ${yu} · ${pairRead(g.count)}`;
      for (const g of groups) {
        dot(c, x(g.x), y(g.y), 5, color('joint-point'));
        if (g.count > 1) {
          c.strokeStyle = color('joint-point');
          c.lineWidth = 1;
          c.beginPath();
          c.arc(x(g.x), y(g.y), 7, 0, 2 * Math.PI);
          c.stroke();
        }
      }
      const ordered = groups.slice().sort((p, q) => p.x - q.x || p.y - q.y);
      interaction(canvas, `${xn} × ${yn} 配对散点`, readout, ordered, reading, (px, py) => {
        let nearest, distance = 15;
        for (const g of ordered) {
          const d = Math.hypot(x(g.x) - px, y(g.y) - py);
          if (d < distance) [nearest, distance] = [g, d];
        }
        return nearest ? reading(nearest) : scope;
      }, scope);
      return;
    }
    const cells = makeCells(groups, xa, ya);
    let maximum = 1;
    for (const cell of cells.values()) maximum = Math.max(maximum, cell.count);
    const levels = [...new Set([0, .25, .5, .75, 1].map(q => Math.round(maximum ** q)))];
    const palette = levels.map((_, i) => color(`heat-${levels.length === 1 ? 2 : Math.round(i * 4 / (levels.length - 1))}`));
    const legendMarkup = `<span>每格配对记录数</span>${levels.map((lo, i) => {
      const hi = i + 1 < levels.length ? levels[i + 1] - 1 : maximum;
      return `<span><i style="background:${palette[i]}"></i>${lo === hi ? lo : `${lo}–${hi}`}</span>`;
    }).join('')}<span>空白 0</span>`;
    if (legend.dataset.markup !== legendMarkup) {
      legend.dataset.markup = legendMarkup;
      legend.innerHTML = legendMarkup;
    }
    const reading = ({i, j, count: n}) => `${xn} [${xa.edges[i]}, ${xa.edges[i + 1]}) ${xu} · ${yn} [${ya.edges[j]}, ${ya.edges[j + 1]}) ${yu} · ${pairRead(n)}`;
    for (const cell of cells.values()) {
      const {i, j, count: n} = cell;
      const left = x(xa.edges[i]), top = y(ya.edges[j + 1]);
      c.fillStyle = palette[upperBound(levels, n) - 1];
      c.fillRect(left + .5, top + .5, Math.max(.5, x(xa.edges[i + 1]) - left - 1), Math.max(.5, y(ya.edges[j]) - top - 1));
    }
    const ordered = [...cells.values()].sort((p, q) => p.i - q.i || p.j - q.j);
    interaction(canvas, `${xn} × ${yn} 配对频数`, readout, ordered, reading, (px, py) => {
      if (px < geom.left || px > geom.right || py < geom.ceiling || py > geom.floor) return scope;
      const i = bounded(upperBound(xa.edges, px, x) - 1, 0, xa.edges.length - 2);
      const j = bounded(upperBound(ya.edges, -py, value => -y(value)) - 1, 0, ya.edges.length - 2);
      return reading(cells.get(`${i},${j}`) || {i, j, count: 0});
    }, scope);
  }

  function mount(histogram, ecdf, density, choice, metric, rat) {
    const row = histogram.parentElement.parentElement;
    row.classList.add('dist-plots');
    row.insertAdjacentHTML('beforebegin', `<div class="dist-toolbar">
      <label>横轴 <select id="dist-scale"><option value="auto">自动</option><option value="linear">线性</option><option value="log">正值对数</option></select></label>
      <label>显示 <select id="dist-scope"><option value="all">全范围</option><option value="tail">右尾（P90 起）</option></select></label>
      <button id="dist-zero" type="button" class="dist-zero" hidden></button>
      <div class="dist-status"><span id="dist-basis"></span></div></div>`);
    const readout = $('statRead');
    $('dist-basis').after(readout);
    readout.setAttribute('aria-live', 'polite');
    const {src, key, name} = metric;
    histogram.previousElementSibling.innerHTML = `<span id="dist-heading"></span> ${hint('直方图与累计分布', `显示${name}的分布与累计占比。${SourceTiming.text(src, key, rat)}`)}`;
    ecdf.previousElementSibling.textContent = '经验累积分布 · ECDF';
    $('dist-scale').value = choice.scale;
    $('dist-scope').value = choice.scope;
    if (density) {
      const header = density.previousElementSibling;
      header.classList.add('dist-joint-head');
      header.innerHTML = `<span>信号联合分布 ${hint('同条信号配对', `同一条信号记录中的两项读数配对。${SourceTiming.text('radio', '', rat)}`)}</span>
        <select id="dist-pair" aria-label="联合分布指标对">${Object.entries(pairs).map(([key, [a, b]]) => `<option value="${key}">${names[a]} × ${names[b]}</option>`).join('')}</select>`;
      density.insertAdjacentHTML('afterend', '<div id="dist-legend" class="dist-legend"></div>');
      $('dist-pair').value = choice.pair;
    }
    for (const canvas of [histogram, ecdf, density].filter(Boolean)) {
      canvas.setAttribute('role', 'img');
      canvas.setAttribute('aria-describedby', canvas === density ? 'heatLabel dist-legend' : 'dist-basis statRead');
    }
    $('heatLabel')?.setAttribute('aria-live', 'polite');
  }

  return function enhance(data) {
    const histogram = $('distribution'), ecdf = $('ecdf'), density = $('density');
    if (!histogram || !ecdf || !data) return false;
    const state = current(), rat = state.rat || 'NR';
    if (!choices.has(state)) choices.set(state, {scale: 'auto', scope: 'all', pair: 'rs-sn'});
    const choice = choices.get(state);
    const summary = summarize(data);
    if (!$('dist-scale')) mount(histogram, ecdf, density, choice, data.r, rat);
    const model = makeView(data, summary, choice);
    const scale = $('dist-scale'), scope = $('dist-scope'), readout = $('statRead');
    scale.querySelector('[value="log"]').disabled = !summary.logAllowed;
    scope.querySelector('[value="tail"]').disabled = !summary.tailAllowed;
    scale.value = !summary.logAllowed && choice.scale === 'log' ? 'auto' : choice.scale;
    scope.value = model.tail ? 'tail' : 'all';
    scale.onchange = () => { choice.scale = scale.value; enhance(data); };
    scope.onchange = () => { choice.scope = scope.value; enhance(data); };
    const mass = weight => `${exact(data.weighted ? weight / 1000 : weight)} ${data.weighted ? '秒' : '条'}`;
    const amount = weight => `${mass(weight)} / ${mass(data.weight)} · ${percent(share(weight, data.weight))}`;
    const basis = data.weighted ? '全选区有效且无重叠时长' : '全选区有效记录';
    const axis = model.log ? '正值对数' : '线性';
    const denominator = `${basis} ${mass(data.weight)}${summary.zero ? '（含零）' : ''}`;
    const tailNote = model.tail
      ? ` · 右尾 ≥ ${exact(model.start)} ${data.r.unit}${summary.p90 === 0 && summary.cutoff > 0 ? '（P90 = 0）' : ''} · 起点以下 ${percent(share(model.below, data.weight))}`
      : '';
    setText($('dist-basis'), `${axis} · 分母：${denominator}${tailNote}`);
    const zero = $('dist-zero');
    zero.hidden = !summary.zero;
    const zeroReading = summary.zero ? `零值 · 0 ${data.r.unit} · ${amount(summary.zero.weight)}` : '';
    if (summary.zero) {
      setText(zero, `零值 ${mass(summary.zero.weight)} · ${percent(share(summary.zero.weight, data.weight))}`);
      zero.onclick = zero.onfocus = zero.onpointerenter = () => setText(readout, zeroReading);
      zero.onpointerleave = () => { if (document.activeElement !== zero) setText(readout, ''); };
      zero.onblur = () => setText(readout, '');
    }
    const histTitle = model.points ? '非零值 · 样本点图' : '非零值 · 分档占比';
    setText($('dist-heading'), histTitle);
    const chartState = `${model.log},${model.tail}`;
    if (histogram.dataset.distState !== chartState) {
      histogram.dataset.distState = chartState;
      interactions.delete(histogram);
      interactions.delete(ecdf);
      setText(readout, '');
    }
    drawHistogram(histogram, data, model, readout, amount);
    drawEcdf(ecdf, data, model, readout, amount);
    if (density) {
      const select = $('dist-pair');
      select.onchange = () => { choice.pair = select.value; enhance(data); };
      if (!summary.joint || summary.joint.pair !== choice.pair || summary.joint.rat !== rat) {
        summary.joint = {pair: choice.pair, rat, data: jointGroups(choice.pair, rat)};
      }
      drawJoint(density, choice.pair, summary.joint.data, rat);
    }
    return true;
  };
})();
