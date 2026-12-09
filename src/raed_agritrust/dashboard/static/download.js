const $ = id => document.getElementById(id);
const make = (tag, text = '', cls = '') => { const e = document.createElement(tag); e.textContent = text; if (cls) e.className = cls; return e; };
const PAGE = 10;
const LABELS = {queued: '排队中', starting: '启动中', running: '下载中', completed: '完成', failed: '失败', cancelling: '取消中', cancelled: '已取消'};
const ACTIVE = new Set(['queued', 'starting', 'running', 'cancelling']);
let sources = null;
let hideDone = false;
let pollTimer = null;

async function api(path, params = {}) {
  const res = await fetch(path + (Object.keys(params).length ? '?' + new URLSearchParams(params) : ''), {cache: 'no-store'});
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || '读取失败，请刷新。');
  return data;
}
async function post(path, body) {
  const res = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || '操作失败。');
  return data;
}
function human(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return '—';
  const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0, n = bytes;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(i ? 1 : 0)} ${u[i]}`;
}
function speed(bytesPerSecond) {
  if (!Number.isFinite(bytesPerSecond) || bytesPerSecond <= 0) return '—';
  return human(bytesPerSecond) + '/s';
}
function elapsed(job) {
  const start = Date.parse(job.created_at);
  const end = job.finished_at ? Date.parse(job.finished_at) : Date.now();
  if (!Number.isFinite(start) || !Number.isFinite(end)) return '—';
  const seconds = Math.max(0, Math.round((end - start) / 1000));
  if (seconds < 60) return seconds + ' 秒';
  return `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒`;
}
function toast(message) {
  window.alert(message);
}

function sourceCard(item) {
  const card = make('article', '', 'dc-card source-card');
  const head = make('div', 'dc-card-head');
  head.append(make('span', 'tag', '原始源 · 采集流水线'));
  card.append(head, make('h2', item.name));
  const stats = make('div', 'dc-stats');
  const size = make('div', 'dc-stat'), count = make('div', 'dc-stat');
  size.append(make('span', '大小', 'dc-stat-label'), make('strong', (item.bytes_is_exact ? '' : '≤ ') + human(item.bytes)));
  count.append(make('span', '原始对象', 'dc-stat-label'), make('strong', item.object_count.toLocaleString() + ' 个'));
  stats.append(size, count); card.append(stats);
  card.append(make('p', item.description, 'dc-desc'));
  const meta = make('details', '', 'dc-notice');
  meta.append(make('summary', '来源、保存位置与全部对象 ID'), make('p', `来源配置：${item.config}；允许主机：${item.hosts.join(', ') || '—'}；保存位置：data/raw/...（按对象配置）`));
  const ids = make('pre', item.object_ids.join('\n'), 'sample-json object-ids');
  meta.append(ids); card.append(meta);

  const input = document.createElement('input');
  input.type = 'text'; input.list = 'objects-' + item.id; input.placeholder = '留空下载全部对象，或填写 object_id';
  input.setAttribute('aria-label', item.name + ' 的对象 ID'); input.className = 'object-input';
  const list = document.createElement('datalist'); list.id = 'objects-' + item.id;
  for (const id of item.object_ids) { const option = document.createElement('option'); option.value = id; list.append(option); }
  const go = make('button', '流水线下载', 'button');
  go.onclick = async () => {
    const objectId = input.value.trim() || null;
    go.disabled = true;
    try {
      const job = await post('/api/pipeline-download/start', {source_id: item.id, object_id: objectId});
      toast(`已启动：${LABELS[job.status] || job.status}。任务 ID ${job.id}。`);
      await refreshJobs();
    } catch (e) { toast(e.message); } finally { go.disabled = false; }
  };
  const controls = make('div', 'dc-actions pipeline-controls'); controls.append(input, go);
  card.append(controls, list);
  card.append(make('p', `执行脚本：${sources.runner} · 队列：${item.run_id} · 断点续传：支持`, 'dc-id'));
  return card;
}
function renderSources(data) {
  sources = data;
  $('sources').replaceChildren(...data.items.map(sourceCard));
  $('sourceCount').textContent = `${data.items.length} 个已登记原始来源`;
  $('sourceTotal').textContent = `合计 ${human(data.items.reduce((sum, item) => sum + item.bytes, 0))} · 全部保存到 ${data.storage}`;
  $('downloadAll').disabled = data.items.length === 0;
  $('snapshotName').textContent = '采集队列已就绪';
  $('connectionText').textContent = '已连接';
  $('sideRun').textContent = data.root || '';
  $('notice').textContent = `点击“流水线下载”后，看板调用 ${data.runner}，从允许主机流式下载原文件；不会查询看板数据库导出。`;
}

function targetBlock(job) {
  const box = make('div', 'job-targets');
  if (!job.targets?.length) { box.append(make('p', 'empty', '目标路径将在任务启动后显示。')); return box; }
  for (const target of job.targets) {
    const row = make('details', '', 'job-target');
    const size = target.expected_size ? `${human(target.size)} / ${human(target.expected_size)}` : human(target.size);
    row.append(make('summary', `${target.object_id} · ${size} · ${target.state}`));
    row.append(make('p', 'mono', target.path));
    if (target.part_size) row.append(make('p', 'chart-note', `续传分片：${human(target.part_size)}`));
    box.append(row);
  }
  return box;
}
function jobCard(job) {
  const card = make('article', '', 'job-card job-' + job.status);
  const top = make('div', 'job-top');
  top.append(make('strong', job.object_id ? `${job.source_id} / ${job.object_id}` : `${job.source_id} / 全部对象`), make('span', 'job-status ' + job.status, LABELS[job.status] || job.status));
  card.append(top);
  const track = make('div', 'progress-track');
  const fill = make('div', 'progress-fill'); fill.style.width = `${job.percent || 0}%`; track.append(fill); card.append(track);
  const stats = make('div', 'job-stats');
  stats.append(
    make('span', `进度 ${job.percent == null ? '—' : job.percent + '%'}`),
    make('span', `已传输 ${human(job.transferred_bytes)} / ${job.expected_bytes ? human(job.expected_bytes) : '—'}`),
    make('span', `速度 ${speed(job.speed_bps)}`),
    make('span', `用时 ${elapsed(job)}`),
    make('span', `任务 ${job.id}`)
  );
  card.append(stats);
  card.append(targetBlock(job));
  if (job.error) card.append(make('p', 'error', job.error));
  if (job.log?.length) {
    const log = make('details', '', 'job-log'); log.append(make('summary', '采集脚本输出'), make('pre', job.log.join('\n'), 'sample-json')); card.append(log);
  }
  const actions = make('div', 'job-actions');
  if (ACTIVE.has(job.status)) {
    const cancel = make('button', '取消下载', 'button subtle');
    cancel.onclick = async () => { try { await post('/api/pipeline-download/cancel', {job_id: job.id}); await refreshJobs(); } catch (e) { toast(e.message); } };
    actions.append(cancel);
  }
  const retry = make('button', job.status === 'failed' || job.status === 'cancelled' ? '重试 / 续传' : '重新下载', 'button subtle');
  retry.onclick = async () => { try { await post('/api/pipeline-download/retry', {job_id: job.id}); await refreshJobs(); } catch (e) { toast(e.message); } };
  actions.append(retry); card.append(actions);
  return card;
}
function renderJobs(jobs) {
  const list = hideDone ? jobs.filter(j => ACTIVE.has(j.status)) : jobs;
  $('jobs').replaceChildren(...(list.length ? list.map(jobCard) : [make('p', 'empty', hideDone ? '没有进行中的下载任务。' : '还没有下载任务。点击上方来源卡片中的“流水线下载”开始。')]));
  if (jobs.some(j => ACTIVE.has(j.status))) {
    clearTimeout(pollTimer); pollTimer = setTimeout(refreshJobs, 1000);
  }
}
async function refreshJobs() {
  try { const data = await api('/api/pipeline-download/jobs'); renderJobs(data.jobs); }
  catch (e) { $('jobs').replaceChildren(make('p', 'error', e.message)); }
}

function publishedCard(item) {
  const card = make('article', '', 'dc-card' + (item.available ? '' : ' unavailable'));
  card.append(make('span', item.purpose || '本机数据', 'tag'), make('h2', item.name));
  const stats = make('div', 'dc-stats');
  const size = make('div', 'dc-stat'), count = make('div', 'dc-stat');
  size.append(make('span', '大小', 'dc-stat-label'), make('strong', human(item.bytes)));
  count.append(make('span', '记录数', 'dc-stat-label'), make('strong', item.available ? item.records.toLocaleString() + ' ' + item.unit : '不可用'));
  stats.append(size, count); card.append(stats, make('p', item.description, 'dc-desc'));
  if (!item.available) { card.append(make('p', '当前发布版本不可用：' + (item.error || '未通过校验'), 'error')); return card; }
  const browse = make('button', '浏览样例（每页 ' + PAGE + ' 条）', 'button subtle');
  browse.onclick = () => openSample(item);
  card.append(browse);
  return card;
}
function renderCatalog(data) {
  $('catalog').replaceChildren(...data.items.map(publishedCard));
}
async function openSample(item) {
  $('sampleTitle').textContent = item.name + ' · 样例';
  $('sampleBody').replaceChildren(make('p', '正在读取样例…')); $('samplePages').replaceChildren();
  $('sampleDialog').showModal(); await loadSample(item, 0);
}
async function loadSample(item, after) {
  $('sampleBody').replaceChildren(make('p', '正在读取样例…'));
  try {
    const d = await api('/api/download-sample', {dataset: item.id, after, limit: PAGE});
    $('sampleMeta').textContent = `当前范围 ${d.total.toLocaleString()} 条 · 本页 ${d.items.length} 条 · 每页 ${PAGE} 条（样例，不代表原始资产下载）`;
    const body = $('sampleBody');
    if (!d.items.length) body.replaceChildren(make('p', '没有更多样例。'));
    else body.replaceChildren(...d.items.map((row, i) => {
      const box = make('section', '', 'sample-row'); box.append(make('h3', `# ${after + i + 1}`), make('pre', JSON.stringify(row, null, 2), 'sample-json')); return box;
    }));
    const prev = make('button', '← 上一页'); prev.disabled = after === 0;
    prev.onclick = () => loadSample(item, Math.max(0, after - PAGE));
    const next = make('button', '下一页 →'); next.disabled = d.next_cursor == null;
    next.onclick = () => loadSample(item, d.next_cursor);
    $('samplePages').replaceChildren(prev, next);
  } catch (e) { $('sampleBody').replaceChildren(make('p', e.message, 'error')); }
}

$('downloadAll').onclick = async () => {
  if (!sources) return;
  if (!window.confirm(`将依次启动 ${sources.items.length} 个原始来源的采集任务，合计约 ${human(sources.items.reduce((sum, item) => sum + item.bytes, 0))}。文件保存到本机 data/raw/，请确认继续。`)) return;
  for (const item of sources.items) {
    try { await post('/api/pipeline-download/start', {source_id: item.id, object_id: null}); }
    catch (e) { toast(`${item.name}：${e.message}`); }
  }
  await refreshJobs();
};
$('clearDone').onclick = () => { hideDone = !hideDone; $('clearDone').textContent = hideDone ? '显示全部任务' : '仅保留进行中'; refreshJobs(); };
$('sampleClose').onclick = () => $('sampleDialog').close();

async function initNav() {
  const nav = $('navigation'); if (!nav) return;
  const links = [['/', '总览'], ['/library', '资料库'], ['/text-training', '正文训练'], ['/training-data', '证据问答'], ['/download', '原始数据采集']];
  nav.replaceChildren(...links.map(([href, label]) => { const a = make('a', label, 'nav-link' + (href === '/download' ? ' active' : '')); a.href = href; return a; }));
  const t = $('menuToggle'); if (t) t.onclick = () => $('sidebar').classList.toggle('open');
}
initNav();
api('/api/pipeline-download/sources').then(renderSources).catch(e => {
  $('notice').textContent = e.message; $('sources').replaceChildren(make('p', e.message, 'error')); $('sourceCount').textContent = '采集计划不可用';
});
api('/api/download-catalog').then(renderCatalog).catch(() => $('catalog').replaceChildren(make('p', '样例清单不可用。', 'error')));
refreshJobs();
