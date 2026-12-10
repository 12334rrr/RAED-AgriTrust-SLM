const $ = id => document.getElementById(id);
const number = value => Number(value ?? 0).toLocaleString('zh-CN');
const bytes = value => `${number(value)} B`;
const state = {source: '', query: '', offset: 0, limit: 50, total: 0};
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
    finally { node.disabled = false; }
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
  return node;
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

function selectSource(source) {
  state.source = source;
  $('prefix').value = source;
  state.offset = 0;
  loadFiles().catch(showError);
}

function showError(error) {
  $('jobs').textContent = error.message;
}

async function loadInventory() {
  const overview = await api('/api/raw/overview');
  const groups = Object.values(overview.groups);
  $('fileCount').textContent = number(overview.files);
  $('totalBytes').textContent = bytes(overview.bytes);
  $('groupCount').textContent = number(groups.length);
  const select = $('prefix');
  select.replaceChildren(new Option('全部来源', ''));
  for (const group of groups) select.add(new Option(`${group.name} (${number(group.files)})`, group.name));
  select.value = state.source;
  if (!select.value) state.source = '';
  const rows = groups.map(group => {
    const bar = element('meter');
    bar.min = 0;
    bar.max = overview.bytes;
    bar.value = group.bytes;
    const share = element('div', `${(100 * group.bytes / (overview.bytes || 1)).toFixed(2)}%`);
    share.append(bar);
    return [button(group.name, () => selectSource(group.name)), number(group.files), bytes(group.bytes),
      number(group.verified), number(group.files - group.verified), share];
  });
  $('groups').replaceChildren(rows.length ? table(['来源', '文件', '字节', '本机校验', '待核验或历史登记', `占全部 ${bytes(overview.bytes)}`], rows)
    : element('p', '本机库存为空。可在下载区获取已登记的来源样例。'));
  $('formats').replaceChildren(table(['格式', `文件数 / ${number(overview.files)}`],
    overview.formats.map(([format, count]) => [format, number(count)])));
  await loadFiles();
}

async function loadFiles() {
  const parameters = new URLSearchParams({source: state.source, q: state.query, offset: state.offset, limit: state.limit});
  const result = await api('/api/raw/files?' + parameters);
  state.total = result.total;
  $('pageInfo').textContent = `${result.total ? state.offset + 1 : 0}–${Math.min(state.offset + state.limit, result.total)} / ${number(result.total)}`;
  $('prev').disabled = state.offset === 0;
  $('next').disabled = state.offset + state.limit >= result.total;
  const rows = result.items.map(file => [
    button(file.path, () => preview(file.path)), file.source_id, file.version, file.format, bytes(file.bytes),
    names[file.status], file.upstream
  ]);
  $('files').replaceChildren(rows.length ? table(['data/raw 相对路径', '来源 ID', '版本', '格式', '字节', '状态', '上游'], rows)
    : element('p', '没有符合条件的本机文件。'));
}

async function preview(path) {
  $('previewPath').textContent = path;
  try {
    const data = await api('/api/raw/preview?path=' + encodeURIComponent(path));
    $('preview').textContent = data.text + (data.truncated ? '\n\n[… 前 64 KiB …]' : '');
  } catch (error) {
    $('preview').textContent = error.message;
  }
  $('preview').scrollIntoView({block: 'nearest'});
}

async function start(source, object) {
  const data = await download('start', object ? {source_id: source, object_id: object} : {source_id: source});
  $('jobs').prepend(element('p', `任务 ${data.job_id} 已提交。`));
  await loadJobs();
}

async function loadSources() {
  const plan = await api('/api/raw/restore');
  const catalog = await download('sources');
  $('coverage').textContent = `${plan.baseline_id ?? '无冻结基线'} · ${number(plan.baseline_files)} 个基线文件 · ${number(plan.configured_files)} 个已配置哈希校验候选 · ${number(plan.blocked)} 个待补 · 候选落盘 ${bytes(plan.configured_bytes)}，当前余量 ${bytes(plan.free_bytes)}`;
  $('restore').disabled = !plan.configured_files;
  $('restore').onclick = async () => {
    if (!confirm(`${$('coverage').textContent}\n启动已配置部分？待补文件会保留在全量验收缺口中。`)) return;
    try { await start('restore-all'); } catch (error) { showError(error); }
  };
  $('coverageTable').replaceChildren(table(['来源族', '基线', '哈希校验候选', '待补', '排除'],
    Object.entries(plan.families ?? {}).map(([key, group]) => [key, number(group.baseline_files),
      number(group.configured_files), number(group.blocked), number(group.excluded)])));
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
async function loadJobs() {
  if (loadingJobs) return;
  loadingJobs = true;
  try {
    const data = await download('jobs');
    let refresh = false;
    const jobs = [];
    failedTargets.clear();
    for (const job of data.jobs.slice().reverse()) {
      const details = element('details');
      details.open = data.jobs.length < 5 || active.has(job.status);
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
        if (targets.length > 25) details.append(element('p', `显示前 25 / ${number(targets.length)} 项，完整状态见任务接口。`));
      }
      if (!active.has(job.status) && seen.get(job.job_id) !== job.status) refresh = true;
      seen.set(job.job_id, job.status);
      jobs.push(details);
    }
    $('jobs').replaceChildren(...jobs);
    if (refresh) {
      await download('refresh', {});
      await Promise.all([loadInventory(), loadSources()]);
    }
  } finally {
    loadingJobs = false;
  }
}

$('prefix').onchange = event => selectSource(event.target.value);
$('search').onclick = () => { state.query = $('query').value; state.offset = 0; loadFiles().catch(showError); };
$('query').onkeydown = event => { if (event.key === 'Enter') $('search').click(); };
$('prev').onclick = () => { state.offset = Math.max(0, state.offset - state.limit); loadFiles().catch(showError); };
$('next').onclick = () => { state.offset += state.limit; loadFiles().catch(showError); };
$('refresh').onclick = async () => {
  try { await download('refresh', {}); await Promise.all([loadInventory(), loadSources()]); } catch (error) { showError(error); }
};
Promise.all([loadInventory(), loadSources(), loadJobs()]).catch(showError);
setInterval(() => loadJobs().catch(showError), 2000);
