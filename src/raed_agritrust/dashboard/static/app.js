import {bindDrawer, decorateIcons, icon as navigationIcon, link, markNavigation, read, setupNavigation} from './shell.js';
import {renderMedia} from './media.js';
import {buildCharts, buildRawCharts, rawTypeNames, num, bytes, compact, pct, stateNames, purposeNames} from './charts.mjs';

const $ = id => document.getElementById(id);
const make = (tag, className = '', text = '') => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== '') node.textContent = String(text);
  return node;
};
const chartPages = new Set(['overview', 'gallery', 'sources', 'quality', 'storage']);
const pilotPaths = {'/pilot': 'overview', '/pilot/consult': 'consult', '/pilot/knowledge': 'knowledge',
  '/pilot/distill': 'distill', '/pilot/eval': 'eval', '/pilot/model': 'model', '/defense': 'defense'};
const sections = {
  pilot: ['课题试运营', '课题试运营', '查看课题实测证据、咨询演示与验收缺口。'],
  overview: ['数据总览', '农业可信数据观测台', '面向农户与基层农技人员的农业可信咨询研究系统。', '规范化快照图表'],
  knowledge: ['当前统一语料', '当前统一语料', '浏览当前已建索引的真实片段，检索正文并核对来源、许可和原文位置。', '当前语料 · 只读浏览'],
  wiki: ['维基百科正文', '维基百科正文', '浏览中英文农业候选的完整解析正文、原文、表格、模板与引用；候选解析量与已获准知识分别计数。', '维基解析 · 全部候选'],
  workbench: ['研究与加工', '研究与加工', '打开资料库、资格审查、评审和训练工具。'],
  acquisition: ['获取进度', '获取进度', '查看各来源的获取、处理与隔离记录；下载和候选数量不计作合格知识。', '获取与处理队列'],
  sources: ['来源与画像', '来源与画像', '比较规模、产率、质量构成和风险信号；语言、年份、领域词与字段完整性，保留原始分布与未知项。', '九类来源 · 内容画像'],
  quality: ['质量与用途', '质量与用途', '理解去重、审核缺口与用途阻断，追踪正式合格数量。', '质量、授权与验收缺口'],
  browse: ['原始文件与快照', '原始文件与快照', '先看本机原件，可切换至规范记录和发布数据。', '快照浏览 · 来源可筛选'],
  acceptance: ['达标与校验', '达标与校验', 'R1–R9 逐项核算，候选、自动发布和正式验收分别展示；数量与缺口以当前运行清单为准。', '达标核算 · 审计口径'],
  storage: ['存储与运行', '存储与运行', '文件体积、行数、阶段耗时与资源观察，不再需要直接打开大文件。', '文件与处理过程'],
  gallery: ['全部图表', '全部图表', '按来源和图形类型筛选，可放大、查看统计数据或导出。', '图表与统计'],
  download: ['数据下载', '下载与恢复', '从登记来源获取原件、查看校验结果和本机库存。', '原始数据获取'],
  media: ['影像资料', '影像资料', '查看本机图片的来源、许可与登记状态。'],
  help: ['使用帮助', '使用帮助', '查看本机运行方式与数据版本要求。'],
};
const sectionAliases = {explorer: 'browse', raw: 'browse', releaseData: 'browse', readiness: 'acceptance',
  audit: 'acceptance', content: 'sources', qualification: 'workbench'};
const researchTools = {
  'project-knowledge': ['项目知识库', '盘点 ZIP、跟踪清洗进度并检索已发布数据', 'knowledge'],
  library: ['可用资料库', '查阅已整理的可用正文和资料', 'knowledge'],
  download: ['加工数据下载', '下载并验证已发布的加工数据', 'download'],
  'quality-data': ['原文资格加工', '查验原文条件、风险及处理结论', 'quality'],
  'data-foundation': ['逐用途数据交付', '核对逐用途决策及其交付清单', 'catalog'],
  qualification: ['用途资格审核', '查看逐条用途资格和规则证据', 'audit'],
  'r1-qualification': ['R1 资格证据', '检索 R1 机器规则与资格记录', 'acceptance'],
  'expert-review': ['专家送审', '查阅送审批次及记录', 'search'],
  'training-data': ['训练数据', '查阅已发布的证据问答及训练出口', 'storage'],
  'text-training': ['正文训练数据', '查看段落正文与下载出口', 'knowledge'],
};
const workbenchChecks = {
  'project-knowledge': '/api/project-knowledge', library: '/api/library',
  download: '/api/download-catalog', 'quality-data': '/api/quality-data',
  'data-foundation': '/api/data-foundation', qualification: '/api/qual-runs',
  'r1-qualification': '/api/r1-auto-qualification', 'expert-review': '/api/expert-review',
  'training-data': '/api/training-data', 'text-training': '/api/text-training',
};
const state = {view: 'overview', browseTab: 'records', acceptTab: 'r9', source: '', search: '', kind: '', snapshot: null, historical: null,
  chartView: 'current', chartSources: {}, rawInventory: null, charts: [], recordsTab: 'records', researchTool: '',
  cursors: [0], page: 0, next: null, request: 0, index: null, chartDialog: null, recordToken: 0,
  recordsMode: 'json', pageSize: 10, rawFilters: {family: '', type: '', q: '', preview: 'yes', offset: 0},
  openRaw: null, rawRequest: 0, rawDetailToken: 0, sampleRequest: 0,
  releaseRun: '', releaseFile: '', releaseCursor: 0, releaseF1: '', releaseF2: '', releaseQ: '', releaseToken: 0, releaseTilesDone: false};
Object.assign(state, {knowledgeQuery: '', knowledgeScope: 'math_safe_candidate', knowledgeView: '', knowledgeCursors: [0], knowledgePage: 0, knowledgeToken: 0, acquisitionToken: 0, knowledgeRun: ''});
Object.assign(state, {wikiQuery: '', wikiLanguage: '', wikiCursors: [0], wikiPage: 0, wikiToken: 0, wikiDetailToken: 0});
let observer, sizeObserver, dialogSizeObserver, dialogInstance, toastTimer;
const instances = new Map();

function toast(message) {
  $('toast').textContent = message;
  $('toast').hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {$('toast').hidden = true;}, 3500);
}

const api = read;

function saveFile(content, name, type) {
  const blob = new Blob([content], {type});
  const url = URL.createObjectURL(blob);
  const link = make('a');
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function downloadImage(instance, name) {
  const link = make('a');
  link.href = instance.getDataURL({type: 'png', pixelRatio: 2, backgroundColor: getComputedStyle(document.documentElement).getPropertyValue('--surface').trim()});
  link.download = name;
  document.body.append(link); link.click(); link.remove();
}

function csv(rows) {
  const keys = [...new Set(rows.flatMap(row => Object.keys(row)))];
  const cell = value => {
    const string = value == null ? '' : typeof value === 'object' ? JSON.stringify(value) : String(value);
    const safe = typeof value === 'string' && /^[=+@\-\t\r]/.test(string) ? "'" + string : string;
    return '"' + safe.replaceAll('"', '""') + '"';
  };
  return '\ufeff' + [keys.map(cell).join(','), ...rows.map(row => keys.map(key => cell(row[key])).join(','))].join('\r\n');
}

function table(headers, rows, renderer) {
  const wrapper = make('div', 'table-wrap'), node = make('table');
  wrapper.tabIndex = 0;
  wrapper.setAttribute('role', 'region');
  wrapper.setAttribute('aria-label', '统计表，可横向滚动');
  const head = make('thead'), hrow = make('tr');
  for (const header of headers) {const cell = make('th', '', header); cell.scope = 'col'; hrow.append(cell);}
  head.append(hrow); node.append(head);
  const body = make('tbody');
  rows.forEach((row, i) => {const tr = make('tr'); renderer(tr, row, i); body.append(tr);});
  node.append(body); wrapper.append(node);
  return wrapper;
}

function simpleTable(rows) {
  if (!rows.length) return make('div', 'empty', '没有可展示的数据行。');
  const keys = [...new Set(rows.flatMap(row => Object.keys(row)))];
  return table(keys, rows, (tr, row) => keys.forEach(key => {
    const value = row[key];
    tr.append(make('td', typeof value === 'number' ? 'numeric' : '', value == null ? '—' : typeof value === 'number' ? num(value) : typeof value === 'object' ? JSON.stringify(value) : value));
  }));
}

function badge(text, kind = '') {return make('span', 'badge ' + kind, text);}
function button(text, action, className = 'button subtle') {
  const node = make('button', className, text); node.type = 'button'; node.addEventListener('click', action); return node;
}
function panel(title, description) {
  const box = make('div', 'table-panel'), head = make('div', 'panel-heading'), titleBox = make('div');
  titleBox.append(make('h3', '', title), make('p', '', description)); head.append(titleBox); box.append(head); return {box, head};
}

let setNavigationOpen;
function updateNavigation() {
  const route = state.view === 'pilot' ? location.pathname : state.view === 'download' ? '/download' :
    state.view === 'acceptance' && state.acceptTab === 'audit' ? 'audit' : state.view;
  markNavigation($('navigation'), state.view === 'browse' && state.rawFilters.type === 'image' ? 'media' : route, $('breadcrumbSection'), sections[state.view][0]);
}

function updateMetrics() {
  const data = state.snapshot, all = Object.entries(data.summary.per_source).filter(([name]) => !state.source || name === state.source);
  const total = key => all.reduce((acc, [, item]) => acc + (item[key] || 0), 0);
  const sourceInput = data.input.sources.filter(item => !state.source || item.source === state.source);
  const metrics = [
    ['原始输入', num(total('input_records')), '条', '原始输入条目 · 含互斥终态', false, state.source ? '筛选' : '全部'],
    ['规范记录', num(total('canonical_records')), '条', '含候选 / 待审 / 拒绝 / 题录', false, state.source ? '筛选' : '全部'],
    ['候选唯一片段', num(total('candidate_unique_chunks')), '个', '正文精确不同 · 尚未正式放行', false, state.source ? '筛选' : '全部'],
    ['原始可浏览文件', num(sourceInput.reduce((n, item) => n + item.files, 0)), '份', '当前快照及扩展登记 · 按路径去重', false, state.source ? '筛选' : '全部'],
    ['清洗快照体积', data.audit.resources?.final_logical_run_bytes == null ? '—' : (data.audit.resources.final_logical_run_bytes / 2 ** 30).toFixed(2), 'GiB', '审计时逻辑文件量 · 含分片副本', false, '全量'],
    ['该快照正式片段', num(data.summary.counts.formal_index_chunks), '个', '本处理快照口径 · 不等于可检索总量', true, '快照']
  ];
  $('metrics').replaceChildren(...metrics.map(([label, value, unit, note, warning, scope]) => {
    const box = make('article', 'metric' + (warning ? ' warning' : ''));
    const line = make('div', 'metric-label'); line.append(make('span', '', label), make('span', 'metric-scope', scope));
    const number = make('div', 'metric-value', value); number.append(make('span', 'metric-unit', unit));
    box.append(line, number, make('div', 'metric-note', note), make('div', 'metric-bar')); return box;
  }));
  releaseTiles();
}

let releaseReqPromise = null, releaseReqRun = '';
async function releaseReq() {
  if (!state.releaseRun) {
    const runs = (await api('/api/release-runs')).runs.filter(item => item.overall_status);
    if (!runs.length) throw new Error('尚未生成自动发布运行，请先完成数据重建。');
    state.releaseRun = runs[0].run_id;
  }
  if (releaseReqRun !== state.releaseRun) {releaseReqRun = state.releaseRun; releaseReqPromise = null;}
  if (!releaseReqPromise) releaseReqPromise = api('/api/release-requirements', {run: state.releaseRun}).catch(error => {releaseReqPromise = null; throw error;});
  return releaseReqPromise;
}
async function releaseTiles() {
  try {
    const req = await releaseReq();
    if (state.view !== 'overview' && state.view !== 'browse' && state.view !== 'acceptance') return;
    const c = req.role_counts || {};
    const extras = [
      ['所选发布运行片段', num(c.knowledge_corpus || 0), '个', '历史发布清单 · 不与当前统一索引相加', 'overview acceptance'],
      ['发布普通QA', num(c.ordinary_training || 0), '条', '规则核验 · 事实性未校准', 'overview acceptance'],
      ['自动评测条目', num(c.automatic_evaluation || 0), '题', '维度和安全子集以当前清单为准', 'overview acceptance'],
      ['教师试点（R3 待扩量）', num(c.teacher_pilot || 0), '条', 'teacher_pending_expert · 正式R3=0', 'overview'],
    ];
    for (const [label, value, unit, note, views] of extras) {
      if (!views.includes(state.view)) continue;
      const box = make('article', 'metric');
      const line = make('div', 'metric-label'); line.append(make('span', '', label), make('span', 'metric-scope', 'v2 发布'));
      const number = make('div', 'metric-value', value); number.append(make('span', 'metric-unit', unit));
      box.append(line, number, make('div', 'metric-note', note), make('div', 'metric-bar'));
      $('metrics').append(box);
    }
  } catch {/*发布清单不可读时静默跳过，主指标不受影响*/}
}

function chartInstance(container, descriptor) {
  if (!window.echarts) throw new Error('本地图表组件未加载。');
  const instance = echarts.init(container, null, {renderer: 'canvas'});
  instance.setOption(descriptor.option);
  container.setAttribute('role', 'img');
  container.setAttribute('aria-label', descriptor.title + '；' + descriptor.note);
  if (descriptor.filterField) {
    instance.on('click', params => {
      const value = descriptor.filterField === 'type'
        ? Object.keys(rawTypeNames).find(key => rawTypeNames[key] === params.name)
        : params.name;
      if (value) {
        const filters = new URLSearchParams({[descriptor.filterField]: value});
        if (descriptor.filterField === 'type' && descriptor.family) filters.set('family', descriptor.family);
        if (descriptor.id === 'raw-preview-by-family') filters.set('preview', 'yes');
        location.hash = 'raw?' + filters;
      }
    });
  } else if (descriptor.id === 'source-volume' || descriptor.id === 'source-treemap') {
    instance.on('click', params => {
      if (Object.hasOwn(state.chartSources, params.name)) {
        state.source = params.name; $('sourceFilter').value = params.name; resetRecordPage(); render(); toast('已筛选来源：' + params.name);
      }
    });
  }
  return instance;
}

function disposeCardCharts() {
  observer?.disconnect();
  sizeObserver?.disconnect();
  for (const item of instances.values()) item.instance?.dispose();
  instances.clear();
}

function drawCharts() {
  disposeCardCharts();
  $('chartGrid').replaceChildren();
  const highlights = ['raw-family', 'raw-types', 'raw-volume', 'raw-checks'];
  const sources = ['raw-family', 'raw-types', 'raw-preview-by-family', 'raw-checks', 'raw-image-formats'];
  const quality = ['raw-checks', 'raw-preview-coverage', 'raw-preview-by-family'];
  const live = state.chartView !== 'historical';
  const scoped = state.charts.filter(item => state.view === 'gallery' || item.section === state.view ||
    (live && ({overview: highlights, sources, quality}[state.view] || []).includes(item.id)));
  if (live && state.view === 'overview' && scoped.every(item => item.id.startsWith('raw-'))) {
    scoped.splice(0, scoped.length, ...highlights.map(id => scoped.find(chart => chart.id === id)).filter(Boolean));
  }
  const visible = scoped.filter(item => (!state.kind || item.kind === state.kind) &&
    (!state.chartStatus || (state.chartStatus === 'data') === Boolean(item.rows.length)) &&
    (!state.search || `${item.id} ${item.title} ${item.kind} ${item.note}`.toLowerCase().includes(state.search.toLowerCase())));
  $('chartCount').textContent = `${visible.length} 张图表`;
  $('chartGrid').hidden = false;
  if (!visible.length) {
    const empty = make('div', 'empty');
    empty.append(make('h3', '', '没有匹配的图表'), make('p', '', '尝试重置筛选，或切换资料范围。'));
    $('chartGrid').append(empty);
    return;
  }
  function initialize(item) {
    if (!item.visible || item.failed || !item.container.clientWidth || !item.container.clientHeight) return;
    try {
      if (item.instance) item.instance.resize({silent: true});
      else item.instance = chartInstance(item.container, item.descriptor);
      if (item.exportButton) item.exportButton.disabled = false;
    } catch (error) {
      window.echarts?.getInstanceByDom(item.container)?.dispose();
      item.failed = true;
      item.container.classList.add('chart-empty');
      item.container.textContent = '暂时无法绘制。可打开数据表查阅统计。';
      console.error(item.descriptor.id, error);
    }
  }
  observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      const item = instances.get(entry.target.dataset.chartId);
      if (!item || !entry.isIntersecting) continue;
      item.visible = true;
      requestAnimationFrame(() => initialize(item));
      observer.unobserve(entry.target);
    }
  }, {rootMargin: '220px 0px'});
  sizeObserver = new ResizeObserver(entries => {
    for (const entry of entries) {
      const item = instances.get(entry.target.dataset.chartId);
      if (item) initialize(item);
    }
  });
  const icons = {bar:'bar', pie:'donut', treemap:'treemap', sunburst:'sunburst', sankey:'sankey',
    heatmap:'heatmap', radar:'radar', graph:'network', parallel:'sankey', scatter:'scatter',
    line:'line', funnel:'filter', gauge:'quality', tree:'sources', boxplot:'storage', custom:'gantt'};
  visible.forEach((descriptor, index) => {
    const card = make('article', 'chart-card');
    card.dataset.chartId = descriptor.id;
    const heading = make('div', 'chart-heading'), title = make('div', 'card-title');
    title.append(navigationIcon(icons[descriptor.option.series?.[0]?.type] || 'gallery', 'chart-icon'),
      make('span', 'chart-number', String(index + 1).padStart(2, '0')),
      make('h3', '', descriptor.title));
    const tools = make('div', 'card-actions');
    const expand = button('放大', () => openChart(descriptor), '');
    expand.prepend(navigationIcon('fullscreen'));
    tools.append(expand);
    heading.append(title, tools);
    const sub = make('div', 'chart-subheading');
    sub.append(badge(descriptor.kind), make('span', 'scope-tag', descriptor.scope),
      make('span', 'scope-tag', state.chartView === 'historical' ? state.historical?.run.client_date :
        descriptor.id.startsWith('raw-') && state.rawInventory?.scanned_at ? formatTime(state.rawInventory.scanned_at) : ''));
    const container = make('div', 'chart'); container.dataset.chartId = descriptor.id;
    const summary = make('p', 'chart-note', descriptor.note);
    const options = make('div', 'figure-footer');
    const toggle = button('数据表', () => {
      const tableVisible = container.hidden;
      container.hidden = !tableVisible;
      data.hidden = tableVisible;
      toggle.lastChild.textContent = tableVisible ? '数据表' : '返回图表';
      toggle.setAttribute('aria-pressed', String(!tableVisible));
    });
    toggle.prepend(navigationIcon('table'));
    toggle.setAttribute('aria-pressed', 'false');
    const data = simpleTable(descriptor.rows); data.hidden = true;
    const exportButton = button('PNG', () => {
      const instance = instances.get(descriptor.id)?.instance;
      if (instance) downloadImage(instance, descriptor.id + '.png');
    });
    exportButton.disabled = true;
    exportButton.title = descriptor.rows.length ? '图表绘制后可保存 PNG' : '无数据，无法生成 PNG';
    const exportCSV = button('CSV', () => saveFile(csv(descriptor.rows), descriptor.id + '.csv', 'text/csv;charset=utf-8'));
    exportCSV.disabled = !descriptor.rows.length;
    exportCSV.title = descriptor.rows.length ? '导出统计表 CSV' : '无数据，无法生成 CSV';
    options.append(toggle, exportButton, exportCSV);
    card.append(heading, sub, container, data, summary, options);
    $('chartGrid').append(card);
    if (!descriptor.rows.length) {
      container.classList.add('chart-empty');
      container.textContent = '当前统计未提供该维度。可切换来源或资料范围。';
      return;
    }
    instances.set(descriptor.id, {container, descriptor, exportButton});
    observer.observe(container);
    sizeObserver.observe(container);
  });
}

function displayDialogChart() {
  const host = $('dialogChart');
  const descriptor = state.chartDialog;
  if (host.hidden || !host.clientWidth || !host.clientHeight || !descriptor.rows.length) return;
  try {
    if (dialogInstance) dialogInstance.resize({silent: true});
    else dialogInstance = chartInstance(host, descriptor);
    $('downloadChart').disabled = false;
  } catch {
    window.echarts?.getInstanceByDom(host)?.dispose();
    host.classList.add('chart-empty');
    host.textContent = '暂时无法绘制，可切换到数据表。';
  }
}

function openChart(descriptor, showTable = false) {
  state.chartDialog = descriptor;
  $('dialogTitle').textContent = descriptor.title;
  $('dialogKind').textContent = descriptor.kind + ' · ' + descriptor.scope;
  $('dialogNote').textContent = descriptor.note;
  $('dialogData').replaceChildren(simpleTable(descriptor.rows));
  $('dialogChart').replaceChildren();
  $('dialogChart').classList.toggle('chart-empty', !descriptor.rows.length);
  if (!descriptor.rows.length) $('dialogChart').textContent = '当前统计未提供该维度。';
  $('dialogData').hidden = !showTable;
  $('dialogChart').hidden = showTable;
  $('downloadCsv').disabled = !descriptor.rows.length;
  $('downloadChart').disabled = true;
  $('downloadChart').title = descriptor.rows.length ? '绘制完成后可保存 PNG' : '无数据，无法生成 PNG';
  $('chartDialog').showModal();
  dialogSizeObserver = new ResizeObserver(displayDialogChart);
  dialogSizeObserver.observe($('dialogChart'));
}

function resetRecordPage() {state.cursors = [0]; state.page = 0; state.next = null; state.request++;}

function selectField(label, id, entries, value = '') {
  const wrapper = make('label', '', label), select = make('select'); select.id = id;
  for (const [key, text] of entries) {const option = make('option', '', text); option.value = key; select.append(option);}
  select.value = value; wrapper.append(select); return wrapper;
}

function browseTabs() {
  const tabs = make('div', 'page-buttons');
  for (const [key, label] of [['raw', '本机原始文件'], ['records', '规范记录'], ['release', '发布数据']]) {
    const active = state.browseTab === key;
    const tab = button(label, () => {state.browseTab = key; render();}, active ? 'button pri' : 'button subtle');
    tab.setAttribute('aria-pressed', String(active));
    tab.disabled = key === 'records' && !state.snapshot || key === 'release' && state.capabilities?.releases?.status === 'not_published';
    if (tab.disabled) {
      tab.textContent += key === 'records' ? ' · 待挂载' : ' · 未发布';
      tab.title = '核对本机发布版本后刷新';
    }
    tabs.append(tab);
  }
  return tabs;
}

function renderExplorer() {
  $('explorer').replaceChildren(browseTabs());
  const tabs = make('div', 'tabs');
  for (const [key, title] of [['records', '规范记录'], ['files', '数据文件与出口']]) {
    const btn = button(title, () => {state.recordsTab = key; renderExplorer();}, 'tab-button' + (state.recordsTab === key ? ' active' : ''));
    tabs.append(btn);
  }
  $('explorer').append(tabs);
  if (state.recordsTab === 'files') {renderFiles(); return;}
  const {box, head} = panel('规范记录浏览', '这是清洗后的统一契约 JSON。原始 JSON、XML 和 Parquet 字段可在“本机原始文件”查看对应原件和获准预览。');
  head.append(badge(state.source || '全部来源'));
  const mode = make('div', 'tabs');
  for (const [key, title] of [['json', 'JSON 分页'], ['table', '表格列表']]) mode.append(button(title, () => {state.recordsMode = key; if (!(key === 'json' ? [5, 10, 20] : [10, 20, 50]).includes(state.pageSize)) state.pageSize = 10; resetRecordPage(); renderExplorer();}, 'tab-button' + (state.recordsMode === key ? ' active' : '')));
  mode.append(button('查看原始文件', () => {location.hash = '#raw';}, 'text-button')); box.append(mode);
  const status = make('div', 'index-status'); status.id = 'indexStatus'; box.append(status); updateIndexMessage();
  const controls = make('form', 'explorer-controls');
  const previous = state.recordFilters || {};
  controls.append(selectField('质量状态', 'recordState', [['', '全部状态'], ...['content_candidate', 'needs_review', 'rejected_content', 'metadata_only'].map(key => [key, stateNames[key]])], previous.state),
    selectField('高风险信号', 'recordRisk', [['', '全部'], ['1', '有高风险信号'], ['0', '无高风险信号']], previous.risk),
    selectField('基准 / 评测来源', 'recordBenchmark', [['', '全部'], ['1', '基准 / 评测来源'], ['0', '其他来源']], previous.benchmark));
  const idLabel = make('label', '', '记录 ID 前缀'), input = make('input'); input.id = 'recordPrefix'; input.placeholder = '4–64 位十六进制前缀'; input.value = previous.prefix || ''; idLabel.append(input); controls.append(idLabel);
  const query = make('button', 'button', '应用筛选'); query.type = 'submit'; controls.append(query);
  controls.append(selectField('每页条数', 'recordPageSize', (state.recordsMode === 'json' ? [5, 10, 20] : [10, 20, 50]).map(value => [String(value), String(value)]), String(state.pageSize)));
  controls.addEventListener('submit', event => {
    event.preventDefault(); state.pageSize = Number($('recordPageSize').value); state.recordFilters = {state: $('recordState').value, risk: $('recordRisk').value, benchmark: $('recordBenchmark').value, prefix: $('recordPrefix').value.trim()}; resetRecordPage(); loadRecords();
  });
  box.append(controls);
  const rows = make('div'); rows.id = 'recordRows'; box.append(rows);
  const pagination = make('div', 'pagination');
  const text = make('span'); text.id = 'recordPaginationText';
  const pages = make('div', 'page-buttons');
  const prev = button('上一页', () => {if (state.page > 0) {state.page--; loadRecords();}}); prev.id = 'recordPrev';
  const next = button('下一页', () => {if (state.next != null) {state.page++; state.cursors[state.page] = state.next; loadRecords();}}); next.id = 'recordNext';
  pages.append(prev, next); pagination.append(text, pages); box.append(pagination); $('explorer').append(box); loadRecords();
}

function updateIndexMessage() {
  const node = $('indexStatus'); if (!node) return;
  const index = state.index;
  if (!index) {node.textContent = '正在读取记录浏览状态…'; return;}
  if (index.status === 'ready') {node.hidden = true; return;}
  node.hidden = false; node.replaceChildren();
  if (index.status === 'failed') {node.textContent = index.error + '；仍可在“数据文件与出口”分页预览。'; return;}
  node.append(make('div', '', `正在准备记录浏览索引：${num(index.rows)} / ${num(index.total)} 条。图表已可正常浏览。${index.phase === 'create_indexes' ? '正在建立筛选索引。' : ''}`));
  const track = make('div', 'progress-track'), fill = make('div', 'progress-fill'); fill.style.width = `${Math.min(100, pct(index.rows, index.total))}%`; track.append(fill); node.append(track);
}

async function loadRecords() {
  if (!$('recordRows')) return;
  const generation = ++state.request;
  $('recordRows').textContent = '正在读取当前页…';
  $('recordPrev').disabled = true; $('recordNext').disabled = true;
  try {
    const data = await api('/api/records', {source: state.source, ...(state.recordFilters || {}), after: state.cursors[state.page], limit: state.pageSize, json: state.recordsMode === 'json' ? '1' : '0'});
    if (generation !== state.request || !$('recordRows')) return;
    state.index = data.index; updateIndexMessage();
    if (!data.ready) {$('recordRows').replaceChildren(make('div', 'empty', '索引准备完成后会自动加载这一页。也可先使用出口文件分页预览。')); return;}
    state.next = data.next_cursor;
    const t = table(['来源 / 语种', '质量状态', '拆分 / 类型', '正文预览', '详情'], data.items, (tr, row) => {
      tr.classList.add('interactive-row');
      tr.addEventListener('click', event => {if (!event.target.closest('button,a')) openRecord(row.rid);});
      const origin = make('td'); origin.append(make('div', '', row.source), make('small', 'mono', row.language || '—')); tr.append(origin);
      const quality = make('td'); quality.append(badge(stateNames[row.state] || row.state, row.state === 'needs_review' ? 'warning' : row.state === 'rejected_content' ? 'danger' : ''));
      if (row.risk) quality.append(make('br'), badge('高风险信号', 'danger'));
      if (row.benchmark) quality.append(make('br'), badge('基准 / 评测', 'warning')); tr.append(quality);
      const split = make('td'); split.append(make('div', '', row.split || '—'), make('small', 'mono', row.type || '—')); tr.append(split);
      const snippet = make('td', 'record-snippet'); snippet.append(make('div', '', row.snippet), make('span', 'mono', row.rid)); tr.append(snippet);
      const action = make('td'); action.append(button('查看', () => openRecord(row.rid), 'button subtle row-action')); tr.append(action);
    });
    const jsonRows = make('div', 'json-record-list');
    if (state.recordsMode === 'json') for (const row of data.items) {
      const card = make('details', 'json-record'); card.open = true;
      card.append(make('summary', '', `${row.source} · ${stateNames[row.state] || row.state} · 行号 ${num(row.row_no)}`));
      const tools = make('div', 'json-toolbar'); tools.append(make('span', 'mono', row.rid), button('完整详情', () => openRecord(row.rid)), button('原始记录', () => goOrigin(row.rid)), button('复制 JSON', () => copy(JSON.stringify(row.record, null, 2))));
      card.append(tools, make('pre', 'json-code', JSON.stringify(row.record || {preview_notice: row.snippet}, null, 2))); jsonRows.append(card);
    }
    $('recordRows').replaceChildren(data.items.length ? state.recordsMode === 'json' ? jsonRows : t : make('div', 'empty', '当前筛选没有匹配记录。'));
    $('recordPaginationText').textContent = `第 ${state.page + 1} 页 · 本页 ${data.items.length} 条${data.total == null ? ' · ID 前缀查询未计算总数' : ` · 匹配总数 ${num(data.total)}`}`;
    $('recordPrev').disabled = state.page === 0; $('recordNext').disabled = state.next == null;
  } catch (error) {
    if (generation === state.request && $('recordRows')) $('recordRows').replaceChildren(make('div', 'page-error', error.message));
  }
}

function renderFiles() {
  const {box, head} = panel('已导出的数据文件', '路径、行数、文件体积与完成时的 SHA-256；预览按字节游标分页读取，每次最多 5 行。');
  const search = make('input', 'table-filter'); search.type = 'search'; search.placeholder = '搜索文件名或角色'; search.setAttribute('aria-label', '搜索数据文件'); head.append(search);
  const list = make('div'); box.append(list);
  function draw() {
    const files = state.snapshot.files.filter(item => `${item.name} ${item.role}`.toLowerCase().includes(search.value.toLowerCase()));
    list.replaceChildren(table(['文件与位置', '状态', '行数', '体积', '操作'], files, (tr, item) => {
      const file = make('td', 'file-name'); file.append(make('strong', '', item.name), make('span', 'file-path mono', state.snapshot.root + '/' + item.path)); tr.append(file);
      const role = make('td'); role.append(badge(item.role === 'formal' ? '正式出口' : item.role === 'metadata_sidecar' ? '处理元数据' : '隔离数据', item.role === 'formal' && item.rows === 0 ? 'warning' : ''));
      if (!item.exists) role.append(make('br'), badge('本地缺失', 'danger')); tr.append(role);
      tr.append(make('td', 'numeric', item.rows == null ? '—' : num(item.rows)), make('td', 'numeric', bytes(item.bytes)));
      const actions = make('td', 'file-tools');
      const preview = button('预览', () => openPreview(item)); preview.disabled = !item.exists || item.name.endsWith('.sqlite');
      actions.append(preview, button('复制路径', () => copy(state.snapshot.root + '/' + item.path)), button('SHA', () => {copy(item.sha256); toast('已复制完成快照中的 SHA-256。');})); tr.append(actions);
    }));
  }
  search.addEventListener('input', draw); draw(); $('explorer').append(box);
}

async function copy(value) {
  try {await navigator.clipboard.writeText(value); toast('已复制。');}
  catch {toast('浏览器未允许剪贴板，可从数据表手动复制。');}
}

async function openRecord(rid) {
  const token = ++state.recordToken;
  $('recordBody').replaceChildren(make('p', '', '正在读取记录详情…')); $('recordDialog').showModal();
  try {
    const data = await api('/api/record', {id: rid, full: 1});
    if (token !== state.recordToken || !$('recordDialog').open) return;
    const record = data.record;
    $('recordBody').replaceChildren();
    const header = make('div', 'record-section'), metadata = record.metadata || {};
    header.append(badge(metadata.dataset || '—'), document.createTextNode(' '), badge(stateNames[record.quality?.status] || record.quality?.status || '未审核', 'warning'), make('p', 'mono', rid));
    header.append(make('p', 'chart-note', data.full_record ? '完整规范记录，仅作内部审查；正文与数组字段保留全部内容，HTML和其他来源指令不会执行。' : `待审核材料，仅作内部数据浏览。字段最多展示 ${num(data.field_character_limit)} 字符；导出内容也是此处的受限预览。`));
    const controls = make('div', 'dialog-tools'); controls.append(button(data.full_record ? '保存完整记录 JSON' : '导出当前记录预览', () => saveFile(JSON.stringify(data, null, 2), `record-${rid.slice(0, 12)}.json`, 'application/json')));
    if (metadata.content_format === 'wikitext_lossless') controls.append(button('在维基解析视图中查找', () => {state.wikiQuery = [...(record.content?.title || '')].slice(0,100).join(''); state.wikiLanguage = ['zh','en'].includes(metadata.language) ? metadata.language : ''; state.wikiCursors = [0]; state.wikiPage = 0; $('recordDialog').close(); location.hash = 'wiki';}));
    if (data.origin) controls.append(button('查看对应原始记录', () => showOrigin(data.origin)));
    header.append(controls); $('recordBody').append(header);
    const tabs = make('div', 'tabs detail-tabs'), container = make('div');
    const views = {content: ['正文与问题', () => {
      for (const [key, label] of [['title', '标题'], ['question', '问题'], ['answer', '原始答案 / 上游标签'], ['options', '选项'], ['text', '清洗正文']]) {
        const value = record.content?.[key];
        if (value == null || value === '' || (typeof value === 'object' && !Object.keys(value).length)) continue;
        const section = make('section', 'record-section'); section.append(make('h3', '', key === 'text' && metadata.content_format === 'wikitext_lossless' ? '规范化源码（正文解析请用上方入口）' : label), make('pre', '', typeof value === 'string' ? value : JSON.stringify(value, null, 2))); container.append(section);
      }
    }], review: ['审核与用途', () => {
      for (const [label, value] of [['质量与规则信号', record.quality], ['六项用途授权', record.rights], ['元数据', record.metadata]]) {
        const section = make('section', 'record-section'); section.append(make('h3', '', label), make('pre', '', JSON.stringify(value, null, 2))); container.append(section);
      }
    }], lineage: ['出处与去重', () => {
      for (const [label, value] of [['原始输入位置', record.upstream_locator], ['证据与出处', record.evidence], ['去重及来源族', {dedup: record.dedup, source_family: record.source_family, split: record.split, split_group_id: record.split_group_id}], ['原文引用与哈希', {original_text_ref: record.original_text_ref, original_text_hash: record.original_text_hash, source_hash: record.source_hash}]]) {
        const section = make('section', 'record-section'); section.append(make('h3', '', label), make('pre', '', JSON.stringify(value, null, 2))); container.append(section);
      }
    }], json: ['JSON', () => {const section = make('section', 'record-section'); section.append(make('pre', '', JSON.stringify(record, null, 2))); container.append(section);}]};
    function activate(key) {
      container.replaceChildren(); views[key][1]();
      for (const node of tabs.children) node.classList.toggle('active', node.dataset.key === key);
    }
    for (const [key, [title]] of Object.entries(views)) {const tab = button(title, () => activate(key), 'tab-button'); tab.dataset.key = key; tabs.append(tab);}
    $('recordBody').append(tabs, container); activate('content');
  } catch (error) {if (token === state.recordToken) $('recordBody').replaceChildren(make('div', 'page-error', error.message));}
}

function openPreview(file) {
  const token = ++state.recordToken;
  const cursors = [0]; let page = 0, next = null;
  $('recordBody').replaceChildren();
  const intro = make('section', 'record-section'); intro.append(make('h3', '', file.name), make('p', 'mono', state.snapshot.root + '/' + file.path), make('p', 'chart-note', '这是当前文件的分页预览，长字段最多显示 1,600 字符，超大行会被跳过；不在浏览器中加载整份文件。'));
  const content = make('div', 'preview-list'), pagination = make('div', 'pagination'), info = make('span');
  const controls = make('div', 'page-buttons');
  const prev = button('上一页', () => {if (page) {page--; load();}});
  const after = button('下一页', () => {if (next != null) {page++; cursors[page] = next; load();}}); controls.append(prev, after); pagination.append(info, controls);
  $('recordBody').append(intro, content, pagination); $('recordDialog').showModal();
  let request = 0;
  async function load() {
    const epoch = ++request; content.textContent = '正在读取…'; prev.disabled = true; after.disabled = true;
    try {
      const data = await api('/api/preview', {file: file.key, cursor: cursors[page], limit: 5});
      if (token !== state.recordToken || request !== epoch) return;
      next = data.next_cursor;
      content.replaceChildren(...data.items.map((item, i) => {
        const detail = make('details', 'preview-item'); detail.open = true; detail.append(make('summary', '', `本页第 ${i + 1} 条 · ${item.record_id || item.sample_id || item.chunk_id || item.item_id || item.input_id || 'JSON'}`), make('pre', '', JSON.stringify(item, null, 2))); return detail;
      }));
      if (!data.items.length) content.append(make('div', 'empty', file.rows === 0 ? '正式出口当前为空，审核尚未放行。' : '已到文件末尾。'));
      info.textContent = `第 ${page + 1} 页 · 字节位置 ${num(cursors[page])} · 本页 ${data.items.length} 行`;
      prev.disabled = page === 0; after.disabled = next == null;
    } catch (error) {if (request === epoch) content.replaceChildren(make('div', 'page-error', error.message));}
  }
  load();
}

async function goOrigin(rid) {
  try {const detail = await api('/api/record', {id: rid}); if (detail.origin) showOrigin(detail.origin); else toast('这条记录没有可映射的本地原始文件。');}
  catch (error) {toast(error.message);}
}

function showOrigin(origin) {
  if ($('recordDialog').open) $('recordDialog').close();
  const path = origin.file.path.replace(/^data\/raw\//, '');
  const hash = 'raw?' + new URLSearchParams({path, offset: origin.offset ?? ''});
  if (location.hash === '#' + hash) {state.openRaw = {path, offset: origin.offset}; render();}
  else location.hash = hash;
}

async function renderOverviewDetails() {
  const request = ++state.sampleRequest;
  const {box, head} = panel('规范化快照中的记录', '此处来自所选处理快照，包含候选内容；当前可检索的已整理片段请看上方“当前统一语料”。');
  const actions = make('div', 'page-buttons'); actions.append(button('原始文件', () => {location.hash = '#raw';}, 'button'), button('课题是否达标', () => {location.hash = '#readiness';})); head.append(actions);
  const samples = make('div', 'sample-grid'); samples.textContent = '正在读取真实记录…'; box.append(samples); $('overviewDetails').replaceChildren(box);
  try {
    const result = await api('/api/samples', {source: state.source});
    if (request !== state.sampleRequest || state.view !== 'overview') return;
    samples.replaceChildren(...result.items.map(item => {
      const card = make('article', 'sample-card'), content = item.record?.content || {};
      card.append(badge(item.source), make('h3', '', (content.question || content.title || item.snippet).slice(0, 100)), make('p', '', (content.answer || content.text || item.snippet).slice(0, 190)));
      const tools = make('div', 'dialog-tools'); tools.append(button('规范 JSON', () => openRecord(item.rid)), button('对应原始记录', () => goOrigin(item.rid))); card.append(tools); return card;
    }));
    if (!result.items.length) samples.append(make('p', '', '记录索引尚在准备；原始 JSON 分页无需等待此索引。'));
  } catch (error) {if (request === state.sampleRequest) samples.textContent = error.message;}
}

function renderAcceptance() {
  const tabBar = make('div', 'page-buttons');
  [['r9', 'R1–R9 项目口径核算'], ['audit', '口径与校验']].forEach(([key, label]) => {
    const b = button(label, () => {location.hash = key === 'r9' ? 'acceptance' : 'audit';}, 'button subtle');
    if (state.acceptTab === key) b.classList.add('pri');
    b.setAttribute('aria-pressed', String(state.acceptTab === key));
    tabBar.append(b);
  });
  const head = panel('达标与校验', '当前视图：' + (state.acceptTab === 'r9' ? 'R1–R9 项目口径核算（readiness-report-v2）' : '工程校验、统计口径与复现信息'));
  head.box.prepend(tabBar);
  head.box.append(make('p', 'chart-note', '“正式确认 0”表示尚无完成全部资格判定并放行的记录，不表示候选全部不合格。R1 的资格判定、合格 ID 导出和完整验收器仍待补齐，并非每条都要求专家手审；用途权利与质量证据须逐项满足。尚未评定、已隔离和已判不合格分别解释；R2 命中率未测时不是 0%。'));
  $('acceptance').replaceChildren(head.box);
  if (!state.snapshot || state.acceptTab === 'audit') renderAcceptanceMatrix(head.box);
  const trainingCatalog = api('/api/download-catalog');
  const trainingSummary = (id, endpoint) => trainingCatalog.then(catalog =>
    catalog.items.some(item => item.id === id && item.available) ? api(endpoint) : null);
  const usableTraining = make('p', 'chart-note', '正在核验当前可使用训练出口…');
  head.box.append(usableTraining);
  trainingSummary('evidence_qa', '/api/training-data').then(d => {
    if (!usableTraining.isConnected) return;
    if (d?.status !== 'ready') throw Error('training release unavailable');
    const link = make('a', '', '查看正文、问答、训练内容与下载'); link.href = '#workbench/training-data';
    usableTraining.replaceChildren(document.createTextNode(`当前自动协议可用：${num(d.accepted_knowledge)} 条知识、${num(d.evidence_qa_train)} 条证据问答、${num(d.messages_train)} 条训练 messages，是同一批数据的三个视图，不相加；并非零条可用。课题验收和教师蒸馏仍独立统计。 `), link);
  }).catch(() => {if (usableTraining.isConnected) usableTraining.textContent = '训练出口当前未通过完整性核验，不沿用旧可用数量。';});
  const usableText = make('p', 'chart-note', '正在核验完整正文训练出口…');
  head.box.append(usableText);
  trainingSummary('text_training', '/api/text-training').then(d => {
    if (!usableText.isConnected) return;
    if (d?.status !== 'ready') throw Error('text release unavailable');
    const link = make('a', '', '查看完整段落、来源和训练下载'); link.href = '#workbench/text-training';
    usableText.replaceChildren(document.createTextNode(`本机可训练正文：${num(d.cpt_train)} 段、${num(d.documents)} 篇论文。知识与训练导出是同一批记录，不相加；与旧字符窗口也不累加为R1，不计作教师蒸馏。 `), link);
  }).catch(() => {if (usableText.isConnected) usableText.textContent = '完整正文训练出口尚未发布或需要重新核验。';});
  const annotation = make('p', 'chart-note', '正在读取当前评测候选审计…');
  head.box.append(annotation);
  api('/api/evaluation-candidates').then(d => {
    if (!annotation.isConnected) return;
    if (d.status !== 'ready') {annotation.textContent = d.message; return;}
    annotation.textContent = `当前冻结候选：R2 开发 ${num(d.R2.dev_queries)} 问、测试候选 ${num(d.R2.test_query_candidates)} 问、待标关系 ${num(d.R2.relationships)} 条，已复核 ${num(d.R2.reviewed_queries)} 问，Hit@5 与区间未测。R4 ${num(d.R4.candidates)} 题、${d.R4.dimensions} 维、农药 ${num(d.R4.pesticide_candidates)} 题（距100题缺 ${d.R4.pesticide_minimum_gap}），已复核 ${num(d.R4.expert_reviewed)}；旧版 ${num(d.R4.prior_split_quarantined)} 题因原文拆分不符待隔离。${num(d.reserved_families)} 个来源族持续排除训练。${d.message}`;
  }).catch(() => {if (annotation.isConnected) annotation.textContent = '当前评测候选审计不可读取或版本已变化；不沿用历史数量判定。';});
  const pesticideSources = make('p', 'chart-note', '正在读取农药原件与字段复核状态…');
  head.box.append(pesticideSources);
  api('/api/pesticide-evidence').then(d => {
    if (!pesticideSources.isConnected) return;
    if (d.status !== 'ready') {pesticideSources.textContent = d.message; return;}
    const c = d.counts;
    pesticideSources.textContent = `农药来源待审：${num(c.register_pages)} 个登记原页、${num(c.register_fields)} 个字段；${num(c.notice_links)} 个公告链接对应 ${num(c.unique_original_notices)} 份不同原件、${num(c.unique_content_pages)} 个不同内容页。${num(c.source_review_targets)} 个来源复核目标，专家已审 ${num(c.source_expert_reviewed)}。${d.message} 原始文件页可搜索 HSE 查看原件。`;
  }).catch(() => {if (pesticideSources.isConnected) pesticideSources.textContent = '农药原件复核包不可读取或版本已变化；不据旧数量判断完成。';});
  head.box.append(button('查看 HSE 原始文件', () => {
    location.hash = 'raw?family=hse';
  }, 'button subtle'));
  if (!state.snapshot) {
    head.box.append(make('p', 'chart-note', '加工快照尚未接入。候选及正式计数以对应冻结记录为准。'), link('#gallery?view=historical', '打开历史加工图表'), link('#help', '检查本机版本'));
    return;
  }
  $('readiness').replaceChildren();
  $('audit').replaceChildren();
  if (state.acceptTab === 'r9') renderReadiness();
  else renderAudit();
}

function renderReadiness() {
  const d = state.snapshot, c = d.summary.counts, rows = d.files;
  const getRows = key => rows.find(item => item.key === key)?.rows ?? 0;
  const main = panel('当前数据与课题要求对照', '候选量、自动协议产物与正式验收分别核算。下方读取当前所选发布运行的真实统计；重下载、重新计算和切换运行后，不沿用旧运行的数量或达标判定。');
  main.head.append(badge('以当前运行实测为准', ''));
  const v2 = req => simpleTable(req.panels.map(p => ({
    项: p.id + ' · ' + p.title, 判定: p.status,
    关键指标: p.metrics.map(m => `${m.k} = ${typeof m.v === 'object' ? JSON.stringify(m.v) : (m.v ?? '—')}`).join('；') || '—',
    缺口与披露: p.gap || '—'
  })));
  main.box.append(make('div', 'chart-note', '下表为 v1 候选对照（历史口径）；项目口径核算见下方 v2 面板。'));
  const summary = [
    {课题要求: 'R1 知识片段', 目标: '≥ 1,000,000 个合格片段', 当前候选或准备: `${num(c.candidate_unique_chunks)} 个候选片段`, 正式合格或实测: '见下方当前发布运行核算', 待完成: '按实际来源权限、去重与质量核验'},
    {课题要求: 'R2 检索命中率', 目标: 'Hit@5 ≥ 85%', 当前候选或准备: '查询与自动检索结果见当前发布运行', 正式合格或实测: '专家金标准效果未实测', 待完成: '相关性金标与同协议检索评测'},
    {课题要求: 'R3 证据蒸馏', 目标: '≥ 20,000 条；接地率 ≥ 90%', 当前候选或准备: `${num(getRows('distill_candidates'))} 条原文准备；生成状态见当前发布运行`, 正式合格或实测: `${num(c.formal_r3_samples)} 条（冻结基线口径）`, 待完成: '生成须单独授权，接地率须校准'},
    {课题要求: 'R4 独立评测集', 目标: '≥ 500 题；≥ 4 类维度；其中 ≥ 100 农药安全题', 当前候选或准备: `${num(getRows('r4'))} 个待审问题`, 正式合格或实测: `${num(c.formal_r4_items)} 题（冻结基线口径）；自动评测另列`, 待完成: '核验独立性、维度标签与农药安全子集'},
    {课题要求: 'R5 学生与推理', 目标: '≤ 14B；单张 48GB 可推理', 当前候选或准备: '尚无训练后的学生模型', 正式合格或实测: '未训练 / 未实测', 待完成: '锁定模型及模板、真实训练、48GB 单卡测试'},
    {课题要求: 'R6 知识准确率', 目标: '较同规模通用底座提高 ≥ 5 个百分点', 当前候选或准备: '尚无同协议模型对比', 正式合格或实测: '未实测', 待完成: '专家金标准、同数据同硬件模型对照'},
    {课题要求: 'R7 幻觉指标', 目标: '原文：检出率降低 ≥ 30%', 当前候选或准备: '验收含义待负责人确认', 正式合格或实测: '定义待确认 / 未实测', 待完成: '确认指标解释、合法同规模农业模型基线与重复实验'}
  ];
  main.box.append(simpleTable(summary));
  const next = panel('接下来的数据工作', '正式合格数量来自冻结审计；前端不会自动放宽门禁或生成专家标签。');
  const items = make('ol', 'audit-list');
  for (const text of ['按来源台账补充访问、索引、训练、蒸馏等各用途授权证据。', '围绕真实农技问题补独立出处与证据 span，保留版本、地区、日期和适用条件。', '完成专家抽样、农药标签核对和四维评测标签，再估计误删、漏放及一致率。', '对正式可用来源生成证据问答，通过接地、一致性、格式安全过滤，按合格数量统计。', '冻结真实测试集，运行检索、学生训练、同规模对比和单卡推理验收。']) items.append(make('li', '', text));
  next.box.append(items); $('readiness').append(main.box, next.box);
  const v2Panel = panel('本轮自动发布对照（auto-agri-release-v2 · 项目口径核算）', '按 docs/requirements.md 逐条适用（readiness-report-v2）；机器自动审核 human_review_performed=false，披露项随行显示。');
  const holder = make('div'); v2Panel.box.append(holder, button('浏览发布数据', () => {location.hash = '#browse';}));
  $('readiness').append(v2Panel.box);
  releaseReq().then(req => {
    if (state.view !== 'acceptance' || state.acceptTab !== 'r9') return;
    holder.replaceChildren(simpleTable(req.panels.map(p => ({
      项: p.id + ' ' + p.title, 判定: p.status,
      关键指标: p.metrics.map(m => `${m.k} = ${typeof m.v === 'object' ? JSON.stringify(m.v) : (m.v ?? '—')}`).join('；') || '—',
      缺口与披露: p.gap || '—'
    }))));
  }).catch(error => {holder.replaceChildren(make('div', 'page-error', '读取自动发布对照失败：' + error.message));});
}

const rawStatus = {verified: '已核验', historical: '历史登记', unverified: '待核验'};
const sampleLabels = {'pmc-metadata-20261024': 'PMC 元数据 · JSON', 'cgspace-frozen-demo': 'CGSpace · 原始文本',
  'govuk-frozen-demo': 'GOV.UK · CSV 表格', 'faostat-20261024': 'FAOSTAT · 土地利用指标'};

function renderRaw() {
  const inventory = state.rawInventory;
  const filters = state.rawFilters;
  const host = $('rawExplorer');
  const listing = panel('本机原始文件', '点击任意文件名或一行，查看来源、校验和可用的原件内容。');
  if (inventory) listing.head.append(badge(`${num(inventory.previewable)} 份可读 · ${num(inventory.files)} 份本机文件`));
  const examples = make('div', 'page-buttons raw-examples');
  for (const [key, path] of Object.entries(inventory?.samples || {})) {
    if (sampleLabels[key]) examples.append(button(sampleLabels[key], () => openRawDetail(path)));
  }
  if (examples.childElementCount) listing.box.append(examples);
  const form = make('form', 'explorer-controls raw-filters');
  const family = selectField('来源族', 'rawFamily', [['', '全部来源族'],
    ...Object.entries(inventory?.groups || {}).map(([key, group]) => [key, `${key} · ${num(group.previewable)} 份可读`])], filters.family);
  const type = selectField('文件类型', 'rawType', [['', '全部类型'], ...Object.entries(rawTypeNames)], filters.type);
  const queryLabel = make('label', '', '题名、文件或数据集'), query = make('input');
  query.type = 'search'; query.placeholder = '搜索题名、文件名或来源'; query.value = filters.q; queryLabel.append(query);
  const previewLabel = make('label', 'raw-check');
  const preview = make('input'); preview.type = 'checkbox'; preview.checked = filters.preview === 'yes';
  previewLabel.append(preview, document.createTextNode('只看可预览'));
  const apply = make('button', 'button', '搜索'); apply.type = 'submit';
  const refresh = button('刷新库存', async () => {
    refresh.disabled = true;
    try {await refreshRawInventory(true);} catch (error) {toast(error.message);}
    finally {refresh.disabled = false;}
  });
  const reset = button('重置', () => {location.hash = 'raw';});
  form.append(family, type, queryLabel, previewLabel, apply, refresh, reset, link('#media', '影像资料', 'button subtle', 'image'));
  listing.box.append(form);
  const results = make('div'), paging = make('div', 'pagination'), label = make('span');
  label.setAttribute('aria-live', 'polite');
  const steps = make('div', 'page-buttons');
  const limit = 30;
  const prev = button('上一页', () => {filters.offset = Math.max(0, filters.offset - limit); load();});
  const next = button('下一页', () => {filters.offset += limit; load();});
  steps.append(prev, next); paging.append(label, steps); listing.box.append(results, paging);
  host.replaceChildren(browseTabs(), listing.box);
  form.addEventListener('submit', event => {
    event.preventDefault();
    Object.assign(filters, {family: $('rawFamily').value, type: $('rawType').value,
      q: query.value.trim(), preview: preview.checked ? 'yes' : '', offset: 0});
    const params = new URLSearchParams(filters); params.delete('offset');
    if (filters.type === 'image') { location.hash = 'raw?' + params; return; }
    history.replaceState(null, '', '#raw?' + params);
    load();
  });
  family.addEventListener('change', () => {
    if ($('rawFamily').value && !inventory?.groups[$('rawFamily').value]?.previewable) preview.checked = false;
    form.requestSubmit();
  });
  for (const control of [type, preview]) control.addEventListener('change', () => form.requestSubmit());
  load();
  if (state.openRaw) {
    const {path, offset} = state.openRaw;
    state.openRaw = null;
    openRawDetail(path, offset);
  }

  async function load() {
    const request = ++state.rawRequest;
    results.textContent = '正在读取原始文件…';
    prev.disabled = next.disabled = true;
    try {
      const data = await api('/api/raw/files', {...filters, limit});
      if (request !== state.rawRequest || !results.isConnected || host.hidden) return;
      if (filters.offset && filters.offset >= data.total) {
        filters.offset = Math.max(0, Math.floor((data.total - 1) / limit) * limit);
        await load();
        return;
      }
      results.replaceChildren(data.items.length ? table(['原始文件', '来源 / 格式', '大小', '校验', '可查内容'], data.items, (tr, item) => {
        const file = make('td'), [name] = item.path.split('/').slice(-1);
        file.append(button(item.title || name, () => openRawDetail(item.path), 'text-button raw-name'),
          make('small', 'file-path mono', item.title ? name : item.path.slice(0, Math.max(0, item.path.lastIndexOf('/')))));
        const source = make('td'); source.append(make('div', '', item.dataset || item.family), badge(item.format));
        tr.append(file, source, make('td', 'numeric', bytes(item.bytes)),
          make('td', '', rawStatus[item.status] || item.status),
          make('td', '', item.previewable ? (item.preview_pending ? '查看原件 · 打开时核验' : '查看原件') : '仅文件信息'));
        tr.classList.add('interactive-row');
        tr.addEventListener('click', event => {if (!event.target.closest('button,a')) openRawDetail(item.path);});
      }) : make('p', 'empty', data.total ? '当前页无文件。' : '当前筛选没有匹配的原始文件。'));
      if (!data.total && filters.preview === 'yes') {
        results.append(button('查看匹配的全部文件', () => {preview.checked = false; form.requestSubmit();}, 'button subtle'));
      }
      if (!inventory?.files) {
        const download = make('a', 'button', '下载原始数据'); download.href = '#download'; results.append(download);
      }
      label.textContent = data.total ? `第 ${num(filters.offset + 1)}–${num(filters.offset + data.items.length)} 份 · 共 ${num(data.total)} 份` : '0 份文件';
      prev.disabled = filters.offset === 0;
      next.disabled = filters.offset + data.items.length >= data.total;
    } catch (error) {
      if (request === state.rawRequest && results.isConnected) results.replaceChildren(make('p', 'page-error', error.message));
    }
  }
}

function rawPdfViewer(path) {
  const view = make('div', 'raw-pdf-view');
  const url = '/api/raw/pdf?' + new URLSearchParams({path});
  const direct = make('a', 'button subtle', '在新标签打开本机 PDF');
  direct.href = url; direct.target = '_blank'; direct.rel = 'noopener';
  const frame = make('iframe'); frame.title = '原版 PDF'; frame.src = url;
  view.append(direct, frame);
  return view;
}

function rawArchiveViewer(path, preview) {
  const panel = make('div', 'record-section');
  const options = preview.members.filter(item => item.previewable);
  const list = simpleTable(preview.members.map(item => ({原始成员: item.name, 字节数: item.bytes})));
  const members = make('details', 'preview-item');
  members.append(make('summary', '', `查看 ${preview.members.length} 个归档成员`), list);
  panel.append(members);
  if (!preview.member) return panel;
  const label = selectField('原始成员预览', 'rawZipMember', options.map(item => [item.name, item.name]), preview.member);
  const note = make('p', 'chart-note'), code = make('pre', 'json-code');
  const rows = make('div'), source = make('details', 'preview-item');
  source.append(make('summary', '', '查看 CSV 原始文本'));
  let selection = 0;
  const show = data => {
    note.textContent = data.columns ? `原始表格 · ${num(data.rows.length)} 行预览`
      : data.truncated ? '展示原始成员前 64 KiB。完整文件保留在原版归档。' : '完整原始成员';
    code.textContent = data.text;
    if (data.columns) {
      source.append(code);
      rows.replaceChildren(table(data.columns, data.rows, (tr, row) => {
        for (const value of row) tr.append(make('td', '', value));
      }), source);
    } else rows.replaceChildren(code);
  };
  show(preview);
  label.addEventListener('change', async event => {
    const request = ++selection;
    note.textContent = '正在校验并读取成员…';
    try {
      const data = await api('/api/raw/preview', {path, member: event.target.value});
      if (request === selection) show(data);
    } catch (error) {if (request === selection) note.textContent = error.message;}
  });
  const controls = make('div', 'explorer-controls'); controls.append(label);
  panel.append(controls, note, rows);
  return panel;
}

function rawReadingTools(item, dialog) {
  const reading = item.reading;
  const content = make('section', 'raw-reading');
  const actions = make('div', 'page-buttons'), documentView = make('div');
  for (const object of reading.related) {
    if (!object.available) continue;
    const open = object.mode === 'pdf' ? () => {
      documentView.replaceChildren(rawPdfViewer(object.path));
      documentView.scrollIntoView({block: 'nearest'});
    } : () => openRawDetail(object.path);
    actions.append(button(object.label, open, object.mode === 'pdf' ? 'button' : 'button subtle'));
  }
  if (reading.related.some(object => !object.available)) {
    const download = make('a', 'button subtle', '获取缺少的原件');
    download.href = '#download?' + new URLSearchParams({source: reading.source});
    download.addEventListener('click', () => dialog.close()); actions.append(download);
  }
  for (const [href, label] of [[reading.article_url, '期刊来源'], [reading.license_url, '许可条款'],
    [reading.research_data_url, '论文列出的试验数据仓库']]) {
    if (!/^https:\/\//i.test(href || '')) continue;
    const link = make('a', 'button subtle', label);
    link.href = href; link.target = '_blank'; link.rel = 'noreferrer'; actions.append(link);
  }
  content.append(actions, documentView);
  return content;
}

async function openRawDetail(path, offset = null) {
  const request = ++state.rawDetailToken;
  const dialog = $('rawDialog'), body = $('rawBody');
  $('rawTitle').textContent = path.split('/').at(-1);
  body.replaceChildren(make('p', '', '正在读取文件详情…'));
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
  try {
    const item = await api('/api/raw/detail', {path});
    if (request !== state.rawDetailToken || !dialog.open) return;
    const metadata = make('section', 'record-section');
    const filePath = 'data/raw/' + item.path;
    const actions = make('div', 'page-buttons'); actions.append(button('复制本机路径', () => copy(filePath)));
    const fields = make('dl', 'record-fields');
    const useStatus = {yes: '已批准', no: '不可用', unknown: '待审核'};
    const modified = item.mtime_ns ? formatTime(new Date(item.mtime_ns / 1e6).toISOString()) : '';
    for (const [name, value] of [['本机路径', filePath], ['来源族', item.family], ['来源 ID', item.source_id],
      ['数据集', item.dataset], ['格式', item.format], ['数据类型', rawTypeNames[item.type]], ['大小', `${bytes(item.bytes)} · ${num(item.bytes)} 字节`],
      ['本机修改时间', modified], ['校验状态', rawStatus[item.status]], ['版本', item.version], ['处理适配器', item.adapter],
      ['登记解析条数', item.parsed_records], ['定位行（从 0 开始）', offset], ['用途标记', item.scope],
      ['许可', item.licence], ['署名', item.credit], ['登记时间', item.registered_at], ['SHA-256', item.sha256],
      ['像素尺寸', item.width ? `${num(item.width)} × ${num(item.height)}` : ''], ['宽高比', item.height ? (item.width / item.height).toFixed(2) : ''],
      ['上游入口', item.upstream]]) {
      if (value == null || value === '') continue;
      const field = make('dd', '', value);
      if (name === '上游入口' && /^https?:\/\//i.test(value)) {
        const link = make('a', '', value); link.href = value; link.target = '_blank'; link.rel = 'noreferrer';
        field.replaceChildren(link);
      }
      fields.append(make('dt', '', name), field);
    }
    metadata.append(make('h3', '', '文件信息与来源'), fields, actions);
    const content = make('section', 'record-section');
    content.append(make('h3', '', '原件内容'), make('p', 'raw-preview-status', item.previewable ? '正在核验原件…' : '此文件的内容预览待审核。下方可查文件与来源信息。'));
    content.append(make('p', 'chart-note', `知识库索引 ${useStatus[item.uses?.index] || '待审核'} · 后训练 ${useStatus[item.uses?.train] || '待审核'}`));
    if (!item.reading && /^https:\/\//i.test(item.upstream || '')) {
      const link = make('a', 'button subtle', '打开原始来源');
      link.href = item.upstream; link.target = '_blank'; link.rel = 'noreferrer'; content.append(link);
    }
    if (/^https:\/\//i.test(item.licence_url || '')) {
      const link = make('a', 'button subtle', item.licence);
      link.href = item.licence_url; link.target = '_blank'; link.rel = 'noreferrer'; content.append(link);
    }
    if (item.reading) content.append(rawReadingTools(item, dialog));
    body.replaceChildren(content, metadata);
    if (!item.previewable) return;
    const preview = await api('/api/raw/preview', {path});
    if (request !== state.rawDetailToken || !dialog.open) return;
    const status = content.querySelector('.raw-preview-status');
    if (preview.mode === 'pdf') {
      status.textContent = '完整原始 PDF';
      content.append(rawPdfViewer(path));
      return;
    }
    if (['png','jpeg'].includes(preview.mode)) {
      const image = make('img', 'raw-original-image');
      image.alt = $('rawTitle').textContent;
      image.addEventListener('load', () => {
        status.textContent = `原始图片 · ${num(image.naturalWidth)} × ${num(image.naturalHeight)} 像素`;
      });
      image.addEventListener('error', () => {status.textContent = '图片核验或读取失败，请刷新库存后重试。';});
      image.src = '/api/raw/image?' + new URLSearchParams({path});
      content.append(image);
      return;
    }
    if (preview.mode === 'zip') {
      status.textContent = '原版归档与内部数据';
      content.append(rawArchiveViewer(path, preview));
      return;
    }
    status.textContent = preview.mode === 'fields' ? '已获准查看的源站字段' : preview.mode === 'table'
      ? (preview.rows.length ? `显示 ${preview.rows.length} 行` : '该原件是空白表单，包含实际列名。')
      : preview.mode === 'bibliography' ? 'PMC 题录与原始 JSON' : preview.mode === 'xml' ? '完整 JATS XML 原件'
      : preview.truncated ? '原始文本 · 展示前 64 KiB' : '原始文本';
    if (preview.fields) content.append(simpleTable(Object.entries(preview.fields).map(([字段, 值]) => ({
      字段, 值: 字段 === 'pmid' ? String(值) : 值
    }))));
    if (preview.mode === 'table') content.append(table(preview.columns, preview.rows, (tr, row) => {
      for (const value of row) tr.append(make('td', '', value));
    }));
    if (preview.mode === 'xml' && preview.paragraphs?.length) {
      if (preview.title) content.append(make('h4', '', preview.title));
      const excerpt = make('details', 'preview-item');
      excerpt.open = true;
      excerpt.append(make('summary', '', '原文摘读'), ...preview.paragraphs.map(text => make('p', '', text)));
      content.append(excerpt);
    }
    const code = make('pre', 'json-code', preview.text);
    if (preview.mode === 'text') content.append(code);
    else {
      const source = make('details', 'preview-item');
      const label = {bibliography: '展开完整原始 JSON', xml: '展开完整 XML 原件', fields: '查看字段 JSON', table: '查看 CSV 源文本'}[preview.mode];
      source.append(make('summary', '', label), code);
      content.append(source);
    }
    const original = ['bibliography', 'xml'].includes(preview.mode);
    const extension = original ? '' : preview.mode === 'fields' ? '.fields.json' : '.preview.txt';
    actions.append(button(original ? '保存原件内容' : '保存当前预览', () => saveFile(preview.text, $('rawTitle').textContent + extension, 'text/plain;charset=utf-8')));
  } catch (error) {
    if (request !== state.rawDetailToken || !dialog.open) return;
    const status = body.querySelector('.raw-preview-status');
    if (status) status.textContent = error.message;
    else body.replaceChildren(make('p', 'page-error', error.message));
  }
}

async function renderReleaseData() {
  const host = $('releaseData'); const request = ++state.recordToken;
  host.replaceChildren();
  host.append(browseTabs());
  let runs = [];
  try { runs = (await api('/api/release-runs')).runs.filter(item => item.overall_status); }
  catch (error) { host.append(panel('自动发布数据', '').box, make('div', 'page-error', '读取发布运行失败：' + error.message)); return; }
  if (!runs.length) { host.append(panel('没有自动发布运行', '运行 auto-release 后此处展示发布语料、QA 与评测数据的可筛选浏览。').box); return; }
  if (!state.releaseRun || !runs.some(item => item.run_id === state.releaseRun)) state.releaseRun = runs[0].run_id;
  let req = null;
  try { req = await api('/api/release-requirements', {run: state.releaseRun}); }
  catch (error) { host.append(make('div', 'page-error', '读取发布清单失败：' + error.message)); return; }

  const runPanel = panel('发布运行', 'auto-agri-release-v2 协议产出；数字来自发布清单、READY 与账本的真实统计，机器自动审核 human_review_performed=false。');
  const runSel = make('select'); runSel.style.minWidth = '260px';
  for (const item of runs) {const option = make('option', '', `${item.run_id} · ${item.overall_status}`); option.value = item.run_id; runSel.append(option);}
  runSel.value = state.releaseRun;
  runSel.addEventListener('change', () => {state.releaseRun = runSel.value; state.releaseFile = ''; state.releaseCursor = 0; renderReleaseData();});
  runPanel.head.append(runSel);
  runPanel.box.append(simpleTable([
    {角色: '知识语料', 行数: num(req.role_counts.knowledge_corpus || 0)},
    {角色: '普通QA训练（规则核验·事实性未校准）', 行数: num(req.role_counts.ordinary_training || 0)},
    {角色: '证据QA（span引用+三关）', 行数: num(req.role_counts.evidence_training || 0)},
    {角色: '教师试点（teacher_pending_expert）', 行数: num(req.role_counts.teacher_pilot || 0)},
    {角色: '检索语料 / 索引文档', 行数: `${num(req.role_counts.retrieval_corpus || 0)} / ${num(req.role_counts.retrieval_index || 0)}`},
    {角色: '评测题（automatic_eval）', 行数: num(req.role_counts.automatic_evaluation || 0)},
    {角色: '教师蒸馏（正式R3）', 行数: `${num(req.role_counts.teacher_distillation || 0)} — 门禁关闭，skipped`}
  ]));
  host.append(runPanel.box);

  const rPanel = panel('R1–R9 项目口径对照（readiness-report-v2）', '按 docs/requirements.md 逐条适用；每个判定附缺口与披露，未测不隐藏。');
  rPanel.box.append(simpleTable(req.panels.map(p => ({
    项: p.id + ' · ' + p.title, 判定: p.status,
    关键指标: p.metrics.map(m => `${m.k} = ${typeof m.v === 'object' ? JSON.stringify(m.v) : (m.v ?? '—')}`).join('；') || '—',
    缺口与披露: p.gap || '—'
  }))));
  host.append(rPanel.box);

  // ---- 来源与权利矩阵（138 来源 · 中文说明） ----
  let src = null;
  try { src = await api('/api/release-sources', {run: state.releaseRun}); }
  catch (error) { host.append(make('div', 'page-error', '读取来源台账失败：' + error.message)); return; }
  const srcPanel = panel('数据来源与权利（全部来源中文说明）', `${num((src.sources || []).length)} 个来源逐条展示：中文名称与说明来自审计结论（许可范围/义务/放行用途）；六用途权利按允许、禁止及待核验显示；机器自动审核 human_review_performed=false。`);
  const srcControls = make('div', 'explorer-controls');
  const srcStatus = make('select');
  for (const [value, label] of [['', '全部状态'], ['approved', 'approved（已放行）'], ['rejected', 'rejected（拒绝）'], ['rights_review', 'rights_review（待核验）']]) {
    const option = make('option', '', label); option.value = value; srcStatus.append(option);
  }
  srcStatus.value = state.releaseSrcStatus || '';
  const srcFam = make('input'); srcFam.placeholder = '许可族（如 cc-by）'; srcFam.value = state.releaseSrcFam || '';
  const srcPurpose = make('select');
  for (const [value, label] of [['', '任意用途'], ['download', '下载'], ['index', '索引'], ['train', '训练'], ['distill', '蒸馏'], ['redistribute', '再分发'], ['external_teacher', '外部教师']]) {
    const option = make('option', '', label); option.value = value; srcPurpose.append(option);
  }
  srcPurpose.value = state.releaseSrcPurpose || '';
  const srcVal = make('select');
  for (const value of ['', 'yes', 'no', 'unknown']) {const option = make('option', '', value || '（值）'); option.value = value; srcVal.append(option);}
  srcVal.value = state.releaseSrcVal || '';
  const srcZh = make('input'); srcZh.type = 'search'; srcZh.placeholder = '中文说明/名称搜索（如 农药、AGRIS）'; srcZh.value = state.releaseSrcZh || ''; srcZh.style.minWidth = '220px';
  const srcApply = button('筛选', () => {state.releaseSrcStatus = srcStatus.value; state.releaseSrcFam = srcFam.value.trim(); state.releaseSrcPurpose = srcPurpose.value; state.releaseSrcVal = srcVal.value; state.releaseSrcZh = srcZh.value.trim(); renderReleaseData();}, 'button');
  srcControls.append(srcStatus, srcFam, srcPurpose, srcVal, srcZh, srcApply);
  srcPanel.head.append(srcControls);
  const srcCount = make('span', 'chart-note'); srcPanel.box.append(srcCount);
  const srcWrap = make('div', 'table-wrap');
  const srcTable = make('table');
  srcTable.innerHTML = '<thead><tr><th>中文名称与说明</th><th>source_id</th><th>状态</th><th>许可</th><th>下载</th><th>索引</th><th>训练</th><th>蒸馏</th><th>再分发</th><th>外师</th><th>义务</th></tr></thead><tbody></tbody>';
  srcWrap.append(srcTable); srcPanel.box.append(srcWrap);
  const renderSrcRows = () => {
    const st = state.releaseSrcStatus, fam = (state.releaseSrcFam || '').toLowerCase();
    const pp = state.releaseSrcPurpose, pv = state.releaseSrcVal, zh = (state.releaseSrcZh || '').toLowerCase();
    const list = (src.sources || []).filter(s => {
      if (st && s.status !== st) return false;
      if (fam && !(s.license_family || '').toLowerCase().includes(fam)) return false;
      if (pp && pv && (s.rights || {})[pp] !== pv) return false;
      if (zh && !((s.name_zh || '') + (s.note_zh || '')).toLowerCase().includes(zh)) return false;
      return true;
    });
    srcCount.textContent = `显示 ${list.length} / ${src.total} 个来源`;
    srcTable.querySelector('tbody').innerHTML = list.map(s => {
      const ob = s.obligations || {};
      const obChips = [['attribution', '署名'], ['sharealike', 'SA'], ['noncommercial_only', 'NC'], ['ai_use_ban', 'AI禁'], ['revocable', '可撤销']]
        .filter(([k]) => ob[k] === true).map(([, label]) => label).join('、') || '—';
      const rcellHtml = p => {const v = (s.rights || {})[p]; const cls = v === 'yes' ? 'p-yes' : v === 'no' ? 'p-no' : 'p-unk';
        return `<span class="pill ${cls}">${v === 'yes' ? '允许' : v === 'no' ? '禁止' : '待核验'}</span>`;};
      return `<tr>
        <td style="max-width:420px"><strong>${htmlEsc(s.name_zh || '—')}</strong>${s.note_zh ? make('div', 'chart-note', htmlEsc(s.note_zh)).outerHTML : ''}</td>
        <td class="mono" style="font-size:11px">${htmlEsc(s.source_id)}</td>
        <td>${htmlEsc(s.status)}</td>
        <td>${htmlEsc(s.license_zh || s.license_family || '—')}</td>
        ${RELEASE_PURPOSES.map(p => `<td class="num">${rcellHtml(p)}</td>`).join('')}
        <td class="muted">${htmlEsc(obChips)}</td>
      </tr>`;
    }).join('');
  };
  renderSrcRows();
  host.append(srcPanel.box);

  let files = null;
  try { files = await api('/api/release-files', {run: state.releaseRun}); }
  catch (error) { host.append(make('div', 'page-error', '读取发布文件清单失败：' + error.message)); return; }
  const jsonls = [];
  for (const list of Object.values(files.groups || {})) for (const item of list) if (item.path.endsWith('.jsonl')) jsonls.push(item);
  if (!jsonls.length) { host.append(panel('发布数据浏览', '没有可浏览的 JSONL 文件。').box); return; }
  if (!state.releaseFile || !jsonls.some(item => item.path === state.releaseFile)) state.releaseFile = jsonls[0].path;

  const browser = panel('发布数据浏览（支持筛选）', '字段=值 精确筛选（支持点号嵌套，如 auto_v2.dataset=Mxode、language=zh）+ 子串搜索；大数据集为渐进扫描，连续「下一页」遍历全文件。');
  const controls = make('div', 'explorer-controls');
  const fileSel = make('select'); fileSel.style.minWidth = '300px';
  for (const item of jsonls) {const option = make('option', '', `${item.path}（${num(item.rows)} 行）`); option.value = item.path; fileSel.append(option);}
  fileSel.value = state.releaseFile;
  fileSel.addEventListener('change', () => {state.releaseFile = fileSel.value; state.releaseCursor = 0; renderReleaseData();});
  const fieldA = make('input'); fieldA.placeholder = '字段=值，如 dataset=Mxode'; fieldA.value = state.releaseF1; fieldA.style.minWidth = '200px';
  const fieldB = make('input'); fieldB.placeholder = 'language=zh / auto_v2.dataset=…'; fieldB.value = state.releaseF2; fieldB.style.minWidth = '230px';
  const textQ = make('input'); textQ.type = 'search'; textQ.placeholder = '子串搜索（如 稻瘟 / maize）'; textQ.value = state.releaseQ; textQ.style.minWidth = '180px';
  const apply = button('应用筛选', () => {state.releaseF1 = fieldA.value.trim(); state.releaseF2 = fieldB.value.trim(); state.releaseQ = textQ.value.trim(); state.releaseCursor = 0; renderReleaseData();}, 'button');
  const clearFilters = button('清除筛选', () => {fieldA.value = ''; fieldB.value = ''; textQ.value = ''; state.releaseF1 = ''; state.releaseF2 = ''; state.releaseQ = ''; state.releaseCursor = 0; renderReleaseData();}, 'button subtle');
  controls.append(fileSel, fieldA, fieldB, textQ, apply, clearFilters);
  browser.head.append(controls);
  const list = make('div'); browser.box.append(list);
  host.append(browser.box);

  const parsePair = text => {const index = text.indexOf('='); return index > 0 ? [text.slice(0, index).trim(), text.slice(index + 1).trim()] : null;};
  const filters = [state.releaseF1, state.releaseF2].map(parsePair).filter(Boolean);
  const parameters = {run: state.releaseRun, file: state.releaseFile, cursor: state.releaseCursor, limit: 10};
  for (const [key, value] of filters) parameters['f.' + key] = value;
  if (state.releaseQ) parameters.q = state.releaseQ;
  let data;
  try { data = await api('/api/release-preview', parameters); }
  catch (error) { list.replaceChildren(make('div', 'page-error', '读取失败：' + error.message)); return; }
  list.replaceChildren();
  const filterNote = make('p', 'chart-note', `本页扫描 ${num(data.scanned_rows)} 行${data.exhausted ? ' · 已到文件尾' : ' · 继续下一页向文件尾扫描'} · 文件总行 ${num(data.file_rows)}${filters.length ? ' · 字段筛选 ' + filters.map(([k, v]) => k + '=' + v).join(', ') : ''}${state.releaseQ ? ' · 子串「' + state.releaseQ + '」' : ''}`);
  list.append(filterNote);
  if (!data.rows.length) list.append(make('div', 'empty', '没有匹配行（或已到文件尾）。'));
  for (const [index, item] of data.rows.entries()) {
    const card = make('details', 'json-record'); card.open = index < 3;
    const identity = item.record_id || item.sample_id || item.chunk_id || item.item_id || item.query_id || ('第' + (index + 1) + '条');
    const summary = make('summary', '', `${identity.slice(0, 40)}`);
    const toolbar = make('div', 'json-toolbar');
    if (/^[0-9a-f]{64}$/.test(item.record_id || '')) {
      toolbar.append(button('查看父记录（state.sqlite）', () => openRecord(item.record_id), 'button subtle'));
    }
    toolbar.append(button('复制 JSON', () => copy(JSON.stringify(item, null, 2)), 'button subtle'));
    card.append(summary, toolbar, make('pre', 'json-code', JSON.stringify(item, null, 2)));
    list.append(card);
  }
  const pagination = make('div', 'pagination');
  const info = make('span', '', `返回 ${num(data.rows.length)} 行 · 起始游标 ${num(data.cursor)}`);
  const buttons = make('div', 'page-buttons');
  const prev = button('上一页', () => {state.releaseCursor = Math.max(0, data.cursor - 10); renderReleaseData();});
  const next = button('下一页', () => {if (data.next_cursor != null) {state.releaseCursor = data.next_cursor; renderReleaseData();}});
  prev.disabled = data.cursor === 0 || filters.length > 0 || !!state.releaseQ;
  next.disabled = data.next_cursor == null;
  buttons.append(prev, next); pagination.append(info, buttons); list.append(pagination);
}

async function openWikiRecord(id, run) {
  const dialog = $('wikiDialog'), body = $('wikiBody');
  $('wikiTitle').textContent = '正在读取维基条目…'; body.replaceChildren(); dialog.showModal();
  const tabs = make('div', 'dialog-tools'), info = make('div'), view = make('section'), pager = make('div', 'pagination');
  body.append(tabs, info, view, pager);
  let currentView = 'parsed', readingPageSize = 25;
  async function load(mode, offset = 0) {
    const token = ++state.wikiDetailToken; currentView = mode; view.textContent = '正在读取全部内容中的这一页…';
    try {
      const data = await api('/api/wiki-record', {id, run, view: mode, offset, limit: mode === 'sentences' ? readingPageSize : 12000});
      if (token !== state.wikiDetailToken || !dialog.open) return;
      $('wikiTitle').textContent = data.title;
      info.replaceChildren(make('p', 'chart-note', `${data.scope} · ${num(data.templates)} 个未展开模板 · ${num(data.tables)} 张表格 · ${num(data.references)} 条引用。`));
      info.append(make('p', 'chart-note', `Wikimedia 条目贡献者 · ${(data.attribution.license_declarations || []).join('；')} · 本地改动：提取正文与结构，保留未决标记。`));
      try {
        const url = new URL(data.attribution.revision_url);
        if (url.protocol === 'https:' && url.hostname.endsWith('.wikipedia.org') && !url.username && !url.password) {
          const link = make('a', 'button subtle', '原条目固定版本与署名'); link.href = url.href; link.target = '_blank'; link.rel = 'noopener noreferrer'; info.append(link);
        }
      } catch {/* 出处无效时仅保留数据，不执行或修补来源URL。 */}
      const unit = data.coordinate_system === 'unicode_characters' ? '字符' : '项';
      const range = data.total ? `${num(offset + 1)}–${num(offset + (typeof data.content === 'string' ? [...data.content].length : data.content.length))}` : '0';
      info.append(make('p', 'mono', `本页 ${range} / 全部 ${num(data.total)} ${unit} · ${data.language} · ${run}`));
      if (mode === 'parsed') info.append(make('p', 'chart-note', '这是从源码提取的正文；未展开模板和公式使用明确标记，表格另有结构化字段。可切换源码对照，分页覆盖全部字符。'));
      view.replaceChildren();
      if (mode === 'sentences') {
        info.append(make('p', 'chart-note', data.reading_scope));
        for (const [index, item] of data.content.entries()) {
          const section = make('section', 'record-section');
          section.append(make('h3', '', `阅读单元 ${num(offset + index + 1)} · 正文字符 ${num(item.start)}–${num(item.end)}`), make('pre', 'wiki-fulltext', item.text));
          if (item.boundary === 'end_of_available_text') section.append(make('p', 'chart-note', '已到可用正文末尾；此边界不证明原句完整。'));
          view.append(section);
        }
      } else view.append(make('pre', 'wiki-fulltext', typeof data.content === 'string' ? data.content : JSON.stringify(data.content, null, 2)));
      pager.replaceChildren();
      const step = mode === 'sentences' ? readingPageSize : data.coordinate_system === 'unicode_characters' ? 12000 : 10;
      const previous = button('上一页内容', () => load(mode, Math.max(0, offset - step)));
      const next = button('下一页内容', () => load(mode, data.next_offset));
      previous.disabled = offset === 0; next.disabled = data.next_offset == null;
      pager.append(previous, next);
    } catch (error) {if (token === state.wikiDetailToken) view.replaceChildren(make('p', 'page-error', error.message));}
  }
  for (const [mode, label] of [['parsed', '解析正文'], ['sentences', '逐句 / 段核对'], ['source', '源码对照'], ['tables', '结构化表格'], ['templates', '模板参数'], ['references', '引用']]) tabs.append(button(label, () => load(mode)));
  const readingSize = make('select'); readingSize.setAttribute('aria-label', '逐句每页条数');
  for (const value of [10, 25, 50]) {const option = make('option', '', `逐句每页 ${value} 项`); option.value = String(value); readingSize.append(option);}
  readingSize.value = String(readingPageSize);
  readingSize.addEventListener('change', () => {readingPageSize = Number(readingSize.value); if (currentView === 'sentences') load('sentences');});
  tabs.append(readingSize);
  tabs.append(button('保存本篇完整 JSON', async () => {
    try {const data = await api('/api/wiki-record', {id, run, view: 'json'}); saveFile(JSON.stringify(data.record, null, 2), id + '.json', 'application/json');}
    catch (error) {toast(error.message);}
  }));
  await load(currentView);
}

async function renderWiki(host, preview = false) {
  const token = ++state.wikiToken;
  const {box, head} = panel('维基百科 · 正文解析', '全量已选择的中英文农业候选；源码、解析结果与未决结构同时留存。');
  box.classList.add('corpus-panel'); host.replaceChildren(box);
  if (!preview) head.append(button('重新检查', () => renderWiki(host)));
  try {
    const meta = await api('/api/wiki'); if (token !== state.wikiToken) return;
    if (meta.status !== 'ready') {box.append(make('p', 'chart-note', '当前解析正文未发布。候选条目和结构须校验后才可浏览。'), link('#help', '查看发布与检查步骤')); return;}
    const stats = make('div', 'corpus-stats');
    for (const [label, value] of [['已解析条目', meta.counts.parsed_records], ['中文', meta.counts.zh_parsed], ['英文', meta.counts.en_parsed], ['解析正文字符', meta.counts.parsed_chars]]) {
      const item = make('div', 'corpus-stat'); item.append(make('span', '', label), make('strong', '', num(value))); stats.append(item);
    }
    box.append(stats, make('p', 'chart-note', '旧快照中的6篇 / 47候选片段只属于早期试点。此处展示现有完整中英文候选集；筛选覆盖仍需扩查，解析完成不等于用途或事实验收。'));
    if (preview) {box.append(button('查看全部维基正文', () => {location.hash = 'wiki';})); return;}
    const form = make('form', 'corpus-search'), query = make('input'), language = make('select');
    query.type = 'search'; query.value = state.wikiQuery; query.placeholder = '按条目标题筛选，如 农业、soil'; query.setAttribute('aria-label', '筛选维基条目标题');
    for (const [value, label] of [['', '中英文全部'], ['zh', '中文'], ['en', '英文']]) {const option = make('option', '', label); option.value = value; language.append(option);}
    language.value = state.wikiLanguage; language.setAttribute('aria-label', '维基语言');
    const submit = button('筛选条目', () => {}); submit.type = 'submit';
    const clear = button('清除筛选', () => {query.value = ''; language.value = ''; form.requestSubmit();});
    form.append(query, language, submit, clear); form.addEventListener('submit', event => {event.preventDefault(); state.wikiQuery = query.value.trim(); state.wikiLanguage = language.value; state.wikiPage = 0; state.wikiCursors = [0]; renderWiki(host);}); box.append(form);
    const data = await api('/api/wiki-records', {after: state.wikiCursors[state.wikiPage], limit: 10, language: state.wikiLanguage, q: state.wikiQuery, run: meta.run_id});
    if (token !== state.wikiToken) return;
    box.append(make('p', 'chart-note', `当前筛选共 ${num(data.total)} 篇；每页10篇。未展开模板、表格及其他结构均有明细，不会按无模板文本冒充完整渲染。`));
    const list = make('div', 'corpus-list');
    for (const row of data.items) {
      const card = make('article', 'corpus-card'); card.append(badge(row.language === 'zh' ? '中文 · 解析候选' : '英文 · 解析候选', 'warning'), make('h3', '', row.title), make('p', 'chart-note', `源码 ${num(row.source_chars)} 字符 解析正文 ${num(row.parsed_chars)} 字符 · ${num(row.tables)} 张表格 · ${num(row.templates)} 个未展开模板`), button('全文、源码与结构字段', () => openWikiRecord(row.record_id, data.run_id))); list.append(card);
    }
    if (!data.items.length) list.append(make('p', 'empty', '当前标题筛选没有匹配条目。'));
    box.append(list);
    const pager = make('div', 'pagination'), previous = button('上一页条目', () => {state.wikiPage--; renderWiki(host);}), next = button('下一页条目', () => {state.wikiCursors[state.wikiPage + 1] = data.next_cursor; state.wikiPage++; renderWiki(host);});
    previous.disabled = state.wikiPage === 0; next.disabled = data.next_cursor == null; pager.append(previous, make('span', 'chart-note', `第 ${state.wikiPage + 1} 页`), next); box.append(pager);
  } catch (error) {if (token === state.wikiToken) box.append(make('p', 'page-error', error.message));}
}

function corpusLabel(row) {
  if (row.origin_record_type === 'qa') return '问答片段 · 事实质量未校准';
  if (row.evidence_level === 'encyclopedia_prose_uncalibrated') return '百科正文 · 事实质量未校准';
  return row.evidence_level === 'research_fulltext_uncalibrated' ? '研究全文 · 事实质量未校准' : '研究摘要 / 来源片段 · 事实质量未校准';
}

function openCorpusRecord(row, evidenceScope = 'engineering', evidenceView = '') {
  $('knowledgeTitle').textContent = row.source_attribution?.title || row.title_path?.join(' / ') || '统一语料片段';
  const body = $('knowledgeBody'); body.replaceChildren();
  body.append(badge(corpusLabel(row), 'warning'));
  if (['math_review', 'integrity_review', 'topic_review'].includes(evidenceScope)) body.append(make('p', 'chart-note', evidenceScope === 'math_review' ? '原始JATS存在数学表示风险，本窗口已从当前默认检索和上下文隔离；原件保留，未猜写数值。' : evidenceScope === 'integrity_review' ? '原文质量待审：本片段已从默认候选范围暂隔离；数字疑点保留原文，未作猜填修复。' : '标题范围待审：本片段已从默认候选范围暂隔离；尚无领域相关性终审。'));
  const complete = row.content_completeness === 'complete_title_and_abstract' && row.boundary_repair?.approved_parent_sha256 === row.doc_version && row.char_start === 0 && row.char_end === row.boundary_repair?.approved_parent_chars;
  const content = make('section', 'record-section');
  content.append(make('h3', '', complete ? '全部归档标题与摘要字符' : '检索片段正文'));
  content.append(make('p', 'chart-note', complete ? `已核对全部 ${num(row.char_end)} 个归档字符；上游摘要自身是否完整仍须核对出处，不能由字符覆盖推定。` : `本条是归档原文 ${row.char_start}–${row.char_end} 字符的检索片段，可能仅包含原文的一部分；下方自动加载已入库上下文，片段末尾不代表原文结束。`));
  content.append(make('pre', '', row.text)); body.append(content);
  const context = make('section', 'record-section');
  const contextBody = make('div');
  const contextRun = state.knowledgeRun;
  let contextToken = 0;
  async function readContext(offset = 0) {
    const token = ++contextToken; contextBody.textContent = '正在读取本篇已入库的全部上下文…';
    try {
      const data = await api('/api/candidate-context', {id: row.chunk_id, run: contextRun, scope: evidenceScope, view: evidenceView, offset, limit: 12000});
      if (token !== contextToken || !$('knowledgeDialog').open) return;
      if (data.status !== 'ready') {contextBody.replaceChildren(make('p', 'chart-note', data.message)); return;}
      contextBody.replaceChildren(make('h3', '', data.source_complete ? '全部归档来源字符已入库' : '本篇已入库上下文 · 缺口显式保留'));
      contextBody.append(make('p', 'chart-note', data.scope_notice));
      contextBody.append(make('p', 'chart-note', `${num(data.contributing_chunks)} 个实际索引片段合并去除重叠，保留 ${num(data.covered_chars)} 个源字符。本页 ${num(offset + 1)}–${num(offset + [...data.text].length)} / ${num(data.total)} 展示字符。完整性针对来源元数据或文章文本，内容类型与用途仍依许可范围。`), make('pre', 'wiki-fulltext', data.text));
      const controls = make('div', 'pagination'), previous = button('上一页上下文', () => readContext(Math.max(0, offset - 12000))), next = button('下一页上下文', () => readContext(data.next_offset));
      previous.disabled = offset === 0; next.disabled = data.next_offset == null; controls.append(previous, next); contextBody.append(controls);
    } catch (error) {if (token === contextToken) contextBody.replaceChildren(make('p', 'page-error', error.message));}
  }
  async function readParent(offset = 0) {
    const token = ++contextToken; contextBody.textContent = '正在核对冻结父记录与原文哈希…';
    try {
      const data = await api('/api/global-parent', {id: row.chunk_id, run: contextRun, offset, limit: 12000});
      if (token !== contextToken || !$('knowledgeDialog').open) return;
      if (data.status !== 'ready') {contextBody.replaceChildren(make('p', 'chart-note', data.message)); return;}
      contextBody.replaceChildren(make('h3', '', '完整归档父记录 · 来源审查用'), make('p', 'chart-note', data.scope));
      contextBody.append(make('p', 'mono', `本页 ${num(offset + 1)}–${num(offset + [...data.text].length)} / 全部 ${num(data.total)} 源字符 · 原质量状态 ${stateNames[data.parent_quality_state] || data.parent_quality_state}`), make('pre', 'wiki-fulltext', data.text));
      const controls = make('div', 'pagination'), previous = button('上一页归档', () => readParent(Math.max(0, offset - 12000))), next = button('下一页归档', () => readParent(data.next_offset));
      previous.disabled = offset === 0; next.disabled = data.next_offset == null; controls.append(previous, next); contextBody.append(controls);
    } catch (error) {if (token === contextToken) contextBody.replaceChildren(make('p', 'page-error', error.message));}
  }
  context.append(button('查看本篇已入库上下文', () => readContext()), button('查看完整归档父记录（审查用）', () => readParent()), contextBody); body.append(context);
  const quality = make('section', 'record-section'), qualityBody = make('div');
  quality.append(make('h3', '', '语言与上下文字段审查'), make('p', 'chart-note', '专项诊断只覆盖已复核的问题片段。自动提及不等同农业适用结论。'));
  quality.append(button('查看本条诊断与证据位置', async () => {
    qualityBody.textContent = '正在核对诊断与原文版本…';
    try {
      const data = await api('/api/global-quality', {id: row.chunk_id, run: contextRun});
      if (!body.contains(qualityBody)) return;
      qualityBody.replaceChildren(make('p', 'chart-note', data.message));
      if (data.status !== 'ready') return;
      const language = data.language;
      const languageNames = {en: '英语', zh: '中文'}, scriptNames = {latin: '拉丁文字', cyrillic: '西里尔文字', arabic: '阿拉伯文字', cjk: '中日韩表意文字', none: '无可检测文字'};
      const reviewNames = {field_languages_recorded: '字段语言已记录', partial_field_scope_pending: '部分字段仍待审', wiki_parser_marker_reconciled: '解析标记已排除', wiki_content_language_review_pending: '正文语言待审', wiki_partial_body_scope_recorded: '正文范围已记录，异文待审', non_agris_field_mapping_pending: '来源字段待核对', jats_partial_field_scope_recorded: 'XML范围已核对，异文待审', jats_field_scopes_recorded: 'XML字段语言范围已记录'};
      qualityBody.append(make('p', '', `原声明：${languageNames[language.original_declared_language] || language.original_declared_language || '未知'} · 原脚本：${scriptNames[language.original_coarse_script] || '未知'} · 复核状态：${reviewNames[language.status] || '待审'}`));
      for (const scope of data.scoped_fields.scopes || []) {
        const labels = {crop: '作物提及', region: '地区提及', growth_stage: '生育期提及', applicable_conditions: '条件提及'};
        const values = Object.entries(labels).map(([key, label]) => ({字段: label, 值: (scope.fields[key]?.evidence || []).map(item => item.raw_surface).join('、') || '该范围无可核对词表命中'}));
        qualityBody.append(make('p', 'mono', `原文范围 ${scope.scope_chunk_span.join('–')} · 来源语言 ${languageNames[scope.source_language] || scope.source_language}`), simpleTable(values));
      }
      if (!data.scoped_fields.scopes?.length) qualityBody.append(make('p', 'chart-note', '暂无可直接处理的语言范围，保留待审。'));
      const evidence = make('details'); evidence.append(make('summary', '', '逐字证据、坐标及待审原因'), make('pre', '', JSON.stringify({language, scoped_fields: data.scoped_fields}, null, 2))); qualityBody.append(evidence);
    } catch (error) {qualityBody.replaceChildren(make('p', 'page-error', error.message));}
  }), qualityBody); body.append(quality);
  const source = make('section', 'record-section'); source.append(make('h3', '', '来源、许可与原文位置'));
  source.append(simpleTable([
    {字段: '来源', 值: row.source_id}, {字段: '许可', 值: row.license || row.license_family || '见用途台账'},
    {字段: '许可范围', 值: row.license_scope || '以来源用途台账为准'}, {字段: '原文范围', 值: `${row.char_start}–${row.char_end}（字符）`},
    {字段: '原件', 值: row.upstream_locator?.path}, {字段: '片段ID', 值: row.chunk_id},
    {字段: '原文SHA-256', 值: row.source_hash}, {字段: '冻结拆分', 值: row.split}
  ]));
  source.append(make('p', 'chart-note', '本页展示检索用途的工程片段。拆分标签不代表训练授权；其他用途须核对对应台账。'));
  const url = row.source_attribution?.source_url;
  if (url) {
    try {const parsed = new URL(url); if (parsed.protocol === 'https:' && !parsed.username && !parsed.password) {
      const link = make('a', 'button subtle', '查看官方出处'); link.href = parsed.href; link.target = '_blank'; link.rel = 'noopener noreferrer'; source.append(link);
    }} catch {/* 无效出处作为JSON字段保留，不生成可执行链接。 */}
  }
  const attribution = make('details', 'corpus-attribution'); attribution.append(make('summary', '', '署名与完整来源字段'), make('pre', '', JSON.stringify(row.source_attribution || {}, null, 2))); source.append(attribution); body.append(source);
  if (row.boundary_repair) {
    const repair = make('details', 'corpus-attribution'); repair.append(make('summary', '', '切块修订与旧版本追溯'), make('pre', '', JSON.stringify(row.boundary_repair, null, 2))); body.append(repair);
  }
  const json = make('section', 'record-section'); json.append(make('h3', '', '本条检索记录 JSON'), make('pre', '', JSON.stringify(row, null, 2)));
  const tools = make('div', 'dialog-tools'); tools.append(button('复制 JSON', () => copy(JSON.stringify(row, null, 2))), button('保存本条 JSON', () => saveFile(JSON.stringify(row, null, 2), row.chunk_id + '.json', 'application/json'))); json.append(tools); body.append(json);
  $('knowledgeDialog').showModal();
  if (!complete) readContext();
}

async function renderCorpus(host, preview = false) {
  const token = ++state.knowledgeToken;
  const {box, head} = panel('当前统一语料', '已完成索引和引用核对的真实片段；工程可检索与正式知识验收分别呈现。');
  box.classList.add('corpus-panel');
  if (preview) head.append(button('浏览全部片段', () => {location.hash = '#knowledge';}, 'button'));
  head.append(button('刷新语料', () => {state.knowledgeView = ''; state.knowledgeCursors = [0]; state.knowledgePage = 0; renderCorpus(host, preview);}));
  const stats = make('div', 'corpus-stats'); stats.textContent = '正在读取当前索引…'; box.append(stats);
  const form = make('form', 'corpus-search');
  const label = make('label', '', '搜索当前统一语料'), input = make('input'); input.type = 'search'; input.maxLength = 120; input.placeholder = '例如：小麦 灌溉 或 wheat irrigation'; input.value = state.knowledgeQuery; label.append(input);
  const scopeLabel = make('label', '', '浏览范围'), scope = make('select');
  for (const [value, text] of [['math_safe_candidate', '当前原文候选（已隔离数学风险）'], ['math_review', '数学表示风险复核'], ['agri_candidate', '历史原文候选（数学未筛）'], ['integrity_review', '原文异常待审'], ['topic_review', '标题范围待审'], ['original_evidence', '全部原文角色（复核）'], ['ordinary_qa', '普通问答复核'], ['engineering', '全部工程片段']]) {const option = make('option', '', text); option.value = value; scope.append(option);}
  scope.value = state.knowledgeScope; scopeLabel.append(scope);
  const submit = make('button', 'button', '检索片段'); submit.type = 'submit'; submit.disabled = true;
  const clear = button('清除检索', () => {input.value = ''; state.knowledgeQuery = ''; resetPage(); loadList();});
  input.disabled = scope.disabled = clear.disabled = true;
  form.append(scopeLabel, label, submit, clear); box.append(form);
  const note = make('p', 'chart-note', '来源、原文位置与用途判断随片段保留。检索结果不等同农技处方或独立事实认证。'); box.append(note);
  const list = make('div', 'corpus-list'); list.setAttribute('aria-live', 'polite'); box.append(list);
  const pagination = make('div', 'pagination'); box.append(pagination); host.replaceChildren(box);
  let meta, sequence = 0;
  const valid = () => token === state.knowledgeToken && ['overview', 'knowledge'].includes(state.view);
  function resetPage() {state.knowledgeCursors = [0]; state.knowledgePage = 0;}
  async function loadList() {
    if (!meta || meta.status !== 'ready') return;
    const request = ++sequence; submit.disabled = true; list.replaceChildren(make('p', 'index-status', '正在读取真实片段…')); pagination.replaceChildren();
    try {
      const searching = Boolean(state.knowledgeQuery);
      const data = await api('/api/candidate-records', {scope: state.knowledgeScope, view: state.knowledgeView, q: state.knowledgeQuery, after: searching || preview ? 0 : state.knowledgeCursors[state.knowledgePage], limit: preview ? 3 : 10, run: meta.run_id});
      if (!valid() || request !== sequence) return;
      if (data.run_id !== meta.run_id) throw new Error('统一语料版本已更新，请刷新后重新浏览。');
      state.knowledgeView = data.view_sha256;
      const rows = searching ? data.results : data.items;
      list.replaceChildren(...(rows || []).map(item => {
        const row = item.record, card = make('article', 'corpus-card');
        const top = make('div', 'corpus-card-heading'); top.append(badge(corpusLabel(row), 'warning'), make('span', 'mono', row.license || row.license_family || '见用途台账')); card.append(top);
        if (['math_review', 'integrity_review', 'topic_review'].includes(data.scope)) top.append(badge(data.scope === 'math_review' ? '数学表示风险' : data.scope === 'integrity_review' ? '原文质量待审' : '标题范围待审', 'warning'));
        card.append(make('h3', '', row.source_attribution?.title || row.title_path?.join(' / ') || row.source_id), make('p', 'corpus-text', row.text));
        const tools = make('div', 'corpus-card-footer'); tools.append(make('span', 'mono', `来源 ${row.source_id}`), button('正文、来源与 JSON', () => openCorpusRecord(row, data.scope, data.view_sha256))); card.append(tools); return card;
      }));
      if (!rows?.length) list.append(make('p', 'index-status', searching ? '没有检索到匹配的片段。可以调整关键词或清除检索后浏览。' : '当前页没有片段。'));
      pagination.append(make('span', '', searching ? `本范围前 ${num(rows?.length || 0)} 条检索结果` : preview ? '所选范围中的首3条真实记录 · 不是抽样统计' : `第 ${state.knowledgePage + 1} 页 · 本范围共 ${num(data.scope_chunks)} 条候选/复核片段`));
      if (!preview && !searching) {
        const controls = make('div', 'page-buttons');
        const prev = button('上一页', () => {state.knowledgePage--; loadList();}); prev.disabled = state.knowledgePage === 0;
        const next = button('下一页', () => {state.knowledgeCursors[++state.knowledgePage] = data.next_cursor; loadList();}); next.disabled = data.next_cursor == null;
        controls.append(prev, next); pagination.append(controls);
      }
    } catch (error) {if (valid() && request === sequence) list.replaceChildren(make('p', 'page-error', error.message));}
    finally {if (valid() && request === sequence) submit.disabled = false;}
  }
  form.addEventListener('submit', event => {event.preventDefault(); state.knowledgeQuery = input.value.trim(); resetPage(); loadList();});
  scope.addEventListener('change', () => {state.knowledgeScope = scope.value; state.knowledgeView = ''; resetPage(); loadList();});
  try {
    meta = await api('/api/global-index'); if (!valid()) return;
    if (meta.status !== 'ready') {stats.replaceChildren(make('p', '', '当前统一索引未构建或未挂载。'), link('#help', '查看挂载与检查步骤'), link('#raw', '浏览本机原件')); return;}
    if (state.knowledgeRun !== meta.run_id) {state.knowledgeRun = meta.run_id; state.knowledgeView = ''; resetPage();}
    stats.replaceChildren(...[['当前可检索', num(meta.chunks), '个工程片段'], ['冻结来源批次', num(meta.cohort_count), '批次，不重复累加'], ['正式知识验收', '尚未通过', '独立事实质量与命中率待验证']].map(([label, value, hint]) => {
      const stat = make('div', 'corpus-stat'); stat.append(make('span', '', label), make('strong', '', value), make('small', '', hint)); return stat;
    }));
    const version = make('details', 'corpus-version'); version.append(make('summary', '', '索引版本与批次构成'), make('p', 'mono', meta.run_id));
    version.append(simpleTable(Object.entries(meta.cohorts || {}).map(([来源批次, 保留片段]) => ({来源批次, 保留片段})))); box.append(version);
    input.disabled = scope.disabled = clear.disabled = submit.disabled = false; await loadList();
    try {
      const roles = await api('/api/evidence-roles');
      if (valid() && roles.status === 'ready') note.textContent = `工程总量包含 ${num(roles.by_role?.ordinary_qa?.chunks || 0)} 条普通问答；研究摘要、全文和百科正文候选共 ${num(roles.r1_source_role_candidate_upper_bound)} 条，距离百万至少缺 ${num(roles.r1_minimum_gap_before_other_quality_losses)} 条，尚未扣其他质量损失。来源类型不代表事实、适用性或正式验收。`;
    } catch (error) {if (valid()) note.append(make('span', '', ' 来源角色审查当前不可读取；工程总量不代表合格知识数量。'));}
    try {
      const titles = await api('/api/title-review');
      if (valid() && titles.status === 'ready') note.append(make('span', '', ` 其中 ${num(titles.provisionally_blocked_chunks)} 条片段的源标题呈现临床/工业范围风险，暂从默认知识查询隔离；保留农业与安全接口，误删/漏检尚未测量。`));
    } catch (error) {if (valid()) note.append(make('span', '', ' 标题范围尚未核对，不代表主题相关性已通过。'));}
    try {
      const integrity = await api('/api/source-integrity');
      if (valid() && integrity.status === 'ready') note.append(make('span', '', ` 原文字面质量复核另暂隔离 ${num(integrity.additional_default_exclusions)} 条，历史原文字面筛查候选 ${num(integrity.remaining_candidate_chunks)} 条；数字疑点保留原文，未猜填修复，仍非合格R1。`));
    } catch (error) {if (valid()) note.append(make('span', '', ' 原文字面质量复核当前不可读取。'));}
    try {
      const math = await api('/api/source-math');
      if (valid() && math.status === 'ready') note.append(make('span', '', ` 原始JATS复核隔离 ${num(math.counts.flagged_chunks)} 个数学风险窗口，当前默认候选 ${num(math.remaining_candidates)} 条；非JATS及其他数学语义未由此认证。`));
    } catch (error) {if (valid()) note.append(make('span', '', ' 数学复核当前不可读取，默认范围不会回退历史材料。'));}
  } catch (error) {if (valid()) stats.replaceChildren(make('p', 'page-error', error.message), link('#help', '查看挂载与检查步骤'));}
}

async function renderAcquisition() {
  const token = ++state.acquisitionToken, host = $('acquisitionData');
  const {box, head} = panel('获取与处理进度', '按各任务的状态记录与时间展示。原件、目录、候选和索引片段使用不同口径，不能相加。');
  head.append(button('刷新进度', renderAcquisition)); box.append(make('p', 'index-status', '正在读取获取与处理记录…')); host.replaceChildren(box);
  try {
    const [data, transfer] = await Promise.all([
      api('/api/acquisition'), api('/api/pipeline-download/jobs', {target_limit:0}).catch(() => null)
    ]); if (token !== state.acquisitionToken || state.view !== 'acquisition') return;
    box.lastChild.remove();
    const checked = formatTime(new Date().toISOString());
    const queue = make('section', 'table-panel');
    queue.append(make('h3', '', '实际下载队列'), make('p', 'chart-note', '上次检查 ' + checked + '（北京时间）'));
    if (transfer?.jobs?.length) {
      const names = {queued:'排队', starting:'启动', running:'下载', completed:'完成', failed:'失败', cancelled:'已取消', cancelling:'取消中'};
      queue.append(simpleTable(transfer.jobs.slice(0,50).map(job => ({
        来源:job.source_id, 对象:job.object_id || '全部已登记对象', 状态:names[job.status] || job.status,
        实际传输:job.transferred_bytes == null ? '—' : bytes(job.transferred_bytes),
        更新时间:formatTime(job.finished_at || job.created_at)
      }))));
    } else queue.append(make('p','empty', transfer ? '没有正在运行或已登记的获取任务。' : '实际队列暂不可读取，请检查下载页。'));
    queue.append(link('/download','前往数据下载'));
    box.append(queue);
    const active = run => /running|acquiring|waiting|building|normalizing|fingerprinting/.test(run.status || '');
    const runs = [...data.runs].sort((a, b) => Number(active(b)) - Number(active(a)) || String(b.at || '').localeCompare(String(a.at || '')));
    if (runs.length) box.append(table(['任务 / 来源', '记录状态', '实际数量与范围', '更新时间（北京时间）', '失败说明'], runs, (tr, run) => {
      let amount = run.index_eligible_chunks != null ? `${num(run.index_eligible_chunks)} 工程片段` : run.verified_objects != null ? `${num(run.verified_objects)} 校验原件` : run.metadata_items != null ? `${num(run.metadata_items)} 元数据项` : '见任务记录';
      if (run.parsed_records != null) amount = `${num(run.parsed_records)} 篇已解析候选${run.parsed_characters != null ? ` · ${num(run.parsed_characters)} 正文字符` : ''} · 不计合格知识`;
      if (run.expected_unique_urls != null) amount = `${num(run.verified_objects)} / ${num(run.expected_unique_urls)} 个详情原件 · ${num(run.parsed_records)} 已解析 · ${num(run.parsed_abstract_records)} 有摘要 · 候选隔离`;
      if (run.audit_records != null) amount = `${num(run.audit_records)} 已审计工程片段 · ${num(run.lexical_relations)} 词面关系 · ${num(run.potential_cross_split_components)} 个潜在跨拆分簇 / ${num(run.potential_cross_split_records)} 条待处理`;
      if (run.parent_contexts != null) amount = `${num(run.parent_contexts)} 份上下文，关联 ${num(run.context_chunks)} 个实际片段 · 不重复计数`;
      if (run.active_release === false) amount += ' · 已被替换的历史发布';
      if (run.index_role === 'consolidated_view') amount += ' · 统一视图，不累加';
      const details = make('td');
      if (run.failures?.length) {const toggle = make('details'); toggle.append(make('summary', '', `${run.failures.length} 项失败 / 冷却`), make('pre', 'json-code', JSON.stringify(run.failures, null, 2))); details.append(toggle);} else details.textContent = '—';
      tr.append(make('td', '', run.name), make('td', '', run.status), make('td', '', amount), make('td', '', formatTime(run.at)), details);
    }));
    const sourcePanel = panel('来源覆盖与访问限制', '访问结果与用途许可分别记录；受限来源不绕过，未知用途保持隔离。'); sourcePanel.box.append(simpleTable(data.sources.map(source => ({来源: source.source_family_name, 状态: source.status, 范围与下一步: [source.blocker, source.next_action].filter(Boolean).join('；')})))); host.append(sourcePanel.box);
  } catch (error) {if (token === state.acquisitionToken) box.append(make('p', 'page-error', error.message));}
}

function applyDeepLink() {
  const tab = new URLSearchParams(location.search).get('tab');
  if (state.view === 'browse' && ['records', 'release', 'raw'].includes(tab)) state.browseTab = tab;
  if (state.view === 'acceptance' && ['r9', 'audit'].includes(tab)) state.acceptTab = tab;
}

function renderBrowse() {
  if (state.browseTab === 'release') return renderReleaseData();
  if (state.browseTab === 'raw') {
    $('rawExplorer').hidden = false;
    renderRaw();
    return;
  }
  const host = $('explorer');
  host.hidden = false;
  if (!state.snapshot) {
    host.replaceChildren(browseTabs(), make('p', 'empty', '规范记录需要对应的本机加工快照。可先浏览原始文件。'));
    return;
  }
  renderExplorer();
}

function renderResearch() {
  const host = $('researchData');
  host.hidden = false;
  const selected = researchTools[state.researchTool];
  if (selected) {
    if (host.dataset.tool === state.researchTool) return;
    const links = make('div', 'page-buttons');
    const back = make('a', 'button subtle', '全部研究工具'); back.href = '#workbench';
    if (state.researchTool === 'project-knowledge') {
      host.replaceChildren(links);
      links.append(back);
      renderProjectWorkspace(host);
      host.dataset.tool = state.researchTool;
      return;
    }
    location.replace(state.researchTool === 'download' ? '/download?panel=published' : '/' + state.researchTool);
    return;
  } else {
    const groups = [
      ['数据资产', '浏览已登记的原件、项目知识与已发布资料。', ['project-knowledge','library','download']],
      ['质量与合规', '检查原文、逐用途决定和专家送审范围。', ['quality-data','data-foundation','qualification','r1-qualification','expert-review']],
      ['训练与评测', '按本机核验结果查看独立的训练出口。', ['training-data','text-training']],
    ];
    host.replaceChildren(...groups.map(([heading, detail, keys]) => {
      const group = make('section', 'research-group');
      group.append(make('h2', '', heading), make('p', '', detail));
      const grid = make('div', 'research-grid');
      for (const key of keys) {
        const [label, description, icon] = researchTools[key];
        const href = key === 'project-knowledge' ? '#workbench/' + key : key === 'download' ? '/download?panel=published' : '/' + key;
        const entry = link(href, '', 'table-panel research-tool');
        const text = make('div');
        const availability = badge('正在核对版本');
        text.append(make('h3', '', label), make('p', '', description), availability);
        api(workbenchChecks[key]).then(data => {
          const ready = key === 'download' ? data.items.some(item => item.available) :
            key === 'qualification' ? data.runs.length > 0 : !data.status || data.status.startsWith('ready');
          availability.textContent = ready ? (data.run_id ? '可用 · ' + data.run_id : '可用') : '本机版本尚未发布';
          if (!ready) availability.classList.add('warning');
        }).catch(() => {
          availability.textContent = '本机版本待核验';
          availability.classList.add('warning');
        });
        entry.append(navigationIcon(icon, 'chart-icon'), text);
        grid.append(entry);
      }
      group.append(grid);
      return group;
    }));
    const flow = make('nav', 'quick-path');
    flow.setAttribute('aria-label', '建议工作流程');
    flow.append(link('#raw', '原始文件'), link('/qualification', '资格与用途'),
      link('/data-foundation', '逐用途交付'), link('/training-data', '训练数据'));
    host.append(flow);
  }
  host.dataset.tool = state.researchTool;
}

function renderProjectWorkspace(host) {
  const tabs = make('div', 'project-tabs'), panel = make('div', 'project-content');
  tabs.setAttribute('aria-label', '项目数据工作区');
  host.append(tabs, panel);
  const views = [['清洗进度', renderCleaningProgress], ['ZIP 清单', renderZipInventory], ['知识库查询', renderProjectKnowledge]];
  for (const [label, renderView] of views) tabs.append(button(label, event => {
    for (const tab of tabs.children) tab.setAttribute('aria-pressed', String(tab === event.currentTarget));
    panel.replaceChildren();
    renderView(panel);
  }, 'button subtle'));
  tabs.firstElementChild.click();
}

function renderCleaningProgress(host) {
  const section = panel('原始数据清洗', '核对 ZIP 原件后清洗登记的 CSV 和 JSON，并将通过的记录发布到项目知识库。');
  section.box.classList.add('project-progress');
  const controls = make('div', 'page-buttons'), pipeline = make('ol', 'project-stages');
  const detail = make('div', 'project-task-detail'), message = make('p', 'project-task-message');
  const overall = make('progress'), member = make('progress'), current = make('p', 'project-member');
  overall.setAttribute('aria-label', '文件处理进度');
  member.setAttribute('aria-label', '当前归档 CSV 字节进度');
  message.setAttribute('role', 'status');
  const actions = [['audit', '盘点 ZIP'], ['build', '清洗 ZIP 并发布'], ['documents', '准备 PMC 正文']];
  for (const [mode, label] of actions) controls.append(button(label, () => launch(mode), mode === 'build' ? 'button pri' : 'button subtle'));
  detail.append(pipeline, message, overall, current, member);
  section.box.append(controls, detail);
  host.append(section.box);
  let timer, submitting = false, error = '';
  const active = new Set(['queued', 'running']);
  const phases = { starting: '启动任务', inspecting: '盘点 ZIP', checking: '校验原件', normalizing: '清洗成员',
    documents: '核验论文和清洗段落', indexing: '构建检索索引', inventory: '记录文件处置', verifying: '校验产物', publishing: '发布知识库' };

  function paint(job) {
    for (const action of controls.children) action.disabled = submitting || active.has(job.state);
    const groups = job.mode === 'audit' ? [['盘点 ZIP', 'inspecting']] : job.mode === 'documents'
      ? [['清洗正文', 'documents'], ['校验产物', 'verifying']] : [['原件校验与清洗', 'checking', 'normalizing'],
        ['构建索引', 'indexing'], ['清单与校验', 'inventory', 'verifying'], ['发布知识库', 'publishing']];
    const step = groups.findIndex(group => group.slice(1).includes(job.phase));
    pipeline.replaceChildren(...groups.map(([name], i) => {
      const phase = make('li', '', name);
      phase.dataset.state = job.state === 'done' || i < step ? 'done' : i === step ? 'current' : 'waiting';
      if (phase.dataset.state === 'done') phase.prepend(navigationIcon('verified'));
      if (i === step && active.has(job.state)) phase.setAttribute('aria-current', 'step');
      return phase;
    }));
    const result = job.result || {};
    const summary = job.mode === 'audit' ? `已盘点 ${num(result.archives)} 份 ZIP，可在 ZIP 清单查看。` : job.mode === 'documents'
      ? `已整理 ${num(result.clean_documents || 0)} 篇论文、${num(result.clean_paragraphs || 0)} 个候选段落。` :
      `已发布 ${num(result.statistical_observations)} 条统计观测、${num(result.reference_cards)} 个检索条目。`;
    const counts = job.total > 0 ? ` · ${num(job.completed)} / ${num(job.total)} 份` : '';
    message.textContent = error || job.message || (job.state === 'done' ? summary : job.state === 'idle'
      ? '选择任务开始。已发布的知识库仍可查询。' : `${phases[job.phase] || '任务排队中'}${counts}`);
    if (job.state === 'done' && job.mode === 'build' && result.skipped_inputs?.length) {
      message.textContent += ' 待处理：' + result.skipped_inputs.map(item => item.id + '（' +
        ({not_downloaded: '待下载', source_fingerprint_mismatch: '指纹不同', source_failed_cleaning: '解析失败'}[item.reason] || item.reason) + '）').join('、');
    }
    if (job.state === 'done' && job.mode === 'documents' && result.index_status) {
      message.textContent += ' 文献拆分仍待核对。';
    }
    overall.hidden = job.state === 'idle' || !active.has(job.state) && !job.total;
    overall.max = job.total || 1;
    if (job.total) overall.value = job.completed || 0;
    else overall.removeAttribute('value');
    current.textContent = [job.asset, job.member, job.rows != null ? `已读 ${num(job.rows)} 行` : '',
      job.total_bytes ? `${bytes(job.bytes || 0)} / ${bytes(job.total_bytes)}` : ''].filter(Boolean).join(' · ');
    member.hidden = !active.has(job.state) || !job.total_bytes;
    if (!member.hidden) {member.max = job.total_bytes; member.value = job.bytes || 0;}
  }

  async function refresh() {
    if (!detail.isConnected) return;
    try { paint(await api('/api/project-knowledge/task')); }
    catch (failure) { if (detail.isConnected) message.textContent = failure.message; }
    if (detail.isConnected) timer = setTimeout(refresh, 900);
  }
  async function launch(mode) {
    submitting = true;
    for (const action of controls.children) action.disabled = true;
    error = '';
    clearTimeout(timer);
    try {
      const response = await fetch('/api/project-knowledge/task', {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({mode})});
      const job = await response.json();
      if (!response.ok) throw Error(job.error || '任务启动失败。');
    } catch (failure) {error = failure.message;}
    finally {submitting = false;}
    refresh();
  }
  refresh();
}

async function renderZipInventory(host) {
  const section = panel('ZIP 清单', '按归档成员类型和处理状态查看本机 ZIP。');
  const filters = make('div', 'explorer-controls'), output = make('div');
  section.box.append(filters, output);
  host.append(section.box);
  output.textContent = '正在读取 ZIP 盘点结果…';
  try {
    const report = await api('/api/project-knowledge/archives');
    if (!section.box.isConnected) return;
    if (!report.inspected_at) {output.textContent = '请先在清洗进度中运行「盘点 ZIP」。'; return;}
    const labels = {configured: '已登记清洗方案', pending_review: '待补许可或适配', inspection_failed: '无法读取归档'};
    const metrics = make('div', 'project-zip-metrics');
    for (const [key, label] of [['all', '本机 ZIP'], ...Object.entries(labels)]) {
      const card = make('div'); card.append(make('strong', '', num(key === 'all' ? report.items.length : report.counts[key] || 0)), make('span', '', label));
      metrics.append(card);
    }
    filters.before(metrics);
    const selector = selectField('处理状态', 'projectZipFilter', [['', '全部状态'], ...Object.entries(labels)]);
    const source = selectField('来源', 'projectZipSource', [['', '全部来源'],
      ...[...new Set(report.items.map(item => item.family))].sort().map(family => [family, family])]);
    filters.append(selector, source, button('保存盘点清单', () =>
      saveFile(JSON.stringify(report, null, 2), 'zip-inventory.json', 'application/json')));
    const list = make('div'), navigation = make('div', 'page-buttons project-pages'), pageText = make('span');
    let offset = 0;
    const prev = button('上一页', () => {offset -= 12; show();}), next = button('下一页', () => {offset += 12; show();});
    navigation.append(prev, pageText, next);
    output.replaceChildren(list, navigation);
    function show() {
      const status = selector.querySelector('select').value;
      const family = source.querySelector('select').value;
      const items = report.items.filter(item => (!status || status === item.status) && (!family || family === item.family));
      const rows = items.slice(offset, offset + 12);
      list.replaceChildren(rows.length ? table(['归档', '成员格式', '压缩 / 解压大小', '处理状态'], rows, (tr, item) => {
        const original = make('a', '', item.name);
        original.href = '#raw?' + new URLSearchParams({path: item.path.replace(/^data\/raw\//, '')});
        const name = make('td'); name.append(original, make('small', 'file-path', item.family));
        tr.append(name, make('td', '', Object.entries(item.kinds || {}).map(([kind, count]) => `${kind} × ${num(count)}`).join(' · ')),
          make('td', '', item.bytes == null ? '—' : `${bytes(item.bytes)} / ${bytes(item.expanded_bytes)}`), make('td', '', labels[item.status]));
      }) : make('p', 'empty', '没有匹配的 ZIP。'));
      pageText.textContent = items.length ? `${num(offset + 1)}–${num(offset + rows.length)} / ${num(items.length)}` : '0 份';
      prev.disabled = offset === 0; next.disabled = offset + 12 >= items.length;
    }
    for (const filter of [selector, source]) filter.addEventListener('change', () => {offset = 0; show();});
    show();
  } catch (failure) {output.textContent = failure.message;}
}

async function renderProjectKnowledge(host) {
  const section = panel('项目知识库', '按地区、指标和年份查原始统计，或按名称检索食品成分。');
  const output = make('div'), form = make('form', 'explorer-controls');
  output.setAttribute('aria-live', 'polite');
  output.textContent = '正在读取本机知识库…';
  section.box.append(form, output);
  host.append(section.box);
  try {
    const report = await api('/api/project-knowledge');
    if (!section.box.isConnected) return;
    section.head.append(badge(`${num(report.statistical_observations)} 条观测 · ${num(report.reference_cards)} 个检索条目`));
    const datasets = Object.values(report.inputs).filter(asset => asset.adapter === 'faostat');
    const modes = [['', '检索条目'], ...datasets.map(asset => [asset.id, asset.title])];
    const dataset = selectField('来源', 'projectDataset', modes);
    const fields = make('div', 'explorer-controls');
    const search = make('button', 'button', '查询'); search.type = 'submit';
    form.append(dataset, fields, search);
    fields.setAttribute('role', 'group');
    fields.setAttribute('aria-label', '查询条件');
    let filters = {}, request = 0;
    function addFilter(name, label, placeholder) {
      const group = make('label', '', label), input = make('input');
      input.name = name; input.maxLength = 160; input.placeholder = placeholder;
      group.append(input); fields.append(group); filters[name] = input;
    }
    function change() {
      request++; filters = {}; fields.replaceChildren();
      if ($('projectDataset').value) {
        for (const [key, label, example] of [['area', '地区', '如 China'], ['item', '项目', '如 Country area'],
          ['element', '指标', '如 Area'], ['year', '年份', '如 2022']]) addFilter(key, label, example);
      } else addFilter('q', '名称或关键词', '如 apple');
      output.textContent = '填写条件后查询，也可直接查看样例。';
    }
    async function showFood(item) {
      const current = ++request;
      try {
        const data = await api('/api/project-knowledge', {food: item.fdc_id, dataset: item.dataset});
        if (current !== request) return;
        output.replaceChildren(make('h3', '', data.item.description), sourceLink(data.source),
          simpleTable(data.item.nutrients.map(n => ({成分: n.name, 原始量: n.amount, 单位: n.unit}))));
      } catch (error) {if (current === request) output.textContent = error.message;}
    }
    function sourceLink(asset) {
      const row = make('p', 'chart-note', `${asset.publisher} · ${asset.version} · ${asset.licence} `);
      const original = make('a', '', '查看原件');
      original.href = '#raw?' + new URLSearchParams({path: (asset.raw_path || asset.path).replace(/^data\/raw\//, '')});
      row.append(original);
      return row;
    }
    dataset.addEventListener('change', change);
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const current = ++request, selection = $('projectDataset').value;
      const values = Object.fromEntries(Object.entries(filters).map(([key, input]) => [key, input.value.trim()]));
      output.textContent = '正在检索本机数据…';
      try {
        const result = await api('/api/project-knowledge', selection ? {dataset: selection, ...values} : values);
        if (current !== request) return;
        if (!result.items.length) {output.textContent = '没有匹配记录。'; return;}
        if (selection) {
          output.replaceChildren(sourceLink(result.source), simpleTable(result.items.map(({fields: row, record_number}) => ({
            原始行: record_number, 地区: row.Area || '', 项目: row.Item || '', 指标: row.Element || '', 年份: row.Year || '',
            原始值: row.Value, 单位: row.Unit || '', 标记: row.Flag || '', 备注: row.Note || ''
          }))));
        } else {
          output.replaceChildren(...result.items.map(item => {
            const row = make('article', 'record-section');
            const activate = () => {
              if (item.fdc_id) return showFood(item);
              $('projectDataset').value = item.dataset; change(); form.requestSubmit();
            };
            row.append(button(item.text, activate, 'text-button'), sourceLink(item));
            return row;
          }));
        }
      } catch (error) {if (current === request) output.textContent = error.message;}
    });
    change();
    form.requestSubmit();
  } catch (error) {output.textContent = error.message;}
}

function htmlEsc(text) {
  const node = document.createElement('div');
  node.textContent = text == null ? '' : String(text);
  return node.innerHTML;
}

const RELEASE_PURPOSES = ['download', 'index', 'train', 'distill', 'redistribute', 'external_teacher'];

function renderAudit() {
  const data = state.snapshot, audit = data.audit, summary = data.summary;
  const sourceTotal = key => Object.values(summary.per_source).reduce((sum, row) => sum + (row[key] || 0), 0);
  const fileRows = key => data.files.find(item => item.key === key)?.rows ?? 0;
  const cards = make('div', 'audit-grid');
  const definitions = [
    ['完成快照', data.snapshot.audited_hash_matches && data.snapshot.export_sizes_match ? '清单一致' : '需要核对', `运行 ${data.run_id} 已完成规范化处理。当前核对完成清单哈希及出口文件存在 / 体积，没有重新计算所有大文件哈希。`],
    ['完成时完整校验', audit.file_hash_verification?.passed ? `${audit.file_hash_verification.verified_output_files} 份文件` : '无可用记录', '清洗完成时，输出文件及原文数据库 SHA-256 校验通过；独立数据库实际行数与出口统计一致。'],
    ['数据用途与统计口径', '候选、自动发布和正式验收分别核算', '历史记录保留；当前数量与判定从实际发布运行读取。自动审核、专家验证与课题验收不能互相替代；未测指标如实显示。']
  ];
  for (const [label, value, description] of definitions) {const card = make('article', 'audit-card'); card.append(badge(label), make('div', 'big', value), make('p', '', description)); cards.append(card);}
  $('audit').append(cards);
  const validation = panel('工程校验与消费者检查', '区分工程检查、预期空集阻断和真实研究评测；未实测的项目不显示成 0%。');
  const checks = [['输入终态守恒', summary.validation.input_conservation ? '通过' : '未通过', '以原始输入条目为分母'], ['规范 ID 唯一', summary.validation.record_id_uniqueness ? '通过' : '未通过', '规范记录 ID'],
    ['片段 ID 唯一', summary.validation.chunk_id_uniqueness ? '通过' : '未通过', '候选片段 ID'], ['来源组拆分泄漏', summary.validation.group_split_leakage ? '检测到' : '未检测到', '工程规则检测，不代表语义改写召回已认证'],
    ...Object.entries(summary.consumer_checks).map(([key, value]) => [key, value.expected_block ? '预期阻断' : value.passed ? '格式适配通过' : '未通过', value.error || value.result_scope || '—'])];
  validation.box.append(simpleTable(checks.map(([检查项, 状态, 范围或说明]) => ({检查项, 状态, 范围或说明})))); $('audit').append(validation.box);
  const units = panel('统计口径', '同一份数据会出现在不同阶段和出处关系中，下列数字不相加。');
  const grid = make('div', 'definition-grid');
  for (const [name, description] of [
    ['原始输入', `${num(sourceTotal('input_records'))} 条物理输入条目；互斥终态与重复输入以当前冻结审计为准。`],
    ['规范记录', `${num(summary.counts.canonical_unique_records)} 条稳定 ID 记录，包含题录、拒绝、待审和候选等所有状态。`],
    ['精确去重代表', `${num(sourceTotal('deduplicated_records'))} 条，仍包括题录、拒绝与待审内容，不能全部当作有效正文。`],
    ['候选片段', `${num(summary.counts.candidate_unique_chunks)} 个正文精确不同的片段；${num(fileRows('chunk_links'))} 条多出处关联不是额外独立片段。`],
    ['来源族拆分', 'train / dev / test 按来源族计数。不是记录比例，也不是独立联通组数。'],
    ['风险、词信号与用途原因', '信号是规则观察而非事实认证；多个词、年份与阻断原因可能重叠。'],
    ['文件体积', 'GiB / MiB 使用二进制单位。清单文件体积、运行目录逻辑量和 NTFS 实际分配量互不等同。'],
    ['正式 QA 与蒸馏', `普通 QA 与模型训练分别核算；${num(fileRows('distill_candidates'))} 条蒸馏候选是原文准备，不计为合格 R3 样本。`]]) {
    const node = make('article', 'definition'); node.append(make('h3', '', name), make('p', '', description)); grid.append(node);
  }
  units.box.append(grid); $('audit').append(units.box);
  const missing = panel('尚未实测或尚未具备的维度', '保持未知，避免制造得分、地图、趋势或模型成绩。');
  const pending = [['证据接地率', '未实测'], ['事实准确率', '未实测'], ['专家误删 / 漏放率', '未实测'], ['语义 / 翻译改写全局召回', '未实测'], ['R2 检索 Hit@5', '未实测'], ['学生训练与单卡推理', '未执行 / 未验收'], ['R7 幻觉指标', '定义待确认'], ['地理地图', '缺少可信坐标；地区字段绝大部分未知'], ['按日新增趋势 / 日历热图', '当前只有一个稳定完成快照，缺少连续每日新增统计']];
  missing.box.append(simpleTable(pending.map(([维度, 状态]) => ({维度, 状态})))); $('audit').append(missing.box);
  const provenance = panel('快照与复现', '本页显示完成运行的哈希引用；原始文件与大数据留在本机。');
  provenance.box.append(simpleTable([
    {条目: '项目目录', 值: data.root}, {条目: '运行 ID', 值: data.run_id}, {条目: '完成时间', 值: formatTime(data.run.finished_at)},
    {条目: '输入清单 SHA-256', 值: data.run.input_sha256}, {条目: '数据清单 SHA-256', 值: data.snapshot.manifest_sha256},
    {条目: '清洗配置 SHA-256', 值: data.run.config_sha256}, {条目: '冻结清洗源码 SHA-256', 值: data.run.code.processing_sha256},
    {条目: '处理代码 Git 提交', 值: data.run.code.git_sha}, {条目: '教师调用次数', 值: summary.counts.teacher_calls},
    {条目: '学生训练次数', 值: data.run.training_runs}, {条目: '总墙钟秒数（含中断与恢复）', 值: audit.resources?.wall_seconds_including_interruptions},
    {条目: '本机浏览索引', 值: state.index?.status === 'ready' ? `${num(state.index.rows)} 条；仅复制元数据，无正文重复存储` : state.index?.status || '准备中'}
  ])); $('audit').append(provenance.box);
}

function formatTime(value) {
  return value ? new Date(value).toLocaleString('zh-CN', {timeZone: 'Asia/Shanghai', hour12: false}) : '—';
}

async function refreshRawInventory(rescan = false) {
  if (rescan) {
    const response = await fetch('/api/pipeline-download/refresh', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'
    });
    if (!response.ok) throw new Error('本机库存刷新失败。');
  }
  state.rawInventory = await api('/api/raw/overview');
  state.dashboardRequests.rawInventory = 'ready';
  render();
}

function renderRawSummary() {
  const inventory = state.rawInventory;
  const host = $('rawSummary');
  if (!inventory) return;
  host.hidden = false;
  const section = make('div', 'inventory-heading');
  const title = make('h2', '', '本机原始数据');
  const tools = make('div', 'page-buttons');
  const browse = make('a', 'button subtle', '浏览原件');
  browse.href = '#raw';
  const gallery = make('a', 'button subtle', '全部图表');
  gallery.href = '#gallery';
  const download = make('a', 'button subtle', '数据下载');
  download.href = '#download';
  const refresh = button('刷新库存', async () => {
    refresh.disabled = true;
    try { await refreshRawInventory(true); } catch (error) { toast(error.message); }
    finally { refresh.disabled = false; }
  });
  tools.append(browse, link('#media', '浏览影像', 'button subtle', 'image'), gallery, refresh);
  section.append(title, tools);
  const metrics = make('dl', 'inventory-grid');
  for (const [name, value] of [['原始文件', num(inventory.files)], ['库存容量', bytes(inventory.bytes)],
    ['来源族', num(Object.keys(inventory.groups).length)], ['已核验', num(inventory.status_counts?.verified)],
    ['可预览', num(inventory.previewable)], ['图片', num(inventory.types.find(row => row[0] === 'image')?.[1])]]) {
    const group = make('div');
    const definition = {'原始文件':'按本机相对路径计文件', '库存容量':'按原件字节合计',
      '来源族':'当前库存来源组', '已核验':'通过原件登记核验', '可预览':'有本机内容预览登记',
      '图片':'按图像文件扩展名统计'};
    group.title = definition[name];
    group.append(make('dt', '', name), make('dd', '', value));
    metrics.append(group);
  }
  const health = make('div', 'health-strip');
  for (const [symbol, value] of [
    ['verified','原始库存可用'],
    ...(state.historical ? [['historical', '历史汇总可查看']] : []),
    ...(state.snapshot ? [['verified', '加工快照可用']] : []),
    ['info', state.capabilities?.releases?.status === 'registered' ? '有发布运行登记' :
      state.capabilities ? '发布数据未发布' : '发布状态待核验'],
    ['search', state.capabilities?.retrieval?.status === 'ready' ? '工程索引可用' : '工程索引待就绪'],
    ['info', '学生模型训练未验证']
  ]) {
    const tag = badge(value);
    tag.prepend(navigationIcon(symbol)); health.append(tag);
  }
  host.replaceChildren(section, metrics, health);
  if (state.info?.run_id) host.append(make('p','chart-note', `运行 ${state.info.run_id} · 库存扫描 ${formatTime(inventory.scanned_at)} · 历史汇总 ${state.historical?.run.client_date ?? '—'}`));
  if (!inventory.files) host.append(make('p', 'chart-note', '本机库存为空。先在数据下载中选取一个登记样本，下载完成后查看本页。'));
}

function updateChartFilters() {
  const keys = Object.keys(state.chartSources);
  if (keys.length && !keys.includes(state.source)) state.source = '';
  const source = $('sourceFilter');
  if (source.options.length !== keys.length + 1 || keys.some((key, index) => source.options[index + 1]?.value !== key)) {
    source.replaceChildren(new Option('全部来源', ''), ...keys.map(key => new Option(key, key)));
  }
  source.value = state.source;
  const kinds = [...new Set(state.charts.map(item => item.kind))];
  if (kinds.length && !kinds.includes(state.kind)) state.kind = '';
  const kind = $('kindFilter');
  if (kind.options.length !== kinds.length + 1 || kinds.some((key, index) => kind.options[index + 1]?.value !== key)) {
    kind.replaceChildren(new Option('所有图形', ''), ...kinds.map(key => new Option(key, key)));
  }
  kind.value = state.kind;
}

function renderHelp(host) {
  const {box} = panel('核对本机数据版本', '本机服务检查发布索引、完成标记和对应的核验记录。');
  const snapshot = state.snapshot ? '已接入' :
    state.capabilities?.snapshot?.status === 'not_mounted' ? '尚未接入' : '待核验';
  const status = make('p', 'chart-note', [
    '原始库存' + (state.rawInventory ? '可用' : '待核验'),
    '历史汇总' + (state.historical ? '可用' : '待核验'),
    '加工快照' + snapshot
  ].join(' · '));
  status.setAttribute('role', 'status');
  box.append(status);
  const steps = make('ol', 'audit-list');
  for (const text of [
    '确认本机服务正在运行并访问同一端口。',
    '如需加工视图，按项目的 docs/data/dashboard.zh-CN.md 和 docs/data/compact-reproduction.zh-CN.md 挂载可核验快照；资料库和训练出口须分别发布。',
    '接入快照后重新检查数据连接。原件、影像和历史汇总使用各自的数据来源。'
  ]) steps.append(make('li', '', text));
  const links = make('div', 'page-buttons');
  links.append(link('/#raw', '浏览原始文件', 'button subtle', 'raw'),
    link('/#gallery?view=historical', '查看历史汇总图表', 'button subtle', 'historical'),
    button('重新检查数据连接', loadDashboardData, 'button subtle'));
  box.append(steps, links);
  host.replaceChildren(box);
}

function renderInventoryAnalysis() {
  const host = $('analysisData'), inventory = state.rawInventory;
  if (!inventory || state.chartView === 'historical') return;
  host.hidden = false;
  if (state.view === 'quality') {
    const quality = panel('当前核验与用途', '以下核验覆盖的是落盘原件。自动发布和课题正式验收各自使用独立证据。');
    const status = inventory.status_counts;
    quality.box.append(simpleTable([
      {维度:'工程候选', 当前值:'—', 状态: '加工快照尚未接入'},
      {维度:'已核验原件', 当前值:status.verified, 状态:'逐件登记核验'},
      {维度:'仅文件信息', 当前值:inventory.files - inventory.previewable, 状态:'当前无内容预览权限或受格式限制'},
      {维度:'用途隔离', 当前值:'—', 状态:'需核对逐用途发布版本'},
    ]));
    const rules = make('details');
    rules.append(make('summary', '', '权限限制与高风险字段'), make('p', '', '原件核验、自动发布和正式验收分别记录。农药登记、剂量和安全间隔期当前待核验，请按有效标签核对并咨询当地农技部门。'),
      link('/qualification', '核对逐用途判定'));
    quality.box.append(rules);
    host.replaceChildren(quality.box);
    return;
  }
  if (state.view !== 'sources' && state.view !== 'storage') return;
  const report = panel(state.view === 'storage' ? '本机容量与核验覆盖' : '来源明细',
    `${num(Object.keys(inventory.groups).length)} 个来源组 · 库存总量 ${bytes(inventory.bytes)} · 扫描 ${formatTime(inventory.scanned_at)}`);
  const rows = Object.values(inventory.groups).filter(row => !state.source || row.name === state.source);
  const matrix = rows.map(row => ({来源:row.name, 文件:row.files, 字节:row.bytes, 可预览:row.previewable, 已核验:row.verified,
    历史登记:row.historical, 待核验:row.unverified, 主要类型:Object.keys(row.types).slice(0,3).map(k => rawTypeNames[k] || k).join(' / ')}));
  const order = selectField('排序', 'sourceOrder', [['文件','文件数'],['字节','容量'],['可预览','可预览'],['已核验','已核验']], state.view === 'storage' ? '字节' : '文件');
  const extras = make('div', 'page-buttons');
  extras.append(order, button('导出 CSV', () => saveFile(csv(matrix), 'raw-inventory-by-source.csv', 'text/csv;charset=utf-8')));
  if (state.view === 'storage') extras.append(button('复制总字节数', () => copy(String(inventory.bytes))));
  const result = make('div');
  function update() {
    const visual = [...matrix].sort((a,b) => b[$('sourceOrder').value] - a[$('sourceOrder').value]);
    result.replaceChildren(table(['来源','文件','容量','可预览','已核验','历史登记','待核验','主要类型'], visual, (tr, row) => {
      const first = make('td');
      first.append(link('#raw?' + new URLSearchParams({family:row.来源}), row.来源, 'row-action'));
      tr.append(first, make('td','numeric',num(row.文件)), make('td','numeric',bytes(row.字节)),
        ...[row.可预览,row.已核验,row.历史登记,row.待核验].map(n => make('td','numeric',num(n))),
        make('td','',row.主要类型));
    }));
  }
  report.box.append(extras, result);
  host.replaceChildren(report.box);
  order.addEventListener('change', update);
  update();
}

function renderAcceptanceMatrix(host) {
  const criteria = [
    ['R1','≥100 万合格知识片段','按授权、去重和质量证据完成逐用途判定','/r1-qualification'],
    ['R2','独立 Hit@5 ≥85%','冻结专家金标后测量 Hit@5 及区间','/#knowledge'],
    ['R3','≥2 万条；接地率≥90%','完成蒸馏三重过滤和独立接地核验','/training-data'],
    ['R4','≥500 题 / ≥4 维，含≥100 农药题','补齐独立题及专家金标','/expert-review'],
    ['R5','≤14B；单张 48 GB 可推理','实际训练并在单卡记录峰值显存','/defense'],
    ['R6','知识准确率提高≥5 个百分点','按同一协议进行模型对比','/defense'],
    ['R7','原文：幻觉检出率降低≥30%','由课题负责人确认 ADR-0001 口径，再执行实测','/defense'],
    ['R8','报告、模型、数据集、发明专利申请和核心期刊论文','依据最终签署任务书归档产出与证明','/defense'],
    ['R9','周期 2 年、经费 4 万元','按实际立项日期与预算核对','/defense'],
  ];
  const body = table(['指标', '验收目标', '当前候选', '正式合格或实测', '当前状态', '证据入口及下一步'], criteria, (tr, [id, target, next, href], index) => {
    const status = index === 1 || index >= 4 && index <= 6 ? '未测' : '待核验';
    const proof = make('td');
    const details = make('details');
    details.append(make('summary', '', '查看缺口与入口'), make('p', '', next), link(href, '打开相关工作台'));
    proof.append(details);
    const stateCell = make('td');
    stateCell.append(badge(status, 'warning'));
    tr.append(make('td', '', id), make('td', '', target), make('td', '', index < 4 ? '版本待核验' : '—'),
      make('td', '', status === '未测' ? '未测' : '证据待核对'), stateCell, proof);
  });
  const control = button('展开完整口径', () => {
    const open = control.getAttribute('aria-expanded') !== 'true';
    control.setAttribute('aria-expanded', String(open));
    control.textContent = open ? '切换简化视图' : '展开完整口径';
    for (const detail of body.querySelectorAll('details')) detail.open = open;
  });
  control.setAttribute('aria-expanded', 'false');
  host.append(control, body);
}

function renderOverviewSources() {
  renderRawSummary();
  $('mediaData').hidden = false;
  renderMedia($('mediaData'), {featured: true});
  $('knowledgeHome').hidden = $('wikiHome').hidden = false;
  renderCorpus($('knowledgeHome'), true);
  renderWiki($('wikiHome'), true);
}

function snapshotCharts(snapshot, source = '') {
  if (!snapshot) return [];
  try { return buildCharts(snapshot, source); }
  catch { return null; }
}

function renderChartEmpty(incompatible = false) {
  const archived = state.chartView === 'historical';
  const availability = state.dashboardRequests?.[archived ? 'historical' : 'rawInventory'];
  const scope = archived ? '历史汇总' : '本机库存';
  const message = incompatible ? `${scope}的统计字段不足，暂时无法绘制。` :
    availability === 'loading' ? `正在读取${scope}…` :
    availability === 'unavailable' ? `${scope}暂不可读取。` : `${scope}暂无可绘制的图表。`;
  const empty = make('div', 'empty', message);
  empty.setAttribute('role', 'status');
  if (availability === 'unavailable') empty.append(button('重新读取', loadDashboardData));
  if (archived) empty.append(link('#' + state.view, '切换到本机数据'));
  if (!archived && availability === 'ready' && !state.rawInventory?.files) {
    empty.append(link('#download', '下载样例'));
  }
  $('chartGrid').replaceChildren(empty);
  $('chartGrid').hidden = false;
}

let pilotRevision = 0;
function pilotView() {
  if (state.view === 'pilot') return pilotPaths[location.pathname] || 'overview';
  if (state.view === 'gallery' && state.chartView === 'pilot') return 'charts';
  if (state.view === 'acceptance' && state.acceptTab === 'r9') return 'ledger';
  return '';
}

function showPilot(view, revision) {
  const host = $('pilotContent');
  host.hidden = false;
  import('./pilot.js').then(module => {
    if (revision === pilotRevision) module.mountPilot(host, view);
  }).catch(() => {
    if (revision !== pilotRevision) return;
    host.replaceChildren(make('p', 'chart-note', '课题页面暂时无法加载。'),
      button('重新检查', () => showPilot(view, revision)));
  });
}

function render() {
  const revision = ++pilotRevision;
  const pilot = pilotView();
  const current = sections[state.view];
  document.querySelector('.page-heading').classList.toggle('field-pattern', state.view === 'overview');
  document.querySelector('.page-heading').hidden = Boolean(pilot);
  const research = state.view === 'workbench' && researchTools[state.researchTool];
  renderDashboardStatus();
  const showingImages = state.view === 'browse' && state.browseTab === 'raw' && state.rawFilters.type === 'image';
  $('pageTitle').textContent = showingImages ? sections.media[1] : research ? research[0] : current[1];
  $('pageDescription').textContent = showingImages ? sections.media[2] : research ? research[1] : current[2];
  document.title = $('pageTitle').textContent + ' · AgriTrust';
  for (const id of ['metrics', 'snapshotContext', 'sectionIntro', 'chartGrid', 'knowledgeHome', 'wikiHome',
    'knowledgeData', 'wikiData', 'acquisitionData', 'explorer', 'releaseData', 'rawExplorer',
    'readiness', 'audit', 'acceptance', 'overviewDetails', 'downloadData', 'rawSummary', 'researchData',
    'chartViews', 'mediaData', 'analysisData', 'pilotContent', 'pilotEntry']) $(id).hidden = true;
  document.querySelector('.filterbar').hidden = true;
  document.querySelector('.snapshot-pill').hidden = true;
  $('onboarding').hidden = !state.snapshot || state.view !== 'overview';
  updateNavigation();
  disposeCardCharts();
  if (pilot) return showPilot(pilot, revision);
  $('pilotEntry').hidden = state.view !== 'overview';
  if (state.view === 'workbench') return renderResearch();
  if (state.view === 'download') {
    $('downloadData').hidden = false;
    import('./download.js').then(module => module.showDownload(state.downloadSource)).catch(() => {
      $('downloadNotice').textContent = '下载页暂不可用。请刷新页面后重试。';
    });
    return;
  }
  if (state.view === 'media' || showingImages) {
    $('mediaData').hidden = false;
    renderMedia($('mediaData'), {family: state.rawFilters.family, only: state.rawFilters.preview === 'yes', initialQuery: state.rawFilters.q});
    return;
  }
  if (state.view === 'help') {
    $('analysisData').hidden = false;
    renderHelp($('analysisData'));
    return;
  }
  if (state.view === 'knowledge') {
    $('knowledgeData').hidden = false;
    return renderCorpus($('knowledgeData'));
  }
  if (state.view === 'wiki') {
    $('wikiData').hidden = false;
    return renderWiki($('wikiData'));
  }
  if (state.view === 'acquisition') {
    $('acquisitionData').hidden = false;
    return renderAcquisition();
  }
  if (state.view === 'browse') {
    $('releaseData').hidden = state.browseTab !== 'release';
    return renderBrowse();
  }
  if (state.view === 'acceptance') {
    $('acceptance').hidden = false;
    $('readiness').hidden = !state.snapshot || state.acceptTab !== 'r9';
    $('audit').hidden = !state.snapshot || state.acceptTab !== 'audit';
    return renderAcceptance();
  }
  renderChartPage(current);
}

function renderChartPage(current) {
  const archive = state.chartView === 'historical';
  const selectedSnapshot = archive ? state.historical : state.snapshot;
  const rawSources = !archive && state.rawInventory?.groups || {};
  const selectedSources = selectedSnapshot?.summary.per_source || rawSources;
  state.chartSources = selectedSources;
  if (Object.keys(selectedSources).length && !Object.hasOwn(selectedSources, state.source)) state.source = '';
  const models = snapshotCharts(selectedSnapshot, state.source);
  if (models === null && !archive) {
    state.chartSources = rawSources;
    if (!Object.hasOwn(rawSources, state.source)) state.source = '';
  }
  const liveCharts = archive ? [] : buildRawCharts(state.rawInventory, models?.length ? '' : state.source);
  state.charts = [...(models || []), ...liveCharts];
  if (state.source) {
    const baseline = models?.length ? [...(snapshotCharts(selectedSnapshot) || []), ...liveCharts] :
      archive ? [] : buildRawCharts(state.rawInventory);
    const selected = new Map(state.charts.map(chart => [chart.id, chart]));
    state.charts = baseline.map(chart => selected.get(chart.id) || {
      ...chart, scope: state.source, rows: [], note: '当前来源未提供这一统计维度。切换到全部来源可查看可用范围。'
    });
  }
  if (state.historical || state.view === 'gallery') {
    const bar = $('chartViews'); bar.hidden = false;
    const views = [['current', state.snapshot ? '本机数据与当前快照' : '本机原始库存']];
    if (state.historical) views.push(['historical', `历史加工 · ${state.historical.run.client_date}`]);
    if (state.view === 'gallery') views.push(['pilot', '课题图表']);
    bar.replaceChildren(...views.map(([key, label]) => {
      const tab = button(label, () => {
        state.chartView = key; state.source = ''; state.kind = ''; state.search = ''; $('chartSearch').value = '';
        writeChartURL();
        render();
      }, state.chartView === key ? 'button pri' : 'button subtle');
      tab.setAttribute('aria-pressed', String(state.chartView === key));
      return tab;
    }));
  }
  updateChartFilters();
  if (state.view === 'gallery') {
    const live = state.rawInventory ? buildRawCharts(state.rawInventory).length : null;
    const history = state.historical ? snapshotCharts(state.historical) : null;
    $('pageDescription').textContent = [
      '本机原始库存 ' + (live === null ? '待读取' : `${live} 图`),
      '历史加工 ' + (history === null ? '待读取' : `${history.length} 图`),
      ...(live !== null && history !== null ? [`合计 ${live + history.length} 个图表视图`] : [])
    ].join(' / ') + '。分别使用各自的时间与数据口径。';
  }
  if (['sources', 'quality', 'storage'].includes(state.view)) renderInventoryAnalysis();
  if (state.view === 'overview') {
    renderOverviewSources();
    if (state.snapshot) {
      $('overviewDetails').hidden = false;
      renderOverviewDetails();
    }
  }
  const hasSnapshotCharts = !archive && Boolean(models?.length);
  if (hasSnapshotCharts) {
    $('metrics').hidden = $('snapshotContext').hidden = false;
    document.querySelector('.snapshot-pill').hidden = false;
    updateMetrics();
  }
  if (!state.charts.length) return renderChartEmpty(models === null);

  const intro = archive ? '历史加工图表' : hasSnapshotCharts ? current[3] : '本机库存图表';
  const description = archive ? `完成审计 · ${state.historical.run.client_date} · ${state.historical.run_id}` :
    hasSnapshotCharts ? '标记“全量快照”的图不随来源筛选。' :
      models === null ? '加工快照的统计字段不足。当前显示本机库存。' : '按本机落盘文件实时统计。';
  $('sectionIntro').replaceChildren(make('h2', '', intro), make('p', '', description));
  $('sectionIntro').hidden = false;
  document.querySelector('.filterbar').hidden = false;
  $('chartSearch').disabled = $('kindFilter').disabled = false;
  drawCharts();
}

function renderOnboarding(snapshot) {
  const box = $('onboarding');
  if (!box) return;
  const counts = snapshot.summary?.counts || {};
  const chunks = Number(counts.formal_index_chunks || 0);
  const candidates = Number(counts.candidate_unique_chunks || 0);
  const rawFiles = (snapshot.input?.sources || []).reduce((sum, item) => sum + Number(item.files || 0), 0);
  const hasData = chunks > 0 || candidates > 0 || rawFiles > 0;
  box.hidden = false; box.replaceChildren();
  const head = make('div', 'onboarding-head');
  head.append(make('span', 'eyebrow', 'FIRST RUN GUIDE'), make('h2', '', hasData ? '系统已经可以浏览，按需继续采集' : '首次打开没有数据是正常状态'),
    make('p', '', hasData ? '当前已看到本机已完成快照；如果你换了电脑或刚克隆仓库，请先用采集流水线取得原始资产，再运行整理脚本。' : '看板只展示本机已完成视图。新仓库默认没有原始资产，请先按下面四步使用整个系统。'));
  if (!hasData) head.append(make('span', 'onboarding-badge', '当前未发现已发布片段或原始文件'));
  box.append(head);
  const steps = make('ol', 'onboarding-steps');
  const data = [
    ['1', '下载原始资产', '进入原始数据采集下载页，选择已登记来源；可下载全部对象，也可填写单个 object_id。', '打开采集下载', () => {location.hash = 'download';}],
    ['2', '观察传输状态', '下载任务会显示保存路径、文件大小、进度、速度、取消与重试；中断后重试可续传。', '查看任务队列', () => {location.hash = 'download';}],
    ['3', '运行整理流水线', '回到命令行按 docs/data/continuous-preparation-pipeline.zh-CN.md 处理 data/raw 中的原件；下载不等于合格数据。', '查看资料库', () => {location.hash = 'workbench/library';}],
    ['4', '刷新并复核', '整理后重启或刷新看板，检查资料库、资格、逐用途交付与验收页；未放行项仍按规则隔离。', '查看达标口径', () => {location.hash = 'acceptance';}]
  ];
  for (const [number, title, description, label, action] of data) {
    const item = make('li', 'onboarding-step');
    item.append(make('span', 'onboarding-number', number), make('strong', '', title), make('p', '', description), button(label, action));
    steps.append(item);
  }
  box.append(steps);
  box.append(make('p', 'onboarding-note', '说明：页面不会从看板数据库导出“原始数据”。原始文件由项目采集脚本从公开来源直接流式下载到 data/raw/。'));
}

async function pollStatus(generation) {
  if (generation !== dashboardGeneration || !state.snapshot) return;
  try {
    const previous = state.index?.status;
    const index = await api('/api/status');
    if (generation !== dashboardGeneration) return;
    state.index = index;
    updateIndexMessage();
    if (previous !== 'ready' && state.index.status === 'ready' && state.view === 'browse' && state.browseTab === 'records' && state.recordsTab === 'records') loadRecords();
    if (previous !== 'ready' && state.index.status === 'ready' && state.view === 'overview') renderOverviewDetails();
    if (state.index.status !== 'ready' && state.index.status !== 'failed') {
      setTimeout(() => pollStatus(generation), 4000);
    }
  } catch {
    if (generation !== dashboardGeneration) return;
    state.index = {status: 'failed', error: '暂时无法读取记录浏览索引'};
    updateIndexMessage();
  }
}

function syncLocation() {
  const [hash, query = ''] = location.hash.slice(1).split('?');
  const [section, tool] = hash.split('/');
  const target = sectionAliases[section] ?? section;
  state.view = Object.hasOwn(pilotPaths, location.pathname) ? 'pilot' :
    !section && location.pathname === '/download' ? 'download' :
      Object.hasOwn(sections, target) && target !== 'pilot' ? target : 'overview';
  const params = new URLSearchParams(query);
  state.chartView = params.get('view') === 'historical' ? 'historical' :
    state.view === 'gallery' && params.get('view') === 'pilot' ? 'pilot' : 'current';
  state.source = params.get('source') || '';
  state.kind = params.get('kind') || '';
  state.search = $('chartSearch').value = params.get('search') || '';
  state.chartStatus = $('chartStatus').value = params.get('status') || '';

  state.downloadSource = state.view === 'download' ? params.get('source') || new URLSearchParams(location.search).get('source') : '';
  state.researchTool = section === 'qualification' ? 'qualification' :
    state.view === 'workbench' && Object.hasOwn(researchTools, tool) ? tool : '';
  state.browseTab = section === 'releaseData' ? 'release' : (section === 'raw' || !state.snapshot) ? 'raw' : 'records';
  state.acceptTab = hash === 'audit' ? 'audit' : 'r9';
  applyDeepLink();
  state.openRaw = null;
  Object.assign(state.rawFilters, {family: '', type: '', q: '', preview: 'yes', offset: 0});
  if (section === 'raw' || section === 'media') {
    const parameters = new URLSearchParams(query);
    const family = parameters.get('family') || '', type = parameters.get('type') || '';
    const defaultPreview = section === 'media' || family || type ? '' : 'yes';
    Object.assign(state.rawFilters, {family, type,
      preview: parameters.has('preview') ? (parameters.get('preview') === 'yes' ? 'yes' : '') : defaultPreview,
      q: parameters.get('q') || '', offset: 0});
    const path = parameters.get('path');
    if (path) state.openRaw = {path, offset: parameters.get('offset')};
  }
}

function writeChartURL() {
  if (!chartPages.has(state.view)) return;
  const params = new URLSearchParams();
  for (const [key, value] of [['view', state.chartView === 'current' ? '' : state.chartView],
    ['source', state.source], ['kind', state.kind], ['search', state.search], ['status', state.chartStatus]]) {
    if (value) params.set(key, value);
  }
  history.replaceState(null, '', '#' + state.view + (params.size ? '?' + params : ''));
}

function bindEvents() {
  document.querySelector('.skip-link').addEventListener('click', event => {
    event.preventDefault();
    $('main').focus();
    $('main').scrollIntoView();
  });
  window.addEventListener('hashchange', () => {
    syncLocation();
    if (!state.dashboardRequests && !pilotView()) loadDashboardData();
    state.request++;
    render();
    window.scrollTo({top: 0});
  });
  decorateIcons(document);
  setNavigationOpen = bindDrawer($('sidebar'), $('menuToggle'), $('navBackdrop'), document.querySelector('.workspace'));
  setupNavigation($('navigation'), () => setNavigationOpen(false));
  $('sourceFilter').addEventListener('change', event => {state.source = event.target.value; writeChartURL(); resetRecordPage(); render();});
  $('chartSearch').addEventListener('input', event => {state.search = event.target.value; writeChartURL(); drawCharts();});
  $('kindFilter').addEventListener('change', event => {state.kind = event.target.value; writeChartURL(); drawCharts();});
  $('chartStatus').addEventListener('change', event => {state.chartStatus = event.target.value; writeChartURL(); drawCharts();});
  $('resetFilters').addEventListener('click', () => {
    state.source = state.search = state.kind = state.chartStatus = $('chartSearch').value = $('chartStatus').value = '';
    writeChartURL(); resetRecordPage(); render();
  });
  window.addEventListener('agritrust-inventory-updated', () => {
    refreshRawInventory().catch(() => toast('无法重新读取本机库存。'));
  });
  $('fullscreen').addEventListener('click', async () => {
    try {if (document.fullscreenElement) await document.exitFullscreen(); else await document.documentElement.requestFullscreen();} catch {toast('浏览器未允许全屏，可以使用 F11。');}
  });
  $('exportSummary').addEventListener('click', () => {
    const data = state.snapshot || state.rawInventory;
    if (data) saveFile(JSON.stringify(data, null, 2), (state.snapshot?.run_id || 'local-raw') + '-dashboard-summary.json', 'application/json');
  });
  $('closeChart').addEventListener('click', () => $('chartDialog').close());
  $('chartDialog').addEventListener('close', () => {dialogSizeObserver?.disconnect(); dialogInstance?.dispose(); dialogInstance = null;});
  $('closeRecord').addEventListener('click', () => $('recordDialog').close());
  $('closeRaw').addEventListener('click', () => $('rawDialog').close());
  $('rawDialog').addEventListener('close', () => {if (!$('rawDialog').open) state.rawDetailToken++;});
  $('closeKnowledge').addEventListener('click', () => $('knowledgeDialog').close());
  $('closeWiki').addEventListener('click', () => {state.wikiDetailToken++; $('wikiDialog').close();});
  $('recordDialog').addEventListener('close', () => {state.recordToken++;});
  $('downloadCsv').addEventListener('click', () => {if (state.chartDialog) saveFile(csv(state.chartDialog.rows), `${state.chartDialog.exportRun || 'local-raw'}-${state.chartDialog.id}.csv`, 'text/csv;charset=utf-8');});
  $('downloadChart').addEventListener('click', () => {
    if (dialogInstance) downloadImage(dialogInstance, state.chartDialog.id + '.png');
  });
  $('showChartData').addEventListener('click', () => {
    const showChart = $('dialogChart').hidden;
    $('dialogChart').hidden = !showChart;
    $('dialogData').hidden = showChart;
    if (showChart) requestAnimationFrame(displayDialogChart);
  });

}

let dashboardGeneration = 0;
let dashboardLoad;
let dashboardFrame;

function renderDashboardStatus() {
  if (pilotView()) {
    $('connectionText').textContent = '本机只读';
    $('sideRun').textContent = '课题试运营';
    $('exportSummary').disabled = true;
    $('exportSummary').title = '请使用当前页面提供的台账或图表导出';
    $('notice').hidden = true;
    return;
  }
  const requests = Object.values(state.dashboardRequests ?? {});
  const connected = requests.includes('ready');
  const checking = requests.includes('loading');
  const disconnected = requests.length > 0 && !connected && !checking;
  $('connectionText').textContent = connected ? '本机已连接' : disconnected ? '暂未连接' : '连接中';
  $('sideRun').textContent = state.snapshot ? '图表快照 · ' + state.snapshot.run_id :
    state.rawInventory ? '本机原始库存可用' : state.historical ? '历史汇总可用' : connected ? '本机服务已连接' :
      disconnected ? '等待连接本机服务' : '正在连接…';
  $('exportSummary').disabled = !(state.snapshot || state.rawInventory);
  if ($('exportSummary').disabled) $('exportSummary').title = '当前没有可导出的本机概览';
  else $('exportSummary').removeAttribute('title');

  const notice = $('notice');
  if (disconnected && notice.hidden) {
    notice.replaceChildren(navigationIcon('info'), make('span', '', '暂时无法连接本机服务。'),
      button('重新检查', loadDashboardData, 'button subtle'));
  }
  notice.hidden = !disconnected;
}

function scheduleDashboardRender(resource) {
  renderDashboardStatus();
  const viewNeedsUpdate = !pilotView() && (chartPages.has(state.view) || state.view === 'help' ||
    (state.view === 'acceptance' && resource === 'snapshot') ||
    (state.view === 'browse' && state.rawFilters.type !== 'image' &&
      ['rawInventory', 'capabilities', 'snapshot'].includes(resource)));
  if (viewNeedsUpdate && !dashboardFrame) {
    dashboardFrame = requestAnimationFrame(() => {
      dashboardFrame = null;
      if (!pilotView() && (chartPages.has(state.view) || ['help', 'acceptance', 'browse'].includes(state.view))) render();
    });
  }
}

function loadDashboardData() {
  if (dashboardLoad) return dashboardLoad;
  const generation = ++dashboardGeneration;
  state.dashboardRequests = Object.fromEntries(
    ['rawInventory', 'historical', 'info', 'capabilities'].map(key => [key, 'loading'])
  );
  renderDashboardStatus();

  async function load(key, path, accepts = Boolean) {
    let value = null;
    try {
      const response = await api(path);
      if (accepts(response)) value = response;
    }
    catch { /* Availability is rendered in the corresponding view. */ }
    state[key] = value;
    state.dashboardRequests[key] = value ? 'ready' : 'unavailable';
    scheduleDashboardRender(key);
    return value;
  }

  async function loadSnapshot() {
    const capabilities = await load('capabilities', '/api/capabilities');
    const oldRun = state.snapshot?.run_id;
    if (capabilities?.snapshot?.status === 'ready') {
      await load('snapshot', '/api/summary', response =>
        response?.run_id === capabilities.snapshot.run_id && Boolean(response.summary?.per_source));
    } else {
      state.snapshot = null;
    }
    if (!state.snapshot) {
      state.index = null;
      $('snapshotFooter').textContent = '库存来自本机目录，历史加工图表标有审计日期。';
      if (oldRun) scheduleDashboardRender('snapshot');
      return;
    }
    const snapshot = state.snapshot;
    $('snapshotName').textContent = '图表快照 · ' + snapshot.run_id;
    const finishedAt = snapshot.run?.finished_at;
    $('snapshotFooter').textContent = finishedAt ?
      `快照完成于 ${formatTime(finishedAt)}（北京时间） · 页面仅加载汇总和当前页` :
      `加工快照 · ${snapshot.run_id} · 页面仅加载汇总和当前页`;
    if (oldRun !== snapshot.run_id) {
      state.index = null;
      if (state.view === 'browse') syncLocation();
      renderOnboarding(snapshot);
    }
    pollStatus(generation);
  }

  dashboardLoad = Promise.allSettled([
    load('rawInventory', '/api/raw/overview'),
    load('historical', '/api/historical-charts'),
    load('info', '/api/info'),
    loadSnapshot()
  ]).finally(() => {
    dashboardLoad = null;
    renderDashboardStatus();
  });
  return dashboardLoad;
}

bindEvents();
syncLocation();
if (!pilotView()) loadDashboardData();
render();
