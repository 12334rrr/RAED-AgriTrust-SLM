const $ = id => document.getElementById(id);
const make = (tag, text = '', cls = '') => { const e = document.createElement(tag); e.textContent = text; if (cls) e.className = cls; return e; };
const PAGE = 10;

async function api(path, params = {}) {
  const res = await fetch(path + '?' + new URLSearchParams(params), { cache: 'no-store' });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || '读取失败，请刷新。');
  return data;
}
function human(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return '—';
  const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0, n = bytes;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(i ? 1 : 0)} ${u[i]}`;
}
// 下载：整体下载 limit<=0；限量下载 limit>0。两段式：GET 触发流式附件响应。
function download(dataset, limit, filename) {
  const params = { dataset };
  if (limit > 0) params.limit = limit;
  const url = '/api/' + (limit > 0 ? 'download-limited' : 'download-file') + '?' + new URLSearchParams(params);
  const a = document.createElement('a'); a.href = url; a.download = filename || '';
  document.body.appendChild(a); a.click(); a.remove();
}

let catalog = null;

function renderCard(item) {
  const card = make('article', '', 'dc-card' + (item.available ? '' : ' unavailable'));
  const head = make('div', 'dc-card-head');
  head.append(make('span', item.purpose || '本机数据', 'tag'));
  card.append(head, make('h2', item.name));

  const stats = make('div', 'dc-stats');
  const size = make('div', 'dc-stat'), count = make('div', 'dc-stat');
  size.append(make('span', '大小', 'dc-stat-label'), make('strong', human(item.bytes)));
  count.append(make('span', '记录数', 'dc-stat-label'), make('strong', item.available ? item.records.toLocaleString() + ' ' + item.unit : '不可用'));
  stats.append(size, count); card.append(stats);

  card.append(make('p', item.description, 'dc-desc'));
  if (item.notice) { const d = make('details', '', 'dc-notice'); d.append(make('summary', '用途与限制说明'), make('p', item.notice)); card.append(d); }

  if (!item.available) {
    card.append(make('p', '当前发布版本不可用：' + (item.error || '未通过校验'), 'error'));
    return card;
  }

  const actions = make('div', 'dc-actions');
  const browse = make('button', '浏览样例（每页 ' + PAGE + ' 条）', 'button subtle');
  browse.onclick = () => openSample(item);
  const all = make('button', '下载全部', 'button');
  all.onclick = () => download(item.id, 0, item.filename);
  actions.append(browse, all); card.append(actions);

  const limited = make('div', 'dc-limited');
  const label = make('label', '', 'dc-limit-label');
  label.append(document.createTextNode('下载指定数量：'));
  const input = document.createElement('input');
  input.type = 'number'; input.min = '1'; input.max = String(Math.min(item.records, 2000000));
  input.value = String(Math.min(PAGE, item.records)); input.maxLength = 12;
  label.append(input); label.append(document.createTextNode(' 条'));
  const go = make('button', '下载所选数量', 'button subtle');
  go.onclick = () => {
    const n = Number(input.value);
    if (!Number.isSafeInteger(n) || n < 1 || n > Math.min(item.records, 2000000)) {
      window.alert('请输入 1 到 ' + Math.min(item.records, 2000000).toLocaleString() + ' 之间的数量。'); return;
    }
    download(item.id, n, item.filename.replace(/(\.jsonl?)$/, '-' + n + '$1'));
  };
  limited.append(label, go); card.append(limited);
  card.append(make('p', '数据集 ID：' + item.id + ' · 导出文件：' + item.filename, 'dc-id'));
  return card;
}

async function openSample(item) {
  $('sampleTitle').textContent = item.name + ' · 样例';
  $('sampleBody').replaceChildren(make('p', '正在读取样例…'));
  $('samplePages').replaceChildren();
  $('sampleDialog').showModal();
  await loadSample(item, 0);
}
async function loadSample(item, after) {
  $('sampleBody').replaceChildren(make('p', '正在读取样例…'));
  try {
    const d = await api('/api/download-sample', { dataset: item.id, after, limit: PAGE });
    $('sampleMeta').textContent = `当前范围 ${d.total.toLocaleString()} 条 · 本页 ${d.items.length} 条 · 每页 ${PAGE} 条（样例，不代表独立评测命中）`;
    const body = $('sampleBody');
    if (!d.items.length) body.replaceChildren(make('p', '没有更多样例。'));
    else body.replaceChildren(...d.items.map((row, i) => {
      const box = make('section', '', 'sample-row');
      box.append(make('h3', `# ${after + i + 1}`));
      const pre = make('pre', JSON.stringify(row, null, 2), 'sample-json');
      box.append(pre); return box;
    }));
    const prev = make('button', '← 上一页'); prev.disabled = after === 0;
    prev.onclick = () => loadSample(item, Math.max(0, after - PAGE));
    const next = make('button', '下一页 →'); next.disabled = d.next_cursor == null;
    next.onclick = () => loadSample(item, d.next_cursor);
    $('samplePages').replaceChildren(prev, next);
  } catch (e) {
    $('sampleBody').replaceChildren(make('p', e.message, 'error'));
  }
}

function renderCatalog(data) {
  catalog = data;
  const avail = data.items.filter(i => i.available);
  $('catalog').replaceChildren(...data.items.map(renderCard));
  $('catalogCount').textContent = `${avail.length}/${data.items.length} 个数据集可下载`;
  const total = avail.reduce((a, b) => a + b.bytes, 0);
  const totalRows = avail.reduce((a, b) => a + b.records, 0);
  $('catalogTotal').textContent = `合计 ${human(total)} · ${totalRows.toLocaleString()} 条记录（不同用途，不相加）`;
  $('downloadAll').disabled = avail.length === 0;
  $('snapshotName').textContent = '本机只读发布版本';
  $('connectionText').textContent = '已连接';
  $('sideRun').textContent = data.root || '';
  $('notice').textContent = data.formal_release || '';
}
$('downloadAll').onclick = () => {
  if (!catalog) return;
  const avail = catalog.items.filter(i => i.available);
  if (!avail.length) return;
  if (!window.confirm(`将依次触发 ${avail.length} 个数据集的全量下载，合计约 ${human(avail.reduce((a, b) => a + b.bytes, 0))}。浏览器可能连续弹出多个下载，请确认继续。`)) return;
  avail.forEach((item, i) => setTimeout(() => download(item.id, 0, item.filename), i * 400));
};
$('sampleClose').onclick = () => $('sampleDialog').close();

// 复用主页侧栏导航结构（若主页脚本定义了则继承），否则给出最小集合。
async function initNav() {
  const nav = $('navigation');
  if (!nav) return;
  const links = [['/', '总览'], ['/library', '资料库'], ['/text-training', '正文训练'], ['/training-data', '证据问答'], ['/download', '数据下载中心']];
  nav.replaceChildren(...links.map(([href, label]) => {
    const a = make('a', label, 'nav-link' + (href === '/download' ? ' active' : '')); a.href = href; return a;
  }));
  const t = $('menuToggle'); if (t) t.onclick = () => $('sidebar').classList.toggle('open');
}

initNav();
api('/api/download-catalog').then(renderCatalog).catch(e => {
  $('notice').textContent = e.message;
  $('catalog').replaceChildren(make('p', e.message, 'error'));
  $('catalogCount').textContent = '数据集清单不可用';
});
