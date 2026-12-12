const svgNS = 'http://www.w3.org/2000/svg';
export const node = (tag, text = '', className = '') => {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
};
export function icon(name, className = '') {
  const svg = document.createElementNS(svgNS, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'icon ' + className);
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const use = document.createElementNS(svgNS, 'use');
  use.setAttribute('href', '/icon-sprite.svg#' + name);
  svg.append(use);
  return svg;
}
export function link(href, label, className = 'button subtle', symbol) {
  const anchor = node('a', label, className);
  anchor.href = href;
  if (symbol) anchor.prepend(icon(symbol));
  return anchor;
}

const groups = [
  ['overview', '课题试运营', [
    ['/pilot', '课题驾驶舱', 'overview'], ['/pilot/consult', '咨询演示台', 'help'],
    ['/pilot/knowledge', '知识库与检索', 'search'], ['/pilot/distill', '证据蒸馏', 'filter'],
    ['/pilot/eval', '幻觉与安全评测', 'acceptance'], ['/pilot/model', '小模型与服务', 'code'],
  ]],
  ['catalog', '数据资产', [
    ['/#raw', '原始文件与快照', 'raw', 'browse'], ['/#media', '影像资料', 'image', 'media'],
    ['/#knowledge', '当前统一语料', 'knowledge'], ['/#wiki', '维基百科正文', 'wiki'],
    ['/library', '可用资料库', 'catalog'],
  ]],
  ['workbench', '加工与质量', [
    ['/#workbench', '研究与加工', 'workbench'], ['/#sources', '来源与画像', 'sources'],
    ['/#quality', '质量与用途', 'quality'], ['/data-foundation', '逐用途交付', 'catalog'],
    ['/expert-review', '专家送审', 'audit'],
  ]],
  ['bar', '图表与验收', [
    ['/#gallery', '全部图表', 'gallery'], ['/#storage', '存储与运行', 'storage'],
    ['/#acceptance', '指标台账', 'acceptance'],
  ]],
  ['download', '下载与运维', [
    ['/download', '数据下载', 'download'], ['/#acquisition', '获取进度', 'acquisition'],
  ]],
  ['help', '汇报与帮助', [
    ['/defense', '汇报放映', 'defense'], ['/#audit', '口径说明', 'audit', 'audit'],
    ['/#help', '使用帮助', 'help'],
  ]],
];
const toolLabels = {
  '/raw': ['原始数据观测台', '数据资产'], '/qualification': ['用途资格审核', '加工与质量'],
  '/quality-data': ['原文资格加工', '加工与质量'], '/r1-qualification': ['R1 资格证据', '加工与质量'],
  '/training-data': ['证据问答训练', '加工与质量'], '/text-training': ['正文训练数据', '加工与质量'],
};

export function setupNavigation(nav, close) {
  const add = ([href, label, symbol, key], group = '') => {
    const anchor = link(href, label, 'nav-link', symbol);
    anchor.dataset.route = key || (href.startsWith('/#') ? href.slice(2) : href);
    anchor.dataset.group = group;
    anchor.addEventListener('click', close);
    return anchor;
  };
  nav.replaceChildren(add(['/#overview', '数据总览', 'overview']));
  for (const [symbol, label, entries] of groups) {
    const group = node('details', '', 'nav-group');
    const heading = node('summary', label, 'nav-link');
    heading.prepend(icon(symbol));
    heading.append(icon('expand', 'nav-disclosure'));
    const children = node('div', '', 'nav-children');
    children.append(...entries.map(entry => add(entry, label)));
    group.append(heading, children);
    nav.append(group);
    const key = 'agritrust-nav-' + symbol;
    try { group.open = localStorage.getItem(key) === 'open'; } catch {}
    group.addEventListener('toggle', () => {
      try { localStorage.setItem(key, group.open ? 'open' : 'closed'); } catch {}
    });
  }
}

export function markNavigation(nav, route, crumb, fallback = '') {
  let label = fallback;
  let group = '';
  for (const anchor of nav.querySelectorAll('a')) {
    const active = [route, '/' + route].includes(anchor.dataset.route);
    anchor.classList.toggle('active', active);
    if (active) {
      anchor.setAttribute('aria-current', 'page');
      const parent = anchor.closest('details');
      if (parent) parent.open = true;
      label = anchor.textContent;
      group = anchor.dataset.group;
    } else anchor.removeAttribute('aria-current');
  }
  const tool = toolLabels[route];
  if (tool) [label, group] = tool;
  crumb.textContent = [group, label].filter(Boolean).join(' / ');
}

export function decorateIcons(root) {
  for (const element of root.querySelectorAll('[data-icon]')) {
    element.replaceChildren(icon(element.dataset.icon));
    if (element.matches('button')) element.title = element.getAttribute('aria-label') || element.title;
  }
}

export function bindDrawer(sidebar, toggle, backdrop, workspace) {
  function set(open, returnFocus = false) {
    sidebar.classList.toggle('open', open);
    backdrop.hidden = !open;
    workspace.inert = open;
    sidebar.inert = media.matches && !open;
    toggle.setAttribute('aria-expanded', String(open));
    if (open) (sidebar.querySelector('[aria-current="page"]') || sidebar.querySelector('a'))?.focus();
    if (returnFocus) toggle.focus();
  }
  const media = matchMedia('(max-width: 820px)');
  set(false);
  toggle.addEventListener('click', () => set(true));
  backdrop.addEventListener('click', () => set(false, true));
  media.addEventListener('change', () => set(false));
  document.addEventListener('keydown', event => {
    if (!sidebar.classList.contains('open')) return;
    if (event.key === 'Escape') set(false, true);
    if (event.key === 'Tab') {
      const targets = [...sidebar.querySelectorAll('a, summary')].filter(el => el.getClientRects().length);
      const first = targets.at(0), last = targets.at(-1);
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
    }
  });
  return set;
}

export function readableError(status) {
  if (status === 503) return '本机数据当前不可用。请核对版本或稍后重试。';
  if ([401, 403].includes(status)) return '当前范围没有查看权限。请检查来源与用途登记。';
  if (status === 404) return '未找到该页面或数据版本。请从当前列表重新打开。';
  if (status === 400) return '请求无法完成。请核对筛选条件或刷新当前列表。';
  return '读取失败。请确认本机服务正在运行，再重试。';
}

export async function read(path, params = {}) {
  const query = new URLSearchParams(params);
  const request = path + (query.size ? '?' + query : '');
  try {
    const res = await fetch(request, {signal: AbortSignal.timeout(15000)});
    if (!res.ok) throw Object.assign(new Error(readableError(res.status)), {
      status: res.status, code: 'HTTP_' + res.status, retryable: res.status >= 500, action: '核对本机版本后刷新'
    });
    return await res.json();
  } catch (error) {
    if (error.status) throw error;
    const timeout = error.name === 'TimeoutError';
    throw Object.assign(new Error(timeout ? '本机读取超时，请稍后重试。' : '本机数据读取失败，请检查服务或网络。'), {
      code: timeout ? 'TIMEOUT' : 'READ_FAILED', retryable: true, action: '检查本机服务后重试'
    });
  }
}

export function wrapTable(table) {
  if (table.parentElement?.matches('.table-wrap,.chart-data-preview')) return;
  const box = node('div', '', 'table-wrap');
  box.tabIndex = 0;
  box.setAttribute('role', 'region');
  box.setAttribute('aria-label', '数据表格，可横向滚动');
  table.before(box);
  box.append(table);
}

export function gateRelease(selectors, ready, message = '') {
  for (const control of document.querySelectorAll(selectors)) {
    control.disabled = !ready;
    if (ready) control.removeAttribute('aria-describedby');
    else control.setAttribute('aria-describedby', 'releaseUnavailable');
  }
  let state = document.getElementById('releaseUnavailable');
  if (!state) {
    state = node('div', '', 'release-state');
    state.id = 'releaseUnavailable';
    state.setAttribute('role', 'status');
    const anchor = document.querySelector('main .page-heading, main .intro, main h1');
    if (anchor) anchor.after(state); else document.querySelector("main")?.prepend(state);
  }
  state.hidden = ready;
  if (!ready) {
    const check = node('button', '重新检查', 'button subtle');
    check.type = 'button';
    check.addEventListener('click', () => location.reload());
    state.replaceChildren(icon('warning'), node('strong', message || '正在核验本机发布版本。'),
      link('/#help', '查看挂载与发布说明'), check);
  }
}
