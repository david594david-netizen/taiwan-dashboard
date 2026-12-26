// 獨立網頁用的小型資料層：讀取 data/ 內的檔案，條件改變時重新計算並重畫。
const DEF = { g: 'h2', county: '', sector: '', prog: '', dept: '', km: '', town: '', q: '', sort: '' };
let params = { ...DEF }, cache = {}, queued = false;
const src = {}, failed = {}, calcs = {}, draws = {}, listeners = [];
const dash = {
  colors: ['var(--rm-hue)'],
  params: () => ({ ...params }),
  setParams(o) { Object.assign(params, o); run(); },
  resetParams() { params = { ...DEF }; run(); },
  calc(id, o) { calcs[id] = o; },
  data(id) {
    if (cache[id]) return cache[id];
    let r;
    if (calcs[id]) {
      const inp = calcs[id].inputs.map((x) => dash.data(x)), bad = inp.find((x) => x.status !== 'ok');
      r = bad ? { status: bad.status, data: null } : { status: 'ok', data: calcs[id].fn(...inp.map((x) => x.data)) };
    } else r = src[id] ? { status: 'ok', data: src[id] } : { status: failed[id] ? 'error' : 'loading', data: [] };
    return (cache[id] = r);
  },
  draw(n, f) { if (f) draws[n] = f; document.querySelectorAll('[data-draw="' + n + '"]').forEach((e) => draws[n](e)); },
  onData(f) { listeners.push(f); f(); },
};
function run() {
  cache = {};
  if (queued) return;
  queued = true;
  queueMicrotask(() => { queued = false; listeners.forEach((f) => f()); Object.keys(draws).forEach((n) => dash.draw(n)); });
}
const load = (id, p) => p.then((d) => { src[id] = d; }, () => { failed[id] = true; }).then(run);
load('students', d3.csv('data/students.csv'));
load('towns', d3.json('data/towns.json'));
load('outlines', d3.json('data/outlines.json'));
let w = innerWidth;
addEventListener('resize', () => { if (innerWidth !== w) { w = innerWidth; run(); } });
