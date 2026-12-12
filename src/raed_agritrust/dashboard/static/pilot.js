import {link, node, wrapTable} from './shell.js';
import {action, chartsFor, csv, save} from './pilot-charts.js';

const gradeNames = {measured: '实测', pilot: '试运行', historical: '历史口径', unmet: '未达成'};
const titles = {
  overview: ['课题驾驶舱', '查看课题目标、本机证据和验收缺口。'],
  consult: ['咨询演示台', '用本机资料回答有据的问题，并说明何时需要补充条件。'],
  knowledge: ['知识库与检索', '检索本机参考卡片，并追溯来源、许可与版本。'],
  distill: ['证据蒸馏', '查看过滤规则、样本结构和教师调用门禁。'],
  eval: ['幻觉与农药安全评测', '查看正式评测缺口、历史来源准备和安全拒答。'],
  model: ['小模型与单卡服务', '核对候选底座、可复现实测清单和部署条件。'],
  ledger: ['课题指标台账', '逐项核对 R1–R9 的目标、当前值、证据和下一步。'],
  defense: ['课题汇报放映', '按主题浏览驾驶舱与指标台账的同源证据。'],
  charts: ['课题图表', '查看试运营统计、研究计划与历史来源复核。'],
};
const sourceGuide = {url: '/api/pilot/evidence?document=baseline', path: 'configs/baseline.json'};
const scopeLabels = {crop: '作物', area: '地区', year: '年份', element: '指标'};
const number = new Intl.NumberFormat('zh-CN', {maximumFractionDigits: 8});
const shown = value => typeof value === 'number' ? number.format(value) : String(value ?? '未测');
let routeGeneration = 0;

async function get(path, params) {
  const query = new URLSearchParams(params);
  let response, data;
  try {
    response = await fetch('/api/pilot/' + path + (query.size ? '?' + query : ''), {
      signal: AbortSignal.timeout(5000), cache: 'no-store',
    });
    data = await response.json();
  } catch (error) {
    throw new Error(error.name === 'TimeoutError' ? '读取本机证据超时。' : '无法读取当前本机服务。');
  }
  if (!response.ok) throw new Error(data.reason === 'timeout' ? '查询超时，请缩小查询范围。' :
    data.action || data.error || '当前数据暂不可读。');
  return data;
}

function section(title, description = '') {
  const area = node('section', '', 'table-panel pilot-panel');
  area.append(node('h2', title));
  if (description) area.append(node('p', description, 'pilot-description'));
  return area;
}

function gradeBadge(grade, evidence = sourceGuide) {
  const badge = link(evidence.url || sourceGuide.url, gradeNames[grade] || gradeNames.pilot, 'grade-badge');
  badge.dataset.grade = grade;
  badge.title = [gradeNames[grade], evidence.path, evidence.mtime].filter(Boolean).join(' · ');
  badge.setAttribute('aria-label', badge.textContent + ' · 查看证据');
  return badge;
}

function value(label, content, unit, grade, evidence) {
  const line = node('span', '', 'pilot-value');
  line.append(node('strong', `${label ? label + ' ' : ''}${shown(content)}${unit ? ' ' + unit : ''}`), gradeBadge(grade, evidence));
  return line;
}

function targetChip(text, evidence) {
  const item = link(evidence.url, text, 'pilot-target');
  item.title = '查看任务要求 · ' + (evidence.path || '来源');
  return item;
}

function stats(items) {
  const grid = node('div', '', 'pilot-stat-grid');
  for (const metric of items) {
    const card = node('article', '', 'pilot-stat');
    card.append(node('span', metric.label), value('', metric.value, metric.unit, metric.grade, metric.evidence));
    if (metric.note) card.append(node('p', metric.note, 'pilot-description'));
    grid.append(card);
  }
  return grid;
}

function footer(host) {
  const container = node('footer', '', 'pilot-footer');
  container.dataset.gradeCounts = 'true';
  const recount = () => {
    container.textContent = '本页数字等级 · ' + Object.entries(gradeNames).map(([key, label]) =>
      label + ' ' + host.querySelectorAll(`.grade-badge[data-grade="${key}"]`).length).join(' / ');
  };
  recount();
  const observer = new MutationObserver(changes => {
    if (changes.some(change => change.target !== container)) recount();
  });
  observer.observe(host, {childList: true, subtree: true});
  const lifetime = new MutationObserver(() => {
    if (container.isConnected) return;
    observer.disconnect();
    lifetime.disconnect();
  });
  lifetime.observe(host, {childList: true});
  return container;
}

function heading(name, title = titles[name][0]) {
  const head = node('header', '', 'pilot-heading' + (name === 'overview' ? ' field-pattern' : ''));
  head.append(node('span', name === 'defense' ? '汇报放映' : '课题试运营', 'eyebrow'), node('h1', title),
    node('p', titles[name][1]), gradeBadge('pilot'));
  return head;
}

function failure(container, message, retry) {
  const area = node('div', '', 'release-state');
  area.setAttribute('role', 'status');
  area.append(node('strong', message || '数据暂不可读。'), action('重新检查', retry),
    link('/#raw', '查看原始库存'), link('/#gallery?view=historical', '查看历史汇总'));
  container.replaceChildren(area);
}

function list(contents) {
  const list = node('ul', '', 'pilot-list');
  for (const content of contents) {
    const li = node('li');
    li.append(content);
    list.append(li);
  }
  return list;
}

function table(headers, rows, title) {
  const table = node('table');
  table.setAttribute('aria-label', title);
  const header = node('tr');
  for (const label of headers) {
    const th = node('th', label);
    th.scope = 'col';
    header.append(th);
  }
  const head = node('thead');
  head.append(header);
  const body = node('tbody');
  for (const row of rows) {
    const tr = node('tr');
    for (const content of row) {
      const td = node('td');
      td.append(content ?? '未提供');
      tr.append(td);
    }
    body.append(tr);
  }
  table.append(head, body);
  const holder = node('div');
  holder.append(table);
  wrapTable(table);
  return holder;
}

function controls(items) {
  const bar = node('div', '', 'page-buttons pilot-controls');
  bar.append(...items);
  return bar;
}

function ledgerTable(data, exportControls = true) {
  const area = section('R1–R9 指标', '展开条目可查看任务要求、计量口径和补测条件。');
  const items = data.rows.map(row => {
    const detail = node('details', '', 'pilot-ledger-row');
    const summary = node('summary', '', 'pilot-ledger-summary');
    // The expandable label is a plain text control. Evidence links remain alongside it.
    summary.append(node('strong', row.id + ' · ' + row.label), node('span', shown(row.current) + (row.unit ? ' ' + row.unit : '')));
    detail.append(summary, table(['目标', '当前', '口径', '证据', '缺口', '下一步'], [[
      targetChip(row.target, row.target_evidence), value('', row.current, row.unit, row.grade, row.evidence), row.basis,
      link(row.evidence.url, '打开证据 · ' + row.evidence.path, 'pilot-source'), row.gap, row.next,
    ]], row.label));
    const entry = node('div', '', 'pilot-ledger-entry');
    entry.append(gradeBadge(row.grade, row.evidence), detail);
    return entry;
  });
  const groups = [['技术指标', items.slice(0, 7)], ['成果形式', items.slice(7, 8)], ['管理约束', items.slice(8)]];
  const grid = node('div', '', 'pilot-ledger-grid');
  for (const [name, entries] of groups) {
    const group = node('section', '', 'pilot-subpanel');
    group.append(node('h3', name), ...entries);
    grid.append(group);
  }
  area.append(grid);
  if (exportControls) {
    const rows = [['指标', '名称', '目标', '当前', '单位', '等级', '口径', '证据路径', '缺口', '下一步'],
      ...data.rows.map(row => [row.id, row.label, row.target, row.current, row.unit, gradeNames[row.grade],
        row.basis, row.evidence.path, row.gap, row.next])];
    const date = data.generated_at.slice(0, 10);
    const cell = text => String(text ?? '').replaceAll('|', '\\|').replace(/\r?\n/g, ' ');
    area.append(controls([
      action('展开全部指标', event => {
        const open = event.currentTarget.getAttribute('aria-expanded') !== 'true';
        for (const detail of area.querySelectorAll('details')) detail.open = open;
        event.currentTarget.setAttribute('aria-expanded', String(open));
        event.currentTarget.textContent = open ? '收起全部指标' : '展开全部指标';
      }),
      action('导出 CSV', () => save(`pilot-ledger-${date}.csv`, csv(rows), 'text/csv;charset=utf-8')),
      action('导出 Markdown', () => save(`pilot-ledger-${date}.md`, '# 指标台账\n\n' +
        [rows[0], rows[0].map(() => '---'), ...rows.slice(1)].map(row => '| ' + row.map(cell).join(' | ') + ' |').join('\n'),
        'text/markdown;charset=utf-8')),
      action('打印 A4', () => window.print()),
    ]));
  }
  return area;
}

function select(name, label, options, initial) {
  const box = node('label', label);
  const input = node('select');
  input.name = name;
  input.append(new Option('由问题识别', ''));
  for (const [text, key] of Object.entries(options)) input.append(new Option(text, key));
  if (initial && ![...input.options].some(option => option.value === initial)) input.append(new Option(initial, initial));
  input.value = initial || '';
  box.append(input);
  return box;
}

function evidenceCard(evidence, position, showMatch = true) {
  const card = node('article', '', 'pilot-evidence');
  card.append(node('h3', evidence.title || '本机证据'), gradeBadge(evidence.grade, evidence));
  if (evidence.text && evidence.text !== evidence.title) card.append(node('p', evidence.text.slice(0, 180)));
  const scope = node('p', `${evidence.family} · ${evidence.version} · ${evidence.licence}`, 'pilot-description');
  card.append(scope);
  if (showMatch && evidence.match) {
    card.append(node('p', '词项 ' + evidence.match.terms.join('、')),
      value('匹配分', evidence.match.score, '', 'pilot', evidence),
      value('长度归一', evidence.match.length_normalization, '', 'pilot', evidence),
      value('来源权重', evidence.match.source_weight, '', 'pilot', evidence));
  }
  const detail = node('details');
  detail.append(node('summary', '证据位置与登记'), node('p', evidence.path || '未提供'),
    node('p', 'SHA-256 ' + (evidence.sha256 || '未提供')));
  if (evidence.locator) {
    const location = Object.entries(evidence.locator).map(([key, data]) =>
      typeof data === 'number' ? value(key, data, '', evidence.grade, evidence) : node('span', key + ' ' + data));
    detail.append(list(location));
  }
  const links = [link(evidence.url, '打开本机证据')];
  if (/^https:\/\//i.test(evidence.source_url)) links.push(link(evidence.source_url, '查看发布源'));
  if (/^https:\/\//i.test(evidence.licence_url)) links.push(link(evidence.licence_url, '查看许可'));
  detail.append(controls(links));
  card.append(detail);
  card.id = 'pilot-evidence-' + position;
  return card;
}

function traces(result, evidence) {
  const details = node('details', '', 'pilot-trace');
  const code = node('code', result.trace_id);
  const status = node('span');
  status.setAttribute('role', 'status');
  details.append(node('summary', '证据链与复现'), code, action('复制追踪编号', async () => {
    try {
      await navigator.clipboard.writeText(result.trace_id);
      status.textContent = '已复制追踪编号。';
    } catch {status.textContent = '剪贴板不可用，可选中编号复制。';}
  }), status, list(result.steps.map(step => {
    const line = node('span');
    line.append(step.name + ' · ' + step.detail + ' ',
      step.ms === null ? node('span', '未执行') : value('', step.ms, 'ms', 'pilot', evidence));
    return line;
  })));
  return details;
}

function consultResult(result, answer, supports, updateSlot) {
  const evidence = result.evidence[0] || result.evidence_basis;
  answer.replaceChildren(node('h2', '回答'), node('span', ({
    answer: '有据回答', clarify: '需要澄清', abstain: '拒答',
  })[result.decision], 'decision-badge'), gradeBadge('pilot', evidence));
  answer.querySelector('.decision-badge').dataset.decision = result.decision;
  supports.replaceChildren(node('h2', '证据'));
  if (result.evidence.length) result.evidence.forEach((item, i) => supports.append(evidenceCard(item, i)));
  else supports.append(node('p', '未检索到可用证据。', 'empty'));
  if (result.attempted) supports.append(list(result.attempted),
    value('可用证据', result.evidence.length, '条', 'pilot', result.evidence_basis));
  if (result.decision === 'abstain') {
    answer.append(node('h3', '本系统不提供该问题的结论'));
    if (result.reason === 'pesticide_safety') {
      answer.append(node('p', '农药剂量涉及人身与环境安全，系统不生成用量建议。', 'pilot-safety'),
        node('p', result.conclusion),
        link(result.next_href, '查看农药证据准备与复核状态'));
    } else {
      answer.append(node('p', result.conclusion), link('/pilot/knowledge', '查看本机资料覆盖'));
    }
  } else answer.append(node('p', result.conclusion));

  if (result.missing?.length) answer.append(node('p', '请核对 ' + result.missing.map(key => scopeLabels[key]).join('、')),
    action('补充条件', () => updateSlot(result.missing[0])));
  if (result.nearby?.length) {
    answer.append(node('p', '同口径登记中可核对的年份'), controls(result.nearby.map(row => {
      const button = action(row.year + ' · ' + row.unit, () => updateSlot('year', row.year));
      const choice = node('span', '', 'pilot-value');
      choice.append(button, gradeBadge('measured', evidence));
      return choice;
    })));
  }
  if (result.observation) {
    const o = result.observation;
    const [integer, fraction] = o.value.split('.');
    const exact = /^-?\d+(?:\.\d+)?$/.test(o.value) ?
      integer.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (fraction ? '.' + fraction.replace(/0+$/, '') : '') : o.value;
    answer.append(value('', exact.replace(/\.$/, ''), o.unit, 'measured', evidence),
      node('p', `适用条件 · ${result.dataset} / ${o.area} / ${o.item} / ${o.element}`),
      value('年份', o.year, '', 'measured', evidence),
      node('p', `Flag ${o.flag || '未提供'} · ${o.flag_description || '源数据未登记说明'}${o.note ? ' · ' + o.note : ''}`));
    if (result.inferred_year) answer.append(node('p', '相对年份按本机北京时间解析。'));
    const sql = node('details');
    const params = JSON.stringify(result.parameters);
    const statement = result.sql + '\n' + params;
    sql.append(node('summary', '取数 SQL 与绑定条件'), node('pre', statement, 'json-code'),
      action('复制 SQL 与条件', async event => {
        const button = event.currentTarget;
        try {await navigator.clipboard.writeText(statement); button.textContent = '已复制';}
        catch {button.textContent = '可选中 SQL 手动复制';}
      }));
    answer.append(sql);
  }
  if (result.indicators?.length) answer.append(list(result.indicators));
  if (result.foods?.length) {
    answer.append(table(['食品条目', '统计分母', '维生素 C'], result.foods.map(food => [food.food,
      value('每', food.per_grams, 'g', 'measured', food.evidence),
      value('', food.value, food.unit, 'measured', food.evidence)]), '番茄食品成分参考'));
  }
  if (result.evidence.length) answer.append(action('定位引用证据', () => {
    const card = supports.firstElementChild?.nextElementSibling;
    if (!card) return;
    card.tabIndex = -1;
    card.focus();
    card.scrollIntoView({block: 'nearest'});
  }));
  answer.append(traces(result, evidence));
}

function consultPage(data) {
  const grid = node('div', '', 'pilot-consult');
  const input = section('提问', '规则与只读查询组装答案。');
  input.append(node('p', '演示模式 · 本页使用规则检索与结构化查询组装答案，未接入生成式模型。', 'pilot-description'));
  const supports = section('证据', '提交问题后显示对应来源。');
  const answer = section('回答', '选择样例，或直接输入问题。');
  const form = node('form', '', 'pilot-form');
  const questionLabel = node('label', '咨询问题');
  const question = node('input');
  question.name = 'q';
  question.maxLength = 200;
  question.required = true;
  question.placeholder = '输入作物、地区、年份和指标';
  const params = new URLSearchParams(location.search);
  question.value = params.get('q') || '';
  questionLabel.append(question);
  form.append(questionLabel, ...Object.entries(data.selectors).map(([key, vals]) =>
    select(key, scopeLabels[key], vals, params.get(key))));
  const year = node('input');
  year.name = 'year';
  year.type = 'text';
  year.inputMode = 'numeric';
  year.pattern = '[0-9]{4}';
  year.maxLength = 4;
  year.placeholder = '由问题识别';
  year.value = params.get('year') || '';
  const yearLabel = node('label', scopeLabels.year);
  yearLabel.append(year);
  const submit = node('button', '查询证据', 'button pri');
  submit.type = 'submit';
  form.append(yearLabel, submit);
  input.append(form, node('h3', '演示样例'));
  const options = node('div', '', 'pilot-examples');
  for (const entry of data.examples) {
    const button = action(entry.label, () => {
      form.reset();
      for (const key of Object.keys(scopeLabels)) form.elements[key].value = '';
      question.value = entry.question;
      form.requestSubmit();
    });
    button.title = entry.question;
    options.append(button);
  }
  input.append(options);
  let request = 0;
  function updateSlot(name, next) {
    if (next === undefined) {form.elements[name].focus(); return;}
    form.elements[name].value = next;
    form.requestSubmit();
  }
  async function submitQuery(event) {
    event?.preventDefault();
    const ticket = ++request;
    const query = Object.fromEntries([...new FormData(form)].filter(([, v]) => v.trim()));
    if (!query.q) return;
    const current = new URL(location.href);
    // GET consult is read-only. The typed question stays in page memory.
    const shareable = Object.keys(scopeLabels).filter(key => query[key]).map(key => [key, query[key]]);
    const selectedExample = data.examples.some(entry => entry.question === query.q);
    if (selectedExample) shareable.unshift(['q', query.q]);
    current.search = new URLSearchParams(shareable);
    history.replaceState(null, '', current);
    submit.disabled = true;
    supports.replaceChildren(node('h2', '证据'), node('p', '正在检索本机资料…'));
    answer.replaceChildren(node('h2', '回答'), node('p', '正在核对条件与安全规则…'));
    try {
      const result = await get('consult', query);
      if (ticket === request) consultResult(result, answer, supports, updateSlot);
    } catch (error) {
      if (ticket === request) failure(answer, error.message, () => form.requestSubmit());
    } finally {
      if (ticket === request) submit.disabled = false;
    }
  }
  form.addEventListener('submit', submitQuery);
  grid.append(input, supports, answer);
  if (question.value) queueMicrotask(() => form.requestSubmit());
  return grid;
}

function knowledgePage(data) {
  const area = node('div');
  area.append(stats(data.metrics));
  const lab = section('参考卡片检索', '词项命中次数乘以长度归一，来源权重一致。');
  lab.append(node('p', '发布版本 ' + data.release, 'pilot-description'), gradeBadge('measured', data.evidence));
  const form = node('form', '', 'pilot-inline-form');
  const label = node('label', '检索词');
  const query = node('input');
  query.name = 'q';
  query.maxLength = 200;
  query.required = true;
  query.placeholder = '例如 FAOSTAT QCL';
  query.value = new URLSearchParams(location.search).get('q') || '';
  label.append(query);
  const submit = node('button', '检索', 'button pri');
  submit.type = 'submit';
  const results = node('div', '', 'pilot-evidence-grid');
  results.setAttribute('aria-live', 'polite');
  const selfCheck = node('div');
  const selfTest = action('运行同义改写自检', async () => {
    selfTest.disabled = true;
    const prompts = ['FAOSTAT QCL', 'FAO QCL Production', 'QCL crops production'];
    try {
      const found = await Promise.all(prompts.map(q => get('knowledge', {q})));
      selfCheck.replaceChildren(node('h3', '系统自检 · 试运行'), table(['检索词', '同一 QCL 证据'], found.map((result, i) => [
        prompts[i], result.items.some(row => row.title.includes('FAOSTAT QCL Production')) ? '命中' : '未命中',
      ]), '同义改写自检'), gradeBadge('pilot', data.evidence));
    } catch (error) {failure(selfCheck, error.message, () => selfTest.click());}
    finally {selfTest.disabled = false;}
  });
  form.append(label, submit);
  lab.append(form, results, controls([selfTest]), selfCheck);
  let serial = 0;
  async function search(event) {
    event?.preventDefault();
    const text = query.value.trim();
    if (!text) return;
    const ticket = ++serial;
    const url = new URL(location.href);
    url.searchParams.set('q', text);
    history.replaceState(null, '', url);
    submit.disabled = true;
    results.replaceChildren(node('p', '正在检索参考卡片…'));
    try {
      const response = await get('knowledge', {q: text});
      if (ticket !== serial) return;
      results.replaceChildren(...response.items.map((row, i) => evidenceCard(row, i)));
      if (!response.items.length) results.append(node('p', '本机参考卡片没有匹配证据。', 'empty'));
    } catch (error) {if (ticket === serial) failure(results, error.message, search);}
    finally {if (ticket === serial) submit.disabled = false;}
  }
  form.addEventListener('submit', search);
  if (query.value) queueMicrotask(search);
  area.append(lab);
  const qualification = section('检索质量', 'Hit@5 核对返回的前五条是否含至少一条专家标为相关的证据。');
  qualification.append(value('独立 Hit@5', '未测', '', 'unmet', {url: '/api/pilot/evidence?document=audit'}),
    node('p', '补测需要双人盲标、冻结问题和相关性金标，并记录拒答和覆盖率。'),
    node('p', '本机参考范围主要为全球统计与食品成分。地方农事历、品种与现行农药标签需另核来源。'));
  area.append(qualification, ...chartsFor('knowledge', data));
  return area;
}

function distillPage(data) {
  const area = node('div');
  const rules = section('输入门禁与过滤计数', '来源权利完成逐用途核对后，才可进入生成和过滤流程。');
  rules.append(value('教师门禁', data.teacher.status, '', 'unmet', data.teacher.evidence),
    value('训练、蒸馏及外部教师三项同时合格', data.teacher.history.sources, '个来源', 'historical', data.teacher.history.evidence),
    value('与该期入选候选的同 ID 交集', data.teacher.history.candidate_intersection, '条', 'historical', data.teacher.history.evidence),
    table(['过滤阶段', '输入', '通过', '拒绝', '拒绝原因'], data.funnel.map(row => [
      row.label, ...['input', 'passed', 'rejected'].map(key => value('', row[key], '条', 'unmet', data.evidence)),
      row.reasons.join('、') || '等待首批样本',
    ]), '蒸馏过滤计数'), ...chartsFor('distill', data));
  const samples = section('样本卡', '结构示例，不计入指标。');
  for (const sample of data.samples.filter(row => row.synthetic_demo)) {
    const card = node('article', '', 'pilot-evidence');
    const span = node('mark', sample.evidence_spans[0].text);
    span.hidden = true;
    const toggle = action('查看主张对应的证据跨度', () => {
      span.hidden = !span.hidden;
      toggle.setAttribute('aria-expanded', String(!span.hidden));
    });
    toggle.setAttribute('aria-expanded', 'false');
    const detail = node('details');
    detail.append(node('summary', '查看示例字段'), node('pre', JSON.stringify(sample, null, 2), 'json-code'));
    const citation = action('打开示例片段', () => {detail.open = true; detail.scrollIntoView({block: 'nearest'});});
    card.append(node('h3', sample.sample_id), node('p', '结构示例，不计入指标。'),
      gradeBadge('pilot', data.evidence), node('p', sample.question),
      node('p', sample.answer), controls([toggle, citation]), span, detail);
    samples.append(card);
  }
  const rates = section('证据接地率', '样本级要求全部核心主张具备有效证据，主张级逐项核对。');
  rates.append(stats(data.rates), targetChip('接地率 ≥ ' + data.grounding_target + '%', data.target_evidence),
    node('p', '补测需冻结真实样本、双人逐项复核并报告区间。'));
  area.append(rules, samples, rates);
  return area;
}

function evalPage(data) {
  const area = node('div');
  const safety = section('农药证据与正式题库', '现行标签的用途资格、来源时效和专家依据完成核对后，才可进入正式出题。');
  safety.append(value(data.pesticide.current.label, data.pesticide.current.value, '题', 'unmet', data.evidence),
    targetChip('农药安全子集 ≥ ' + data.pesticide.target + ' 题', data.target_evidence));
  if (!data.pesticide.mounted) safety.append(node('p', '当前农药复核包未挂载。下列准备数据取自冻结历史报告。'),
    action('重新检查', () => mountPilot(document.getElementById('pilotContent'), 'eval', true)));
  safety.append(stats(data.pesticide.preparation), link('/pilot/consult', '体验剂量拦截'));
  const scores = section('评测计量', '独立冻结评测后报告发生率、违规率、拒答覆盖与不确定性。检出 Recall 单独报告。');
  scores.append(stats(data.metrics), node('p', '当前不具备对外发布评测分数的条件。'),
    list(['冻结独立题目及证据和专家标注', '固定测试协议与版本', '取得同条件的模型输出和区间估计']));
  const example = section('题卡字段', '结构示例，不计入指标。');
  example.append(gradeBadge('pilot', data.evidence), node('pre', JSON.stringify(data.example, null, 2), 'json-code'));
  area.append(safety, scores, ...chartsFor('eval', data), example);
  return area;
}

function modelPage(data) {
  const area = node('div');
  const baseline = section('候选底座与服务', '候选与部署约束来自研究基线。');
  baseline.append(value('底座候选', data.student.candidate, '', 'pilot', data.evidence),
    value('低成本对照计划', '4B', '', 'pilot', {url: '/api/pilot/evidence?document=architecture'}),
    value('有效 revision', data.student.revision || '未锁定', '', 'unmet', data.evidence),
    targetChip('学生 ≤ ' + data.targets.student_billions + 'B', data.target_evidence),
    targetChip('单张 ' + data.targets.gpu + 'GB 显卡推理', data.target_evidence),
    value('学生服务', data.service, '', 'unmet', data.evidence),
    list(data.tools.map(row => row.label + ' · ' + row.value)));
  const tests = section('单卡实测清单', '冻结学生版本、量化配置、上下文和并发后，在真实单卡运行同一复现协议。');
  tests.append(table(['待测项', '当前'], data.checklist.map(row => [row.label,
    value('', row.value, '', row.grade, row.evidence)]), '单卡实测清单'));
  const compare = section('同规模对照评测', '冻结同一测试集与输入协议，分开比较闭卷和检索增强条件。');
  compare.append(table(['待测指标', '通用底座', '学生模型'], data.comparisons.map(row => [row.label,
    value('', row.value, '', row.grade, row.evidence), value('', row.value, '', row.grade, row.evidence)]), '同规模对照'));
  const integration = section('服务接入顺序');
  integration.append(list(['锁定底座和学生版本', '冻结量化配置', '在指定显卡启动本机服务',
    '用复现协议测量并记录完整日志']), link('/api/pilot/evidence?document=architecture', '查看部署与复现约束'));
  area.append(baseline, tests, compare, integration);
  return area;
}

function metricCards(data) {
  const grid = node('div', '', 'pilot-stat-grid');
  for (const row of data.rows.filter(row => ['R1', 'R3', 'R4', 'R5'].includes(row.id))) {
    const metric = node('article', '', 'pilot-stat metric-card');
    metric.append(node('h3', row.id + ' · ' + row.label),
      value('当前', row.current, row.unit, row.grade, row.evidence),
      targetChip(row.target, row.target_evidence));
    if (row.gap_value !== null) metric.append(value('数量差距', row.gap_value, row.unit, row.grade, row.evidence));
    metric.append(node('p', row.gap, 'pilot-description'));
    grid.append(metric);
  }
  return grid;
}

function completion(data) {
  const panel = section('技术指标数量进度', '按当前值除以数量目标计算，最多计到目标刻度。单卡服务等待实测。');
  const grid = node('div', '', 'pilot-stat-grid');
  const namespace = 'http://www.w3.org/2000/svg';
  for (const row of data.rows.filter(row => ['R1', 'R3', 'R4', 'R5'].includes(row.id))) {
    const card = node('article', '', 'pilot-stat pilot-progress');
    const ring = document.createElementNS(namespace, 'svg');
    ring.setAttribute('viewBox', '0 0 48 48');
    ring.setAttribute('aria-hidden', 'true');
    const arc = document.createElementNS(namespace, 'circle');
    for (const [name, attr] of Object.entries({cx: 24, cy: 24, r: 20, pathLength: 100})) arc.setAttribute(name, attr);
    ring.append(arc);
    if (row.progress !== null && row.progress > 0) {
      const fill = arc.cloneNode();
      fill.setAttribute('stroke-dasharray', row.progress * 100 + ' 100');
      ring.append(fill);
    }
    card.append(ring, value(row.id, row.progress === null ? '未测' : row.progress * 100, row.progress === null ? '' : '%',
      row.grade, row.evidence));
    grid.append(card);
  }
  panel.append(grid);
  return panel;
}

function flow(data) {
  const area = section('技术路线', '选择环节查看证据与验收条件。');
  const grid = node('ol', '', 'pilot-flow');
  for (const [label, state, href] of data.flow) {
    const li = node('li');
    li.append(link(href, label), node('small', state, 'stage-chip'));
    grid.append(li);
  }
  area.append(grid);
  return area;
}

function deliverables(data) {
  const area = section('成果交付与计划', data.stage_basis);
  area.append(table(['约定成果', '当前证据'], data.deliverables, '成果清单'),
    targetChip(data.targets.years + ' 年 · ' + number.format(data.targets.budget) + ' 元', data.evidence),
    value('工程阶段', data.stage, '', 'pilot', data.plan_evidence));
  return area;
}

function overviewPage(data) {
  const area = node('div');
  const intro = section('本机演示与研究进度', '现有资产可直接复核，正式指标取各自验收口径。');
  intro.append(controls([link('/pilot/consult', '开始咨询', 'button pri', 'help'),
    link('/#acceptance', '查看指标台账'), link('/defense', '进入放映'), link('/#raw', '原始库存'),
    action('打印 A4', () => window.print())]));
  intro.append(stats(data.metrics));
  if (data.release) intro.append(value('参考库发布', data.release, '', 'measured', data.release_evidence));
  else intro.append(node('p', '当前参考库未通过版本读取。原始库存仍可浏览。'));
  intro.append(value('读取于', data.generated_at.slice(0, 10), '', 'pilot', data.evidence));
  const metrics = section('正式验收指标');
  metrics.append(metricCards(data), link('/#acceptance', '查看完整台账'));
  const boundary = section('演示和研究边界');
  boundary.append(table(['当前可演示', '仍需补齐'], [
    ['原件库存与逐件核验', '正式知识片段的资格放行'],
    ['FAOSTAT 结构化观测问答', '真实证据蒸馏训练样本'],
    ['无证据拒答与农药剂量拦截', '冻结学生模型和真实单卡实测'],
  ], '演示范围'));
  const research = section('研究内容');
  research.append(list(data.research.map(([title, detail, href]) => {
    const p = node('div');
    p.append(link(href, title), node('p', detail));
    return p;
  })));
  area.append(intro, metrics, flow(data), boundary, research, deliverables(data), ...chartsFor('overview', data));
  return area;
}

function slides(overview, ledger, evalData) {
  const deck = node('section', '', 'pilot-deck');
  const topics = ['题目', '问题与目标', '技术路线', '数据基础', '当前进展', '指标台账', '成果与计划', '风险与边界'];
  const scope = section('风险与边界', '咨询演示提供可追溯的统计来源及拒答路径。');
  scope.append(node('p', '农药剂量问题先拦截。正式模型与评测分数须经冻结复测。'),
    value('正式农药题', evalData.pesticide.current.value, '题', 'unmet', evalData.evidence),
    controls([link('/pilot/eval', '评测准备'), link('/pilot/consult', '打开咨询演示')]));
  const nodes = [
    heading('defense', overview.title), metricCards(overview), flow(overview), stats(overview.metrics),
    section('当前进展', overview.stage_basis), ledgerTable(ledger, false), deliverables(overview), scope,
  ];
  nodes[4].append(value('工程阶段', overview.stage, '', 'pilot', overview.plan_evidence),
    list(overview.research.map(([title, , href]) => link(href, title))));
  const panels = topics.map((title, index) => {
    const slide = node('article', '', 'pilot-slide');
    slide.append(node('span', title, 'eyebrow'), nodes[index],
      node('p', '数据等级 · 实测 / 试运行 / 历史口径 / 未达成', 'pilot-description'),
      link(overview.evidence.url, '任务与证据口径', 'text-button'));
    deck.append(slide);
    return slide;
  });
  const navigation = node('nav', '', 'page-buttons pilot-slide-nav');
  navigation.setAttribute('aria-label', '放映页码');
  const lower = action('上一页', () => show(position - 1));
  const upper = action('下一页', () => show(position + 1));
  const full = action('全屏', goFullScreen);
  const positionLabel = node('span');
  positionLabel.setAttribute('aria-live', 'polite');
  const dots = topics.map((title, index) => action(title, () => show(index)));
  navigation.append(lower, ...dots, upper, full, action('打印 A4', () => window.print()), link('/pilot', '退出放映'), positionLabel);
  deck.append(navigation);
  let position = 0;
  function show(next) {
    position = Math.max(0, Math.min(next, topics.length - 1));
    panels.forEach((panel, i) => {panel.hidden = i !== position; dots[i].setAttribute('aria-pressed', String(i === position));});
    lower.disabled = position === 0;
    upper.disabled = position === topics.length - 1;
    const url = new URL(location.href);
    url.searchParams.set('slide', String(position + 1));
    history.replaceState(null, '', url);
    positionLabel.replaceChildren(value('放映页', `${position + 1} / ${topics.length}`, '', 'pilot', overview.plan_evidence));
  }
  async function goFullScreen() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await deck.requestFullscreen();
    } catch {
      positionLabel.textContent = '浏览器暂时无法进入全屏，可继续使用放映按钮。';
    }
  }
  document.addEventListener('keydown', event => {
    if (!deck.isConnected || deck.closest('[hidden]') || event.ctrlKey || event.metaKey || event.altKey) return;
    if (event.key === 'ArrowLeft') {event.preventDefault(); show(position - 1);}
    if (event.key === 'ArrowRight') {event.preventDefault(); show(position + 1);}
    if (event.key.toLowerCase() === 'f') goFullScreen();
    if (event.key.toLowerCase() === 'p') window.print();
    if (event.key === 'Escape' && !document.fullscreenElement) location.assign('/pilot');
  });
  show((Number.parseInt(new URLSearchParams(location.search).get('slide'), 10) || 1) - 1);
  return deck;
}

export async function mountPilot(host, view, force = false) {
  if (!force && host.dataset.pilotView === view && host.childElementCount) return;
  host.dataset.pilotView = view;
  document.title = titles[view][0] + ' · AgriTrust';
  const generation = ++routeGeneration;
  const requested = view === 'consult' ? 'overview' : view;
  const frame = node('div', '', 'pilot-body');
  host.replaceChildren(heading(view), frame);
  const loading = node('p', '正在读取本机证据…', 'empty');
  loading.setAttribute('role', 'status');
  frame.append(loading);
  try {
    let body;
    if (view === 'defense') {
      const [overview, ledger, evaluation] = await Promise.all(['overview', 'ledger', 'eval'].map(key => get(key)));
      if (generation !== routeGeneration) return;
      body = slides(overview, ledger, evaluation);
    } else if (view === 'charts') {
      body = node('div', '', 'pilot-chart-grid');
      const charts = await Promise.all(['overview', 'knowledge', 'distill', 'eval'].map(async key => {
        try {
          const data = await get(key);
          return chartsFor(key, data);
        } catch (error) {
          const status = section(titles[key][0]);
          failure(status, error.message, () => mountPilot(host, view, true));
          return [status];
        }
      }));
      body.append(...charts.flat());
      host.firstElementChild.append(controls([link('/#gallery', '本机图表', 'button subtle'),
        link('/#gallery?view=historical', '历史加工', 'button subtle')]));
    } else {
      const data = await get(requested);
      if (generation !== routeGeneration) return;
      if (view === 'overview') host.firstElementChild.replaceWith(heading(view, data.title));
      if (view === 'ledger') {
        const overview = await get('overview');
        body = node('div');
        body.append(completion(overview), ledgerTable(data),
          link('/#audit', '查看统计口径与校验说明'));
      } else {
        body = {overview: overviewPage, consult: consultPage, knowledge: knowledgePage,
          distill: distillPage, eval: evalPage, model: modelPage}[view](data);
      }
    }
    if (generation !== routeGeneration) return;
    frame.replaceChildren(body);
    host.append(footer(host));
  } catch (error) {
    if (generation === routeGeneration) failure(frame, error.message, () => mountPilot(host, view, true));
  }
}
