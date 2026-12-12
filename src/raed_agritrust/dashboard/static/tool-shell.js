import {bindDrawer, decorateIcons, icon, link, markNavigation, node, read, setupNavigation, wrapTable} from './shell.js';

const main = document.querySelector('main');
const stub = document.querySelector('body > header');
const title = main.querySelector('h1') || stub?.querySelector('h1');
if (title && !main.contains(title)) {
  const heading = node('section', '', 'page-heading');
  const content = node('div');
  content.append(title);
  const intro = stub.querySelector('p:not([id])');
  if (intro) content.append(intro);
  heading.append(content);
  const status = [...stub.children].filter(element => element.id);
  main.prepend(heading, ...status);
}

const path = location.pathname;
if (path !== '/defense' && !document.body.classList.contains('raw-embedded') && !document.body.classList.contains('in-workspace')) {
  stub?.remove();
  const workspace = node('div', '', 'workspace');
  const top = node('header', '', 'topbar');
  const crumb = node('div', '', 'breadcrumb');
  const menu = node('button', '', 'icon-button menu-toggle');
  menu.type = 'button';
  menu.setAttribute('aria-label', '打开导航');
  menu.setAttribute('aria-controls', 'sidebar');
  menu.dataset.icon = 'menu';
  const label = node('strong');
  crumb.append(menu, node('span', 'RAED-AgriTrust-SLM'), label);
  top.append(crumb, node('span', '本机运行', 'connection'));
  main.id ||= 'main';
  main.tabIndex = -1;
  const footer = node('footer', '本机运行 · 用途按发布核验', 'footer');
  footer.append(link('/#audit', '统计口径与校验说明', 'footer-link', 'open'));
  main.append(footer);
  workspace.append(top);
  main.before(workspace);
  workspace.append(main);

  const sidebar = node('aside', '', 'sidebar');
  sidebar.id = 'sidebar';
  const brand = link('/#overview', 'AgriTrust', 'brand');
  const mark = node('span', '', 'brand-mark');
  mark.append(icon('brand'));
  brand.prepend(mark);
  const nav = node('nav');
  nav.setAttribute('aria-label', '数据看板导航');
  sidebar.append(brand, node('div', '农业数据观测台', 'sidebar-label'), nav,
    node('div', '仅在本机运行', 'sidebar-bottom'));
  const backdrop = node('button', '', 'nav-backdrop');
  backdrop.setAttribute('aria-label', '关闭导航');
  backdrop.type = 'button';
  document.body.prepend(link('#' + main.id, '跳到数据内容', 'skip-link'), sidebar, backdrop);
  const setDrawer = bindDrawer(sidebar, menu, backdrop, workspace);
  setupNavigation(nav, () => setDrawer(false));
  markNavigation(nav, path, label, title?.textContent || document.title);
} else {
  const print = document.getElementById('printDefense');
  print?.addEventListener('click', () => window.print());
  const counts = document.getElementById('defenseChartCounts');
  if (counts) import('./charts.mjs').then(async ({buildRawCharts, buildCharts}) => {
    const [live, history] = await Promise.allSettled([read('/api/raw/overview'), read('/api/historical-charts')]);
    const current = live.status === 'fulfilled' ? buildRawCharts(live.value).length + ' 张' : '不可读';
    const archived = history.status === 'fulfilled' ? buildCharts(history.value).length + ' 张 · ' + history.value.run.client_date : '不可读';
    counts.textContent = `实时库存 ${current} / 历史加工 ${archived}`;
  }).catch(() => { counts.textContent = '图表目录暂不可读，可返回图表页检查。'; });
}

function decorate() {
  decorateIcons(document);
  for (const table of document.querySelectorAll('main table')) wrapTable(table);
  for (const button of document.querySelectorAll('button:not([type])'))
    button.type = button.closest('form') ? 'submit' : 'button';
}
decorate();
new MutationObserver(records => {
  if (records.some(record => [...record.addedNodes].some(element => element.nodeType === 1 &&
      (element.matches('table,button') || element.querySelector('table,button'))))) {
    for (const table of document.querySelectorAll('main table')) wrapTable(table);
  }
}).observe(main, {childList: true, subtree: true});
