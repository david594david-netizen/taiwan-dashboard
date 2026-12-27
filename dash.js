// 讀取 data/*.csv，資料到齊後呼叫各圖表的繪圖函式。
window.dash = (() => {
  const names = ['population', 'births', 'rates', 'housing', 'income', 'nation', 'cpi_month', 'cpi_item', 'updates',
    'history', 'age', 'life', 'life_history', 'causes', 'unemployment', 'housing_history'];
  const data = {}, calcs = {}, draws = {};
  const get = id => {
    if (calcs[id]) {
      const inputs = calcs[id].inputs.map(get);
      if (inputs.some(d => d.status !== 'ok')) return {status: inputs.find(d => d.status !== 'ok').status, data: []};
      return calcs[id].value ??= {status: 'ok', data: calcs[id].fn(...inputs.map(d => d.data))};
    }
    return data[id] || {status: 'loading', data: []};
  };
  const draw = (name, fn) => {
    if (fn) { draws[name] = fn; return; }
    document.querySelectorAll(`[data-draw="${name}"]`).forEach(el => { if (!el.closest('[hidden]')) draws[name](el); });
  };
  const all = () => Object.keys(draws).forEach(n => draw(n));
  const start = async () => {
    await Promise.all(names.map(async n => {
      try {
        const rows = await d3.csv(`data/${n}.csv?t=${Date.now()}`);
        if (!rows.length) throw new Error('空檔案');
        data[n] = {status: 'ok', data: rows};
      } catch (e) {
        console.error(n, e);
        data[n] = {status: 'error', data: []};
        if (n !== 'age') document.getElementById('load-error').hidden = false;
      }
    }));
    all();
    let w = innerWidth, t;
    addEventListener('resize', () => { if (innerWidth !== w) { w = innerWidth; clearTimeout(t); t = setTimeout(all, 150); } });
  };
  return {data: get, calc: (id, c) => { calcs[id] = c; }, draw, all, start};
})();
