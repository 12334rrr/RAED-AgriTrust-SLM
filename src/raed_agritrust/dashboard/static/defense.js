const routes = {'/': 'overview', '/defense': 'overview', '/get-data': 'download', '/browse': 'browse', '/research-materials': 'research', '/help': 'help'};
const titles = {overview:'答辩总览', download:'数据下载', browse:'数据浏览', research:'研究资料', help:'使用帮助'};
const oldHashes = new Set(['overview','knowledge','wiki','acquisition','sources','quality','browse','acceptance','storage','gallery','download','explorer','raw','releaseData','readiness','audit','content']);
const route = routes[location.pathname] || 'overview';
if (location.pathname === '/' && oldHashes.has(location.hash.slice(1))) {
  location.replace('/research' + location.search + location.hash);
}

export const $ = (id) => document.getElementById(id);
export const el = (tag, value = '', cls = '') => {
  const node = document.createElement(tag);
  node.textContent = value;
  if (cls) node.className = cls;
  return node;
};
export const link = (title, href, cls = '') => {
  const node = el('a', title, cls);
  node.href = href;
  return node;
};
export const button = (title, action, cls = 'secondary') => {
  const node = el('button', title, cls);
  node.type = 'button';
  node.addEventListener('click', action);
  return node;
};
export const formatNumber = (n) => (n || 0).toLocaleString('zh-CN');
export function bytes(n, exact = false) {
  if (!Number.isFinite(n)) return '未知';
  const units = ['B','KiB','MiB','GiB','TiB'];
  let value = n, i = 0;
  while (value >= 1024 && i < units.length - 1) { value /= 1024; i++; }
  const readable = value.toLocaleString('zh-CN', {maximumFractionDigits:2}) + ' ' + units[i];
  return exact && i ? readable + '（' + formatNumber(n) + ' 字节）' : readable;
}
export function time(value) {
  return value ? new Intl.DateTimeFormat('zh-CN', {dateStyle:'medium', timeStyle:'short', timeZone:'Asia/Shanghai'}).format(new Date(value)) : '—';
}
export async function api(action, {params, body} = {}) {
  const query = params ? '?' + new URLSearchParams(params) : '';
  let response;
  try {
    response = await fetch('/api/defense/' + action + query,
      body ? {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)} : {});
  } catch {
    throw new Error('无法连接本机服务。请检查看板是否正在运行。');
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || '暂时无法处理，请重试。');
  return data;
}
export function facts(pairs) {
  const list = el('dl', '', 'facts');
  for (const [label, value] of pairs) {
    if (value === '' || value === undefined) continue;
    const row = el('div');
    const text = el('dd');
    text.append(value);
    row.append(el('dt', label), text);
    list.append(row);
  }
  return list;
}
export const stateLabels = {verified:'已校验',historical:'历史登记',unverified:'等待校验',changed:'校验需重做'};
export const jobStates = {queued:'排队中',starting:'正在准备',running:'下载中',validating:'正在校验与登记',cancelling:'正在取消',
  completed:'已完成',partial:'部分成功',failed:'失败',cancelled:'已取消',interrupted:'服务重启后已中断',
  permission_denied:'访问受限',version_unavailable:'版本或校验异常'};

const guideSteps = [
  ['了解项目', '查看研究问题、技术路线和本机库存。', '/defense'],
  ['选来源', '选用推荐小样本，或从目录选择来源。', '/get-data'],
  ['设置数量', '核对每个来源的数量，计算预计下载量和磁盘占用。', '/get-data'],
  ['下载与校验', '提交任务后，在下载记录中查看进度。', '/get-data#tasks'],
  ['查看数据', '点击任务的结果入口，查看原件详情与可用操作。', '/browse'],
];
let step = Number(sessionStorage.getItem('agritrust-guide') ?? -1);
function guide() {
  $('guide').hidden = !guideSteps[step];
  if ($('guide').hidden) return;
  const [title, instruction] = guideSteps[step];
  $('guide-label').textContent = (step + 1) + ' / ' + guideSteps.length + ' · ' + title;
  $('guide-text').textContent = instruction;
  $('guide-next').textContent = step === guideSteps.length - 1 ? '完成引导' : '下一步';
}
export function setGuide(next, onlyForward = false) {
  if (onlyForward && (step < 0 || next <= step)) return;
  step = next;
  sessionStorage.setItem('agritrust-guide', String(step));
  guide();
}
$('guide-next').addEventListener('click', () => {
  if (step === guideSteps.length - 1) { setGuide(-1); return; }
  setGuide(step + 1);
  const url = new URL(guideSteps[step][2], location.origin);
  if (url.pathname !== location.pathname || url.hash) location.href = url;
  else if (step === 2) $('amount')?.focus();
});
$('guide-dismiss').addEventListener('click', () => {
  setGuide(-1);
  ($(route).querySelector('h1')).focus();
});
document.querySelectorAll('[data-guide]').forEach(control => control.addEventListener('click', () => {
  setGuide(0);
  if (route !== 'overview') location.href = '/defense';
  else $('guide-next').focus();
}));
$('menu').addEventListener('click', () => $('navigation').showModal());
$('navigation').querySelector('.mobile-nav').addEventListener('click', (event) => {
  if (event.target.closest('a')) $('navigation').close();
});
document.querySelectorAll('header a, nav a').forEach((item) => {
  if (routes[item.getAttribute('href')] === route && !item.classList.contains('brand')) item.setAttribute('aria-current', 'page');
});
Object.keys(titles).forEach((id) => { $(id).hidden = id !== route; });
$(route).querySelector('h1').tabIndex = -1;
document.title = titles[route] + ' · AgriTrust';
guide();

function chart(host, rows, navigate) {
  const max = Math.max(...rows.map((x) => x.count));
  host.replaceChildren(...rows.slice(0, 7).map((item) => {
    const row = el('div', '', 'chart-row');
    const meter = el('meter');
    meter.value = item.count;
    meter.max = max;
    meter.setAttribute('aria-label', item.name + ' ' + item.count + ' 个文件');
    row.append(link(item.name, navigate(item.key)), el('span', formatNumber(item.count) + ' 个'), meter);
    return row;
  }));
}
async function overview() {
  try {
    const data = await api('overview');
    const count = Object.keys(data.groups).length;
    $('stock-stamp').textContent = (data.verified ? '按本机登记和文件状态汇总' : '当前没有已校验原件。可从推荐样本开始。') + ' · 北京时间 ' + time(data.at);
    $('metrics').replaceChildren(...[
      [formatNumber(data.verified) + ' 个', '已校验原件'], [bytes(data.bytes), '原件体积'],
      [formatNumber(count) + ' 类', '已有来源'], [formatNumber(data.records) + ' 条', '可浏览 PMC 元数据']].map(([value, label]) => {
        const tile = el('div', '', 'metric');
        tile.append(el('b', value), label === '已校验原件' ? link(label, '/browse?state=verified') : el('span', label));
        return tile;
      }));
    $('chart-box').hidden = data.verified < 2;
    if (data.verified >= 2) {
      chart($('sources-chart'), Object.entries(data.groups).map(([key, row]) => ({key, name:row.name, count:row.files})).sort((a,b) => b.count-a.count),
        (key) => '/browse?state=verified&family=' + encodeURIComponent(key));
      chart($('formats-chart'), Object.entries(data.formats).map(([key, count]) => ({key,name:key,count})).sort((a,b) => b.count-a.count),
        (key) => '/browse?state=verified&format=' + encodeURIComponent(key));
    }
    const successes = data.jobs.completed || 0;
    const partials = data.jobs.partial || 0;
    $('stock-note').textContent = '其中归档包 ' + formatNumber(data.archives) + ' 个。另有历史登记 ' +
      formatNumber(data.historical) + ' 个、待校验或需重做 ' + formatNumber(data.unverified) + ' 个。下载任务完成 ' +
      formatNumber(successes) + ' 批、部分成功 ' + formatNumber(partials) + ' 批。';
  } catch (error) {
    $('stock-stamp').textContent = error.message;
  }
}

if (route === 'overview') {
  overview();
  setInterval(() => { if (!document.hidden) overview(); }, 6000);
}
if (route === 'download') import('./defense-download.js').then((module) => module.mountDownload());
if (route === 'browse') import('./defense-browse.js').then((module) => module.mountBrowse());
