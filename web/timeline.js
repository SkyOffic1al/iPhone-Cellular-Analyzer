"use strict";

// Render plans only reference original records. Nothing here changes the data or
// statistics. Keep bin boundaries anchored to the archive clock while panning.
const Timeline = (() => {
 const nextStep = (minimum, steps = [1, 2, 5, 10]) => {
  if (!(minimum > 0) || !Number.isFinite(minimum)) return 1;
  const power = 10 ** Math.floor(Math.log10(minimum));
  return power * steps.find(step => step * power >= minimum * (1 - 1e-12));
 };
 function grid(a, b, width, offset, pixels = 5) {
  const minimum = (b - a) * pixels / Math.max(1, width);
  const step = minimum <= 10000 ? Math.max(1, nextStep(minimum)) :
   ([15,20,30,60,120,300,600,900,1200,1800,3600,7200,10800,14400,21600,43200,86400]
    .find(seconds => seconds * 1000 >= minimum) * 1000 || nextStep(minimum / 86400000) * 86400000);
  return clockGrid(a, b, step, offset);
 }
 function clockGrid(a, b, step, offset) {
  const index = t => {
   const i = Math.floor((t + offset) / step);
   return i * step - offset > t ? i - 1 : i;
  };
  const bounds = i => [i * step - offset, (i + 1) * step - offset];
  return {a, b, step, index, bounds};
 }
 function axis(lo, hi, {count = 4, zero = false, integer = false, fixed} = {}) {
  if (fixed) [lo, hi] = fixed;
  else {
   if (zero) { lo = Math.min(0, lo); hi = Math.max(0, hi); }
   if (lo === hi) {
    const pad = Math.abs(lo) * .05 || 1;
    if (!zero || lo < 0) lo -= pad;
    if (!zero || hi >= 0) hi += pad;
   }
  }
  const step = Math.max(integer ? 1 : 0, nextStep((hi - lo) / (count - 1), [1, 2, 2.5, 5, 10]));
  if (!fixed) { lo = step * Math.floor(lo / step + 1e-10); hi = step * Math.ceil(hi / step - 1e-10); }
  const ticks = [];
  for (let i = Math.ceil(lo / step - 1e-10); i <= Math.floor(hi / step + 1e-10); i++) ticks.push(+(i * step).toPrecision(12));
  return {lo, hi, ticks};
 }
 const indices = new WeakMap();
 function bound(records, t, inclusive = false) {
  let lo = 0, hi = records.length;
  while (lo < hi) {
   const mid = (lo + hi) >>> 1, start = records[mid].t;
   if (start < t || inclusive && start === t) lo = mid + 1;
   else hi = mid;
  }
  return lo;
 }
  function range(records, a, b) {
   if (a == null || b == null) return [];
  let index = indices.get(records);
  if (!index) {
   const duration = records.findIndex(p => p.end > p.t);
   index = {duration};
   if (duration !== -1) {
    const size = 2 ** Math.ceil(Math.log2(records.length)), ends = new Float64Array(2 * size).fill(-Infinity);
    for (let i = duration; i < records.length; i++) {
     const p = records[i];
     if (p.end > p.t) ends[size + i] = p.end;
    }
    for (let i = size - 1; i; i--) ends[i] = Math.max(ends[2 * i], ends[2 * i + 1]);
    Object.assign(index, {ends, size});
   }
   indices.set(records, index);
  }
  if (a === index.a && b === index.b) return index.result;
  const first = bound(records, a), stop = bound(records, b, true);
  if (!index.ends && first === index.first && stop === index.stop) return index.result;
  const result = index.duration === -1
   ? (first === 0 && stop === records.length ? records : records.slice(first, stop)) : [];
  if (index.ends) {
   // Earlier intervals can straddle the window. A single long interval must
   // not force a scan of every expired interval between it and the window.
   const append = (node, lo, hi) => {
    if (lo >= first || index.ends[node] <= a) return;
    if (hi - lo === 1) { result.push(records[lo]); return; }
    const mid = (lo + hi) >>> 1;
    append(2 * node, lo, mid);
    append(2 * node + 1, mid, hi);
   };
    if (a < b) append(1, 0, index.size);
   for (let i = first; i < stop; i++) {
    const p = records[i];
     if (p.t === p.end || a < b && p.end > a && p.t < b) result.push(p);
   }
  }
  Object.assign(index, {a, b, first, stop, result: result.length === records.length ? records : result});
  return index.result;
 }
 const sourceSeries = new WeakMap(), reportedSeries = new WeakMap();
 const groupOf = (r, key, ratColumn = -1) => {
  const cache = ratColumn < 0 ? sourceSeries : reportedSeries;
  return p => {
   const identity = typeof key === 'function' ? key(p) : key;
   let scope = cache.get(p);
   if (scope === undefined) {
    const {sub, rat} = sourceHint(r.source, p.r);
    scope = `${sub ?? '?'}·${rat ?? p.r[ratColumn] ?? '?'}`;
    cache.set(p, scope);
   }
   return `${identity}·${scope}`;
  };
 };
 function points(list, time, series, exceptional) {
  const groups = new Map(), exact = [], bins = [];
  const groupKey = (i, name) => `${i}\0${name}`;
  for (const p of list) {
   const i = time.index(p.t), name = series(p), key = groupKey(i, name);
   let group = groups.get(key);
   if (!group) groups.set(key, group = {i, series: name, records: [], low: p, high: p});
   group.records.push(p);
   if (p.v < group.low.v) group.low = p;
   if (p.v > group.high.v) group.high = p;
  }
  for (const [key, group] of groups) {
   if (group.records.length === 1) {
    exact.push(group.low);
    groups.delete(key);
   } else {
    bins.push(group);
    if (exceptional) for (const p of group.records) if (exceptional(p)) exact.push(p);
   }
  }
  return {exact, bins, groupFor: (i, name) => groups.get(groupKey(i, name))};
 }
 function intervals(list, time, width, series = () => '', force = false, overlapLimit = 0, weights) {
  const origin = time.bounds(0)[0], offset = time.index(time.a);
  const past = end => {
   const i = time.index(end);
   return i - offset + Number(i * time.step + origin < end);
  };
  const length = past(time.b), starts = p => Math.max(p.t, time.a), ends = p => Math.min(p.end, time.b);
  const spans = [], bins = [], density = new Int32Array(length + 1);
  const addDensity = (start, end) => { density[time.index(start) - offset]++; density[past(end)]--; };
  if (force) { density[0]++; density[length]--; }
  else {
   const latestEnds = [], threshold = Number(overlapLimit);
   for (const p of list) {
    const start = starts(p), end = ends(p);
    if (!(start < end)) continue;
    if ((end - start) * width / (time.b - time.a) < 4) addDensity(start, end);
    if (threshold) {
     if (start < latestEnds[threshold - 1]) addDensity(start, Math.min(end, latestEnds[threshold - 1]));
     let i = latestEnds.length;
     while (i && latestEnds[i - 1] < end) i--;
     if (i < threshold) {
      latestEnds.splice(i, 0, end);
      if (latestEnds.length > threshold) latestEnds.pop();
     }
    }
   }
  }
  const runs = [];
  let active = 0, begin = 0;
  for (let i = 0; i <= length; i++) {
   const next = active + density[i];
   if (!active && next) begin = i;
   if (active && !next) runs.push({t: time.bounds(offset + begin)[0], end: time.bounds(offset + i)[0]});
   active = next;
  }
  if (!runs.length) return {spans: list.map(p => ({p, start: starts(p), end: ends(p)})), bins};

  const groups = new Map(), size = 2 ** Math.ceil(Math.log2(Math.max(1, length)));
  const append = (node, p, order, parts) => {
   node.count++;
   if (p.v < node.low.v) { node.low = p; node.firstLow = order; }
   if (p.v > node.high.v) { node.high = p; node.firstHigh = order; }
   if (parts) for (let j = 0; j < parts.length; j++) {
    node.min[j] = Math.min(node.min[j], parts[j]);
    node.max[j] = Math.max(node.max[j], parts[j]);
   }
  };
  for (const p of list) {
   const start = starts(p), end = ends(p);
   if (!(start < end)) continue;
   let i = bound(runs, start, true);
   if (runs[i - 1]?.end > start) i--;
   if (force || runs[i]?.t < end) {
    const key = series(p);
    if (!groups.has(key)) groups.set(key, {members: [], tree: [], support: []});
    const {members, tree, support} = groups.get(key);
    const order = members.length;
    members.push(p);
    const previous = support.at(-1);
    if (previous && previous.end >= start) previous.end = Math.max(previous.end, end);
    else support.push({t: start, end});

    // Each interval updates at most two nodes per tree level, even if it
    // crosses every bin. The leaves inherit only their covering nodes.
    const parts = weights?.(p);
    const update = j => {
     const node = tree[j] ??= {count: 0, low: p, high: p, firstLow: order, firstHigh: order, min: parts?.slice(), max: parts?.slice()};
     append(node, p, order, parts);
    };
    let lo = size + time.index(start) - offset, hi = size + past(end);
    while (lo < hi) {
     if (lo % 2) update(lo++);
     if (hi % 2) update(--hi);
     lo >>>= 1; hi >>>= 1;
    }
   }
   let cursor = start;
   for (; runs[i]?.t < end; i++) {
    if (cursor < runs[i].t) spans.push({p, start: cursor, end: runs[i].t});
    cursor = Math.max(cursor, runs[i].end);
   }
   if (cursor < end) spans.push({p, start: cursor, end});
  }

  for (const [key, {members, tree, support}] of groups) {
   let part = 0;
   for (const run of runs) {
    const stop = time.index(run.end);
    for (let i = time.index(run.t); i < stop;) {
     const [l, h] = time.bounds(i), left = Math.max(l, time.a), right = Math.min(h, time.b);
     while (support[part]?.end <= left) part++;
     if (!support[part]) break;
     if (support[part].t >= right) { i = time.index(support[part].t); continue; }
     let covered = 0;
     for (let j = part; support[j]?.t < right; j++) covered += Math.min(right, support[j].end) - Math.max(left, support[j].t);
     let count = 0, low, high, min, max, firstLow, firstHigh;
     for (let j = size + i - offset; j; j >>>= 1) {
      const node = tree[j];
      if (!node) continue;
      count += node.count;
      if (!low || node.low.v < low.v || node.low.v === low.v && node.firstLow < firstLow) { low = node.low; firstLow = node.firstLow; }
      if (!high || node.high.v > high.v || node.high.v === high.v && node.firstHigh < firstHigh) { high = node.high; firstHigh = node.firstHigh; }
      if (weights) {
       if (!min) { min = node.min.slice(); max = node.max.slice(); }
       else for (let k = 0; k < min.length; k++) { min[k] = Math.min(min[k], node.min[k]); max[k] = Math.max(max[k], node.max[k]); }
      }
     }
     bins.push({i, series: key, count, low, high, covered, min, max,
      get records() { return range(members, left, right); }});
     i++;
    }
   }
  }
  return {spans, bins};
 }
 const countAlpha = n => Math.min(1, .52 + .16 * Math.log2(n));
 const distance = (v, a, b) => Math.max(a - v, v - b, 0);
 const projections = new WeakMap(), hitGrids = new WeakMap(), hitWidth = 16;
 function nearestRecord(records, Y, y, t) {
  if (records.length === 1) return records[0];
  let byProjection = projections.get(records);
  if (!byProjection) projections.set(records, byProjection = new WeakMap());
  let rows = byProjection.get(Y);
  if (!rows) {
   const byY = new Map();
   for (let i = 0; i < records.length; i++) {
    const p = records[i], value = Y(p);
    if (!byY.has(value)) byY.set(value, {t: value, entries: [], furthest: []});
    const {entries, furthest} = byY.get(value), previous = furthest.at(-1);
    entries.push({t: p.t, end: p.end, i});
    furthest.push(previous && previous.end >= p.end ? previous : entries.at(-1));
   }
   rows = [...byY.values()].sort((a, b) => a.t - b.t);
   byProjection.set(Y, rows);
  }
  const near = ({entries, furthest}) => {
   const stop = bound(entries, t, true), before = furthest[stop - 1], after = entries[stop];
   if (!before) return after;
   if (before.end < t) return !after || t - before.end <= after.t - t ? before : after;
   let lo = 0, hi = stop - 1;
   while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (furthest[mid].end >= t) hi = mid;
    else lo = mid + 1;
   }
   return furthest[lo];
  };
  const right = bound(rows, y), lower = rows[right - 1], upper = rows[right];
  if (!lower || !upper || y - lower.t !== upper.t - y) {
   const row = !upper || lower && y - lower.t < upper.t - y ? lower : upper;
   return records[near(row).i];
  }
  const a = near(lower), b = near(upper), dtA = distance(t, a.t, a.end), dtB = distance(t, b.t, b.end);
  return records[dtA < dtB || dtA === dtB && a.i < b.i ? a.i : b.i];
 }
 function pick(marks, x, y, t, after) {
  let columns = hitGrids.get(marks);
  if (!columns) {
   columns = new Map();
   for (const mark of marks) for (let i = Math.floor((mark.x1 - mark.rx) / hitWidth); i <= Math.floor((mark.x2 + mark.rx) / hitWidth); i++) {
    if (!columns.has(i)) columns.set(i, []);
    columns.get(i).push(mark);
   }
   hitGrids.set(marks, columns);
  }
   const near = [];
   for (const mark of columns.get(Math.floor(x / hitWidth)) || []) {
    if (mark.endOpen && x === mark.x2) continue;
    const span = mark.stateSpan ?? mark.snapshotSpan;
    if (span && (x < mark.x1 || x > mark.x2 || t < span.start || t >= span.end || mark.snapshotSpan && t === span.start)) continue;
    const dx = distance(x, mark.x1, mark.x2), dy = distance(y, mark.y1, mark.y2);
    if (dx > mark.rx || dy > mark.ry) continue;
    const square = mark.inkX != null;
    let lineInk = false;
    if (mark.snapshotSpan && mark.inkDash && dy <= mark.inkY) {
     const [origin, dash, gap] = mark.inkDash;
     lineInk = (x - origin) % (dash + gap) < dash;
    }
    const squareInk = square && dx <= mark.inkX && dy <= mark.inkY;
    const priority = squareInk || mark.statePoint ? 0 : lineInk ? 1 : mark.snapshotSpan ? 3 : 2;
    near.push({mark, square, priority, score: Math.hypot(dx, dy)});
   }
   if (!near.length) return null;
   near.sort((a, b) => a.priority - b.priority || a.score - b.score);
   const first = near[0], candidates = [], seen = new Set();
   for (const {mark, score, priority, square} of near) {
    // Only actual line ink can take priority over a square's generous hitbox.
    // At a collision, keep both originals and the line available on repeat clicks.
    const underSquare = first.square && mark.snapshotSpan;
    const samePriority = priority === first.priority;
    const competingSquare = square && (first.square || first.mark.snapshotSpan);
    if (mark !== first.mark && !underSquare && (!(samePriority || competingSquare) || score > first.score + 5)) continue;
    const key = mark.statePoint ?? mark.stateSpan ?? mark.snapshotSpan ?? mark.series;
    if (mark === first.mark || key != null && !seen.has(key)) {
     candidates.push(mark);
     seen.add(key);
    }
   }
   const previous = candidates.findIndex(mark => mark === after || after && (
    mark.snapshotSpan && mark.snapshotSpan === after.snapshotSpan ||
    mark.inkX != null && after.inkX != null && mark.record === after.record ||
    mark.stateLane === after.stateLane && (mark.statePoint && mark.statePoint === after.statePoint || mark.stateSpan && mark.stateSpan === after.stateSpan)));
   const mark = candidates[(previous + 1) % candidates.length];
  const record = mark.record ?? nearestRecord(mark.records, mark.y, y, t);
  return {record, group: mark.group ?? null, mark, alternatives: candidates.length};
 }
 const stroke = (c, x1, y1, x2, y2) => {
  c.beginPath(); c.moveTo(x1, y1); c.lineTo(x2, y2); c.stroke();
 };
 function dot(c, x, y, radius, hollow = false) {
  c.beginPath(); c.arc(x, y, radius, 0, Math.PI * 2); hollow ? c.stroke() : c.fill();
 }
 function binBounds(time, group) {
  const [a, b] = time.bounds(group.i);
  return [Math.max(a, time.a), Math.min(b, time.b)];
 }
 function binRange(c, x, y1, y2, size, emphasizeHigh = false) {
  stroke(c, x, y1, x, y2);
  stroke(c, x - size, y1, x + size, y1);
  if (Math.abs(y2 - y1) >= 1) stroke(c, x - size, y2, x + size, y2);
  if (emphasizeHigh) dot(c, x, y2, 2.1);
 }
 return {axis, grid, clockGrid, range, groupOf, points, intervals, pick, countAlpha, stroke, dot, binBounds, binRange};
})();
