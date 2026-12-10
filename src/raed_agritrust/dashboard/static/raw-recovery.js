const researchSections = new Set(['overview', 'knowledge', 'wiki', 'acquisition', 'sources', 'quality',
  'browse', 'acceptance', 'storage', 'gallery', 'explorer', 'releaseData', 'readiness', 'audit', 'content']);
if (location.pathname === '/' && researchSections.has(location.hash.slice(1))) {
  location.replace('/research' + location.search + location.hash);
}

const $ = id => document.getElementById(id);
const number = value => Number(value ?? 0).toLocaleString('zh-CN');
const bytes = value => `${number(value)} B`;
const state = {family: '', type: '', query: '', preview: false, offset: 0, limit: 50};
const kinds = {json: 'JSON / JSONL', xml: 'XML / RDF', web: '网页', table: '表格',
  document: '文档', image: '图片', archive: '归档', text: '文本与许可', code: '代码与配置', other: '其他'};
const sourceNames = {};
const bytesShort = value => value >= 2 ** 30
  ? `${(value / 2 ** 30).toFixed(2)} GiB` : value >= 2 ** 20
    ? `${(value / 2 ** 20).toFixed(1)} MiB` : bytes(value);
let overview, fileRequest = 0, detailRequest = 0;

const active = new Set(['starting', 'running', 'cancelling', 'queued']);
const failedTargets = new Set();
const names = {
  starting: '准备中', running: '下载中', cancelling: '正在取消', completed: '全部成功',
  partial: '部分成功', failed: '下载失败', cancelled: '已取消', interrupted: '已中断',
  permission_denied: '权限不足', version_unavailable: '版本不可用',
  pending: '待下载', downloading: '下载中', verified: '校验通过', historical: '历史冻结',
  unverified: '待核验', 'verified-or-cached': '本机文件待核验', blocked_access: '权限不足',
  retry_wait: '待重试', blocked_by_resource: '资源不足', queued: '待下载'
};

function element(tag, value = '') {
  const node = document.createElement(tag);
  node.textContent = value;
  return node;
}

function button(label, action) {
  const node = element('button', label);
  node.onclick = async () => {
    node.disabled = true;
    try { await action(); } catch (error) { $('jobs').textContent = error.message; }
    finally { if (node.isConnected) node.disabled = false; }
  };
  return node;
}

function table(headers, rows) {
  const node = element('table');
  const head = node.createTHead().insertRow();
  for (const title of headers) head.append(element('th', title));
  const body = node.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    for (const item of row) {
      const cell = tr.insertCell();
      if (item instanceof Node) cell.append(item);
      else cell.textContent = item ?? '—';
    }
  }
  const wrap = element('div');
  wrap.className = 'table-wrap';
  wrap.append(node);
  return wrap;
}

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
  };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || '请求失败');
  return data;
}

const download = (verb, body) => api('/api/pipeline-download/' + verb, body);

function showError(error) {
  $('jobMessage').textContent = error.message;
}

function showInventoryError(error) {
  $('inventoryMessage').textContent = error.message;
}

function facet(label, count, key, value, hint) {
  const node = button('', () => updateFilters({[key]: state[key] === value ? '' : value}));
  node.className = 'facet';
  node.setAttribute('aria-pressed', String(state[key] === value));
  const name = element('span', label);
  const quantity = element('span', number(count));
  quantity.className = 'subtle';
  if (hint) node.title = hint;
  node.append(name, quantity);
  return node;
}

function renderFacets() {
  if (!overview) return;
  const groups = Object.values(overview.groups);
  $('groups').replaceChildren(...groups.map(group => facet(sourceNames[group.name] ?? group.name,
    group.files, 'family', group.name, bytes(group.bytes))));
  if (!groups.length) $('groups').textContent = '库存为空';
  $('formats').replaceChildren(...overview.types.map(([kind, count]) =>
    facet(kinds[kind] ?? kind, count, 'type', kind)));
  $('selectedFilters').textContent = [
    sourceNames[state.family] ?? state.family, kinds[state.type], state.preview ? '可查看内容' : ''
  ].filter(Boolean).join(' / ');
}

function updateFilters(change) {
  Object.assign(state, change, {offset: 0});
  $('query').value = state.query;
  $('previewOnly').checked = state.preview;
  renderFacets();
  return loadFiles();
}

async function loadInventory() {
  overview = await api('/api/raw/overview');
  $('fileCount').textContent = number(overview.files);
  $('totalBytes').textContent = bytesShort(overview.bytes);
  $('totalBytes').title = bytes(overview.bytes);
  $('groupCount').textContent = `${number(Object.keys(overview.groups).length)} / ${number(overview.types.length)}`;
  $('previewCount').textContent = number(overview.previewable);
  renderFacets();
  await loadFiles();
}

function pill(label, warn = false) {
  const node = element('span', label);
  node.className = warn ? 'pill warn' : 'pill';
  return node;
}

async function loadFiles() {
  const request = ++fileRequest;
  const parameters = new URLSearchParams({family: state.family, type: state.type, q: state.query,
    preview: state.preview ? 'yes' : '', offset: state.offset, limit: state.limit});
  const result = await api('/api/raw/files?' + parameters);
  if (request !== fileRequest) return;
  if (state.offset && state.offset >= result.total) {
    state.offset = Math.max(0, Math.floor((result.total - 1) / state.limit) * state.limit);
    return loadFiles();
  }
  $('inventoryMessage').textContent = '';
  $('pageInfo').textContent = `${result.total ? state.offset + 1 : 0}–${Math.min(state.offset + state.limit, result.total)} / ${number(result.total)}`;
  $('prev').disabled = state.offset === 0;
  $('next').disabled = state.offset + state.limit >= result.total;
  const rows = result.items.map(file => {
    const location = element('div');
    const name = button(file.path.split('/').at(-1), () => preview(file.path));
    name.className = 'link';
    const directory = element('div', file.path.split('/').slice(0, -1).join('/'));
    directory.className = 'subtle';
    location.append(name, directory);
    const scope = element('div');
    scope.append(pill(file.previewable ? '可查看内容' : '文件元数据'));
    if (file.scope) scope.append(element('div', file.scope));
    return [location, sourceNames[file.family] ?? file.family, kinds[file.type] ?? file.type,
      bytesShort(file.bytes), scope];
  });
  const tableNode = rows.length ? table(['文件', '来源族', '类型', '大小', '展示范围'], rows)
    : element('p', overview?.files ? '没有符合筛选条件的文件。' : '本机库存为空，可在下载区获取样例。');
  tableNode.classList.add('file-table');
  $('files').replaceChildren(tableNode);
}

async function preview(path) {
  const request = ++detailRequest;
  $('details').hidden = false;
  $('previewPath').textContent = path;
  $('fileMeta').replaceChildren();
  $('preview').hidden = true;
  $('savePreview').hidden = true;
  $('details').scrollIntoView({block: 'nearest'});
  try {
    const item = await api('/api/raw/detail?path=' + encodeURIComponent(path));
    if (request !== detailRequest) return;
    const fields = [['来源', sourceNames[item.family] ?? item.family], ['来源 ID', item.source_id],
      ['类型', kinds[item.type]], ['实际字节', bytes(item.bytes)], ['版本', item.version],
      ['校验', names[item.status]], ['展示范围', item.previewable ? '可查看内容' : '文件元数据'],
      ['用途标记', item.scope], ['上游入口', item.upstream], ['SHA-256', item.sha256]];
    $('fileMeta').replaceChildren(...fields.filter(([, value]) => value)
      .flatMap(([key, value]) => [element('dt', key), element('dd', value)]));
    if (item.previewable) {
      const data = await api('/api/raw/preview?path=' + encodeURIComponent(path));
      if (request !== detailRequest) return;
      $('preview').hidden = false;
      $('preview').textContent = data.text + (data.truncated ? '\n\n[… 前 64 KiB …]' : '');
      const save = $('savePreview');
      save.hidden = false;
      save.onclick = () => {
        const json = data.mode === 'fields';
        const text = $('preview').textContent;
        const object = new Blob([text], {type: json ? 'application/json' : 'text/plain;charset=utf-8'});
        const url = URL.createObjectURL(object);
        const link = element('a');
        link.href = url;
        link.download = path.split('/').at(-1) + (json ? '.fields.json' : '.preview.txt');
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      };
    }
  } catch (error) {
    if (request !== detailRequest) return;
    $('preview').hidden = false;
    $('preview').textContent = error.message;
  }
}

async function start(source, object) {
  const data = await download('start', object ? {source_id: source, object_id: object} : {source_id: source});
  $('jobMessage').textContent = `任务 ${data.job_id} 已提交。`;
  await loadJobs();
}

async function loadSources() {
  const [plan, catalog, review] = await Promise.all([
    api('/api/raw/restore'), download('sources'), api('/api/raw/source-review')
  ]);
  const checked = review.families ?? {};
  for (const [key, entry] of Object.entries(checked)) sourceNames[key] = entry.name;
  renderFacets();
  await loadFiles();
  $('coverage').textContent = `${plan.baseline_id ?? '无冻结基线'} · ${number(plan.baseline_files)} 个基线文件 · ${number(plan.configured_files)} 个已配置哈希校验候选 · ${number(plan.blocked)} 个待补 · 候选落盘 ${bytes(plan.configured_bytes)}，当前余量 ${bytes(plan.free_bytes)}`;
  $('restore').disabled = !plan.configured_files;
  $('restore').onclick = async () => {
    if (!confirm(`${$('coverage').textContent}\n启动已配置部分？待补文件会保留在全量验收缺口中。`)) return;
    try { await start('restore-all'); } catch (error) { showError(error); }
  };
  const checks = {reachable: '入口可访问', http_error: 'HTTP 错误', timeout: '超时',
    network_error: '连接失败', redirect_scope: '跳转需复核'};
  $('coverageTable').replaceChildren(table(['来源族', '上游入口检查', '本机', '基线', '候选', '待补'],
    Object.entries(plan.families ?? {}).map(([key, group]) => [
      sourceNames[key] ?? key, checked[key] ? [checks[checked[key].state], checked[key].http].filter(Boolean).join(' · ') : '待检查',
      number(overview?.groups[key]?.files), number(group.baseline_files), number(group.configured_files), number(group.blocked)
    ])));
  const unavailable = Object.entries(plan.known_unavailable ?? {});
  if (unavailable.length) {
    $('coverageTable').append(element('h3', '已实测版本不可用'),
      table(['冻结路径', '结果'], unavailable));
  }
  const rows = catalog.items.map(source => {
    const options = element('div');
    const select = element('select');
    select.setAttribute('aria-label', source.id + ' 的对象');
    select.add(new Option('选择具体对象', ''));
    for (const object of source.objects) {
      select.add(new Option(`${object.id} · ${object.format} · ${bytes(object.expected_bytes ?? object.max_bytes)}`, object.id));
    }
    const chosen = element('p');
    select.onchange = () => {
      const object = source.objects.find(item => item.id === select.value);
      chosen.textContent = object ? object.path : '';
    };
    options.append(select, button('下载所选对象', async () => {
      if (!select.value) throw new Error('请先选择一个对象。');
      await start(source.id, select.value);
    }), button('下载此来源', () => start(source.id)), chosen);
    if (source.demo) options.prepend(button('下载演示样例', () => start(source.id, source.demo)));
    const details = element('details');
    details.append(element('summary', source.id), element('p', source.description),
      element('p', source.entries.join(' · ') || source.hosts.join(' · ')),
      element('p', source.objects[0]?.path.replace(/\/[^/]+$/, '/') || ''));
    return [details, source.name, source.run_id, number(source.object_count),
      (source.bytes_is_exact ? '' : '上限 ') + bytes(source.bytes),
      `通过 ${number(source.verified)} / 待下载 ${number(source.missing)} / 最近失败 ${number(source.objects.filter(o => failedTargets.has(o.path)).length)}`,
      options];
  });
  $('sources').replaceChildren(table(['来源 / 入口 / 目录', '范围', '版本', '对象', '大小', '本机状态', '操作'], rows));
}

const seen = new Map();
let loadingJobs = false;
let jobSignature;
async function loadJobs() {
  if (loadingJobs) return;
  loadingJobs = true;
  try {
    const data = await download('jobs?target_limit=25');
    const signature = JSON.stringify(data.jobs.map(job => [job.job_id, job.status, job.transferred_bytes, job.error,
      job.targets?.map(target => [target.state, target.size, target.error])]));
    if (signature === jobSignature) return;
    jobSignature = signature;
    const opened = new Map([...$('jobs').querySelectorAll('details')].map(row => [row.dataset.job, row.open]));
    let refresh = false;
    const jobs = [];
    failedTargets.clear();
    for (const job of data.jobs.slice().reverse()) {
      const details = element('details');
      details.dataset.job = job.job_id;
      details.open = opened.get(job.job_id) ?? (data.jobs.length < 5 || active.has(job.status));
      details.append(element('summary',
        `${job.source_id} · ${job.job_id} · ${names[job.status] ?? job.status}`));
      const bar = element('progress');
      bar.max = 100;
      if (job.percent !== null && job.percent !== undefined) bar.value = job.percent;
      details.append(bar, element('p', `${bytes(job.transferred_bytes)} / ${bytes(job.expected_bytes)} · ${bytes(Math.round(job.speed_bps ?? 0))}/s`));
      if (job.error) details.append(element('p', job.error));
      if (active.has(job.status)) {
        details.append(button('取消', async () => { await download('cancel', {job_id: job.job_id}); }));
      } else if (job.status !== 'completed') {
        details.append(button('重试', async () => { await download('retry', {job_id: job.job_id}); }));
      }
      const targets = job.targets ?? [];
      for (const target of targets) {
        if (target.error) failedTargets.add(target.relative_path);
        if (target.state === 'verified') failedTargets.delete(target.relative_path);
      }
      if (targets.length) {
        details.append(table(['对象及落盘位置', '当前字节', '状态', 'SHA-256 / 原因'], targets.slice(0, 25).map(target => [
          target.state === 'verified'
            ? button(target.relative_path, () => preview(target.relative_path.slice('data/raw/'.length)))
            : target.relative_path,
          bytes(target.size), names[target.state] ?? target.state, target.error || target.sha256
        ])));
        if (job.target_count > targets.length) details.append(element('p', `显示前 ${number(targets.length)} / ${number(job.target_count)} 项，完整状态见任务接口。`));
      }
      if (!active.has(job.status) && seen.get(job.job_id) !== job.status) refresh = true;
      seen.set(job.job_id, job.status);
      jobs.push(details);
    }
    $('jobs').replaceChildren(...(jobs.length ? jobs : [element('p', '尚未提交下载任务。')]));
    if (refresh) {
      await download('refresh', {});
      await Promise.all([loadInventory(), loadSources()]);
    }
  } finally {
    loadingJobs = false;
  }
}

$('searchForm').onsubmit = event => {
  event.preventDefault();
  updateFilters({query: $('query').value}).catch(showInventoryError);
};
$('showPreview').onclick = () => {
  updateFilters({family: '', type: '', query: '', preview: true}).catch(showInventoryError);
  $('library').scrollIntoView({block: 'start'});
};
$('previewOnly').onchange = event => updateFilters({preview: event.target.checked}).catch(showInventoryError);
$('resetFilters').onclick = () => updateFilters({family: '', type: '', query: '', preview: false}).catch(showInventoryError);
$('prev').onclick = () => { state.offset = Math.max(0, state.offset - state.limit); loadFiles().catch(showInventoryError); };
$('next').onclick = () => { state.offset += state.limit; loadFiles().catch(showInventoryError); };
$('closePreview').onclick = () => { detailRequest++; $('details').hidden = true; };
$('refresh').onclick = async () => {
  $('refresh').disabled = true;
  try {
    await download('refresh', {});
    await Promise.all([loadInventory(), loadSources()]);
  } catch (error) {
    showInventoryError(error);
  } finally {
    $('refresh').disabled = false;
  }
};
loadInventory().then(loadSources).catch(showInventoryError);
loadJobs().catch(showError);
setInterval(() => {
  if (!document.hidden) loadJobs().catch(showError);
}, 2300);
