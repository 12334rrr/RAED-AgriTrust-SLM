const $ = id => document.getElementById(id);
const number = value => Number(value ?? 0).toLocaleString('zh-CN');
const bytes = value => `${number(value)} B`;
const filters = new URLSearchParams(location.search);
const filesOnly = filters.get('embedded') === 'files';
const state = {family: (filters.get('family') || '').slice(0, 300), type: (filters.get('type') || '').slice(0, 300),
  query: '', preview: filters.get('preview') === 'yes', offset: 0, limit: 50};
const kinds = {json: 'JSON / JSONL', xml: 'XML / RDF', web: '网页', table: '表格',
  document: '文档', image: '图片', archive: '归档', text: '文本与许可', code: '代码与配置', other: '其他'};
const sourceNames = {};
const bytesShort = value => value >= 2 ** 30
  ? `${(value / 2 ** 30).toFixed(2)} GiB` : value >= 2 ** 20
    ? `${(value / 2 ** 20).toFixed(1)} MiB` : bytes(value);
let overview, inventoryCatalogue, fileRequest = 0, detailRequest = 0;
const selectedObjects = new Map(), submitted = new Set();
const sampleSources = {
  'pmc-metadata-20261024':'PMC 元数据',
  'cgspace-frozen-demo':'CGSpace 文本',
  'govuk-frozen-demo':'GOV.UK 附件',
  'faostat-20261024':'FAOSTAT 土地利用',
};
const sampleKinds = {'pmc-metadata-20261024': '查看 JSON 字段', 'cgspace-frozen-demo': '阅读原始文本',
  'govuk-frozen-demo': '查看 CSV 表格', 'faostat-20261024': '查看原始指标表格'};
const frozenSource = 'restore-frozen-inventory';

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
    try { await action(); } catch (error) { showError(error); }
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
  $('previewOnly').checked = state.preview;
  $('fileCount').textContent = number(overview.files);
  $('totalBytes').textContent = bytesShort(overview.bytes);
  $('totalBytes').title = bytes(overview.bytes);
  $('groupCount').textContent = `${number(Object.keys(overview.groups).length)} / ${number(overview.types.length)}`;
  $('previewCount').textContent = number(overview.previewable);
  const examples = $('previewSamples');
  const samples = Object.entries(sampleSources).filter(([key]) => overview.samples?.[key]);
  examples.replaceChildren(...samples.map(([key, title]) => {
    const action = button('', () => preview(overview.samples[key]));
    action.className = 'sample-preview';
    action.append(element('strong', title), element('span', sampleKinds[key]));
    return action;
  }));
  if (!samples.length) {
    examples.append(element('p', overview.previewable ? '选择「只看可预览」查看本机可读文件。'
      : '本机暂无可读样例。下载样例并通过核验后，这里会显示预览入口。'));
  }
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
    const basename = file.path.split('/').at(-1);
    const name = button(file.title || basename, () => preview(file.path));
    name.className = 'link';
    const directory = element('div', file.title ? basename : file.path.split('/').slice(0, -1).join('/'));
    directory.className = 'subtle';
    location.append(name, directory);
    const scope = element('div');
    scope.append(pill(file.previewable ? '可查看内容' : '文件元数据'));
    if (file.scope) scope.append(element('div', file.scope));
    const action = button(file.previewable ? '查看内容' : '查看信息', () => preview(file.path));
    action.className = file.previewable ? 'ghost preview-action' : 'link preview-action';
    action.setAttribute('aria-label', `${action.textContent} ${name.textContent}`);
    return [location, sourceNames[file.family] ?? file.family, kinds[file.type] ?? file.type,
      bytesShort(file.bytes), scope, action];
  });
  const tableNode = rows.length ? table(['文件', '来源族', '类型', '大小', '展示范围', '操作'], rows)
    : element('p', overview?.files ? '没有符合筛选条件的文件。' : '本机库存为空，可在下载区获取样例。');
  tableNode.classList.add('file-table');
  $('files').replaceChildren(tableNode);
}

async function preview(path) {
  const request = ++detailRequest;
  const dialog = $('details'), body = $('previewBody'), status = $('previewStatus'), metadata = $('previewMetadata');
  $('previewPath').textContent = path.split('/').at(-1);
  status.textContent = '正在读取原件…';
  $('fileMeta').replaceChildren();
  body.replaceChildren();
  metadata.hidden = true;
  metadata.open = false;
  $('savePreview').hidden = true;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
  try {
    const item = await api('/api/raw/detail?path=' + encodeURIComponent(path));
    if (request !== detailRequest) return;
    const fields = [['本机路径', 'data/raw/' + item.path], ['来源', sourceNames[item.family] ?? item.family], ['来源 ID', item.source_id],
      ['类型', kinds[item.type]], ['像素尺寸', item.width && item.height ? `${number(item.width)} × ${number(item.height)}` : ''],
      ['宽高比', item.width && item.height ? (item.width / item.height).toFixed(2) + ' : 1' : ''],
      ['实际字节', bytes(item.bytes)], ['版本', item.version],
      ['校验', names[item.status]], ['展示范围', item.previewable ? '可查看内容' : '文件元数据'],
      ['用途标记', item.scope], ['许可', item.licence], ['来源署名', item.credit],
      ['上游入口', item.upstream], ['SHA-256', item.sha256]];
    const useStatus = {yes: '已批准', no: '不可用', unknown: '待审核'};
    fields.push(['知识库索引', useStatus[item.uses?.index] || '待审核'], ['后训练', useStatus[item.uses?.train] || '待审核']);
    $('fileMeta').replaceChildren(...fields.filter(([, value]) => value).flatMap(([key, value]) => {
      const description = element('dd', value);
      if (key === '上游入口' && /^https:\/\//i.test(value)) {
        const link = element('a', '打开原始来源');
        link.href = value; link.target = '_blank'; link.rel = 'noreferrer'; description.replaceChildren(link);
      }
      return [element('dt', key), description];
    }));
    metadata.hidden = false;
    if (item.reading) {
      status.textContent = '题录、论文全文和用途状态可在主看板查看。';
      const link = element('a', '在主看板查阅题录与论文原件');
      link.href = '/#raw?' + new URLSearchParams({path}); link.target = '_top';
      body.append(link);
      return;
    }
    if (item.previewable) {
      const data = await api('/api/raw/preview?path=' + encodeURIComponent(path));
      if (request !== detailRequest) return;
      if (['zip', 'pdf', 'xml', 'png', 'jpeg'].includes(data.mode)) {
        status.textContent = '已登记原件可在主看板打开。';
        const labels = {zip: '打开归档成员预览', pdf: '打开原始 PDF', xml: '打开论文原文与 XML', png: '打开原始图片', jpeg: '打开原始图片'};
        const link = element('a', labels[data.mode]);
        link.href = '/#raw?' + new URLSearchParams({path}); link.target = '_top';
        body.append(link);
        return;
      }
      status.textContent = data.mode === 'bibliography' ? 'PMC 题录与原始 JSON' : data.mode === 'fields' ? '源站 JSON 的获准字段' : data.mode === 'table'
        ? (data.rows.length ? `原件表格 · 展示 ${number(data.rows.length)} 行${data.rows_remaining ? `，另有 ${number(data.rows_remaining)} 行` : ''}` : '原件仅包含表头，没有数据行。')
        : data.truncated ? '原始文本 · 展示前 64 KiB' : '原始文本';
      if (item.credit && item.licence) body.append(element('p', `${item.credit} · ${item.licence}`));
      if (data.mode === 'table') {
        if (data.caption) body.append(element('h3', data.caption));
        body.append(table(data.columns, data.rows));
      }
      if (data.fields) body.append(table(['字段', '源站值'], Object.entries(data.fields)));
      const raw = element('pre', data.text);
      raw.id = 'preview';
      if (data.mode === 'text') body.append(raw);
      else {
        const source = element('details');
        const labels = {bibliography: '展开完整原始 JSON', fields: '查看字段 JSON', table: '查看 CSV 源文本'};
        source.append(element('summary', labels[data.mode]), raw);
        body.append(source);
      }
      const save = $('savePreview');
      save.hidden = false;
      save.onclick = () => {
        const json = ['fields', 'bibliography'].includes(data.mode);
        const object = new Blob([data.text], {type: json ? 'application/json' : 'text/plain;charset=utf-8'});
        const url = URL.createObjectURL(object);
        const link = element('a');
        link.href = url;
        link.download = path.split('/').at(-1) + (data.mode === 'bibliography' ? '' : json ? '.fields.json' : '.preview.txt');
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      };
    } else {
      metadata.open = true;
      status.textContent = '该文件当前仅登记了文件信息，内容预览待审核。';
    }
  } catch (error) {
    if (request !== detailRequest) return;
    status.textContent = error.message;
  }
}

async function start(source, object) {
  const data = await download('start', object ? {source_id: source, object_id: object} : {source_id: source});
  submitted.add(data.job_id);
  $('jobMessage').textContent = `任务 ${data.job_id} 已提交。完成校验后可在本机文件中查看。`;
  await loadJobs();
}

async function loadSources() {
  if (filesOnly) {
    const review = await api('/api/raw/source-review');
    for (const [key, entry] of Object.entries(review.families ?? {})) sourceNames[key] = entry.name;
    renderFacets();
    return loadFiles();
  }
  const [plan, catalog, review] = await Promise.all([
    api('/api/raw/restore'), download('sources'), api('/api/raw/source-review')
  ]);
  const checked = review.families ?? {};
  for (const [key, entry] of Object.entries(checked)) sourceNames[key] = entry.name;
  renderFacets();
  await loadFiles();
  $('coverage').textContent = `${plan.baseline_id ?? '无冻结基线'} · ${number(plan.baseline_files)} 个基线文件 · 已登记历史原件入口 ${number(plan.configured_files)} 个，预计 ${bytesShort(plan.configured_bytes)} · 当前磁盘余量 ${bytesShort(plan.free_bytes)}`;
  const full = plan.cli_frozen_inventory;
  if (full?.configured_files) {
    $('fullCoverage').hidden = false;
    $('fullCoverage').textContent = `冻结库存 ${number(full.configured_files)} 个有恢复方案，${number(full.missing_recipes)} 个仍需要原版来源或受控历史副本。`;
    $('frozenRecovery').hidden = false;
    const select = $('frozenFamily'), selected = select.value;
    const groups = Object.entries(full.by_family ?? {});
    select.replaceChildren(new Option(`全部已登记来源 · ${number(full.configured_files)} 件`, ''),
      ...groups.map(([key, count]) => new Option(`${sourceNames[key] || key} · ${number(count)} 件`, key)));
    select.value = selected;
    $('startFrozen').onclick = async () => {
      const family = select.value;
      if (!family && !confirm(`启动 ${number(full.configured_files)} 件原件的冻结恢复与逐件核验？预计最多 ${bytesShort(full.configured_bytes)}。任务可在下载队列中查看。`)) return;
      try {await start(frozenSource, family || undefined);} catch (error) {showError(error);}
    };
  }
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
      number(overview?.groups[key]?.files), number(group.baseline_files),
      number(full?.by_family?.[key] ?? 0), number(group.baseline_files - (full?.by_family?.[key] ?? 0))
    ])));
  const unavailable = Object.entries(plan.known_unavailable ?? {});
  if (unavailable.length) {
    $('coverageTable').append(element('h3', '已实测版本不可用'),
      table(['冻结路径', '结果'], unavailable));
  }
  inventoryCatalogue = catalog;
  renderSourceTable();
  renderAlignmentReleases(catalog.items);
  $('downloadSamples').replaceChildren(...catalog.items.filter(source => source.demo && sampleSources[source.id]).map(source => {
    const sample = source.objects.find(item => item.id === source.demo);
    const size = sample?.expected_bytes == null ? '' : ` · ${bytesShort(sample.expected_bytes)}`;
    return button('下载样例 · ' + sampleSources[source.id] + size, () => start(source.id, source.demo));
  }));
}

function renderAlignmentReleases(sources) {
  const batches = new Map();
  for (const source of sources) {
    if (!source.alignment_release) continue;
    if (!batches.has(source.alignment_release)) batches.set(source.alignment_release, []);
    batches.get(source.alignment_release).push(source);
  }
  $('alignmentReleases').replaceChildren(...Array.from(batches, ([release, batch]) => {
    const group = element('section'); group.className = 'alignment-batch';
    const summary = element('p');
    const targets = batch.reduce((sum, source) => sum + source.object_count, 0);
    const aligned = batch.reduce((sum, source) => sum + source.aligned, 0);
    summary.append(element('strong', `同版原件 · ${number(aligned)} / ${number(targets)} 已核验`),
      document.createTextNode(` · ${release}`));
    const scope = element('p', batch.map(source => `${source.name} ${source.aligned}/${source.object_count}`).join(' · '));
    scope.className = 'subtle';
    const run = button(aligned === targets ? '重新核验本批次' : '下载并对齐本批次', async () => {
      for (const source of batch) await start(source.id);
    });
    group.append(summary, scope, run);
    return group;
  }));
}

function renderSourceTable() {
  if (!inventoryCatalogue) return;
  const query = $('sourceQuery').value.trim().toLowerCase();
  const sources = inventoryCatalogue.items.filter(source => !query
    || [source.id, source.name, source.family, sourceNames[source.family]].some(value => value?.toLowerCase().includes(query))
    || source.objects.some(item => item.id.toLowerCase().includes(query)));
  $('sourceCount').textContent = `${number(sources.length)} / ${number(inventoryCatalogue.items.length)} 个登记来源`;
  const rows = sources.map(source => {
    const options = element('div');
    options.className = 'source-actions';
    const select = element('select');
    select.setAttribute('aria-label', (sourceNames[source.family] ?? source.id) + ' 的对象');
    select.add(new Option('选择具体对象', ''));
    for (const object of source.objects) {
      const label = object.expected_bytes == null ? '上限 ' : '';
      select.add(new Option(`${object.id} · ${object.format} · ${label}${bytesShort(object.expected_bytes ?? object.max_bytes)}`, object.id));
    }
    const chosen = element('p');
    chosen.className = 'subtle';
    select.value = selectedObjects.get(source.id) ?? '';
    const selectObject = () => {
      selectedObjects.set(source.id, select.value);
      const object = source.objects.find(item => item.id === select.value);
      chosen.textContent = object ? '文件名 ' + object.path.split('/').at(-1) : '';
    };
    select.onchange = selectObject;
    selectObject();
    options.append(select, button('下载所选对象', async () => {
      if (!select.value) throw new Error('请先选择一个对象。');
      await start(source.id, select.value);
    }), button('下载此来源', async () => {
      if (confirm(`下载 ${sourceNames[source.family] ?? source.id} 的 ${number(source.object_count)} 个对象？总大小${source.bytes_is_exact ? '约 ' : '上限 '}${bytesShort(source.bytes)}。`)) {
        await start(source.id);
      }
    }), chosen);
    if (source.demo) options.prepend(button('下载演示样例', () => start(source.id, source.demo)));
    const details = element('details');
    details.append(element('summary', sourceNames[source.family] ?? source.id), element('p', source.description));
    for (const url of source.entries) {
      if (!url.startsWith('https://')) continue;
      const link = element('a', '发布入口');
      link.href = url; link.target = '_blank'; link.rel = 'noreferrer';
      details.append(link, ' ');
    }
    return [details, source.name, source.run_id, number(source.object_count),
      (source.bytes_is_exact ? '' : '上限 ') + bytesShort(source.bytes),
      `通过 ${number(source.verified)} / 待下载 ${number(source.missing)} / 最近失败 ${number(source.objects.filter(o => failedTargets.has(o.path)).length)}`,
      options];
  });
  $('sources').replaceChildren(rows.length ? table(['来源 / 入口', '范围', '版本', '对象', '大小', '本机状态', '操作'], rows)
    : element('p', '没有匹配的来源。'));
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
    for (const job of data.jobs.slice().sort((a,b) => b.created_at.localeCompare(a.created_at))) {
      const details = element('details');
      details.dataset.job = job.job_id;
      details.open = opened.get(job.job_id) ?? (data.jobs.length < 5 || active.has(job.status));
      const name = job.source_id === frozenSource ? `冻结库存恢复${job.object_id ? ' · ' + (sourceNames[job.object_id] || job.object_id) : ''}`
        : inventoryCatalogue?.items.find(source => source.id === job.source_id)?.name ?? job.source_id;
      details.append(element('summary', `${name} · ${job.job_id} · ${names[job.status] ?? job.status}`));
      const bar = element('progress');
      bar.max = 100;
      if (job.bytes_is_exact && job.percent != null) bar.value = job.percent;
      else if (!active.has(job.status)) bar.value = job.target_count ? 100 * job.target_verified / job.target_count : 0;
      bar.setAttribute('aria-label', '本机获取进度');
      const status = job.bytes_is_exact ? ` / ${bytesShort(job.expected_bytes)}` : ' · 总字节数未知';
      details.append(bar, element('p', `已校验 ${number(job.target_verified)} / ${number(job.target_count)} 个对象 · 本机已收到或复用 ${bytesShort(job.transferred_bytes)}${status}`));
      if (job.phase === 'verifying') details.append(element('p', '正在从磁盘重新计算哈希。'));
      if (job.by_family && Object.keys(job.by_family).length) {
        const breakdown = element('details');
        breakdown.append(element('summary', '按来源查看已核验数'), table(['来源族', '已核验'],
          Object.entries(job.by_family).map(([family, count]) => [sourceNames[family] || family, number(count)])));
        details.append(breakdown);
      }
      if (job.verification_report) details.append(element('p', '逐件核验报告 · ' + job.verification_report));
      if (job.baseline_missing_recipes) details.append(element('p', `${number(job.baseline_missing_recipes)} 个基线文件缺少原版恢复方案。`));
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
        details.append(table(['对象', '当前字节', '状态', 'SHA-256 / 原因'], targets.slice(0, 25).map(target => [
          target.state === 'verified' ? originalLink(target.relative_path) : target.relative_path.split('/').at(-1),
          bytes(target.size), names[target.state] ?? target.state, target.error || target.sha256
        ])));
        if (job.target_count > targets.length) details.append(element('p', `显示前 ${number(targets.length)} / ${number(job.target_count)} 项，完整状态见任务接口。`));
      }
      if (!active.has(job.status) && (seen.has(job.job_id) || submitted.has(job.job_id)) && seen.get(job.job_id) !== job.status) {
        refresh = true;
        submitted.delete(job.job_id);
      }
      seen.set(job.job_id, job.status);
      jobs.push(details);
    }
    $('jobs').replaceChildren(...(jobs.length ? jobs : [element('p', '尚未提交下载任务。')]));
    if (refresh) {
      await download('refresh', {});
      await loadInventory();
      await loadSources();
      if (window.parent !== window) window.parent.postMessage({type:'agritrust-inventory-updated'}, location.origin);
    }
  } finally {
    loadingJobs = false;
  }
}

function originalLink(path) {
  const link = element('a', path.split('/').at(-1));
  link.href = '/#raw?' + new URLSearchParams({path: path.replace(/^data\/raw\//, '')});
  link.target = '_top';
  link.addEventListener('click', async event => {
    event.preventDefault();
    try {await download('refresh', {}); window.top.location.href = link.href;}
    catch (error) {showInventoryError(error);}
  });
  return link;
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
$('closePreview').onclick = () => $('details').close();
$('details').addEventListener('close', () => {if (!$('details').open) detailRequest++;});
$('refresh').onclick = async () => {
  $('refresh').disabled = true;
  try {
    await download('refresh', {});
    await Promise.all([loadInventory(), loadSources()]);
    if (window.parent !== window) window.parent.postMessage({type: 'agritrust-inventory-updated'}, location.origin);
  } catch (error) {
    showInventoryError(error);
  } finally {
    $('refresh').disabled = false;
  }
};
$('sourceQuery').oninput = renderSourceTable;
$('sourceQuery').value = (filters.get('source') || '').slice(0, 300);
loadInventory().then(loadSources).catch(showInventoryError);
if (filesOnly) {
  window.addEventListener('message', event => {
    if (event.origin === location.origin && event.source === window.parent && event.data?.type === 'agritrust-inventory-refresh') {
      loadInventory().catch(showInventoryError);
    }
  });
} else {
  loadJobs().catch(showError);
  setInterval(() => {
    if (!document.hidden) loadJobs().catch(showError);
  }, 2300);
}
