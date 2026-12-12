import {icon, link, node, read} from './shell.js';
import {bytes, num} from './charts.mjs';

const names = {govuk: 'GOV.UK', agmmu: 'AgMMU', agrieval: 'AgriEval', 'the-crop': 'The_Crop'};
const source = row => names[row.family] || row.family;
const label = row => row.title || row.path.split('/').at(-1);
const imageURL = (row, thumbnail = false) => '/api/raw/' + (thumbnail ? 'thumbnail?' : 'image?') + new URLSearchParams({path: row.asset_id});
const dimensions = row => row.width && row.height ? `${row.width} × ${row.height} 像素` : '尺寸未提供';
const license = row => row.licence || '许可未登记';
const description = row => [source(row), row.format.slice(1).toUpperCase(), dimensions(row), bytes(row.bytes)].join(' · ');
const reason = row => row.previewable ? '原件读取失败，可能已移动或与登记不一致。' :
  row.family === 'govuk' ? '缺少该附件的逐件展示授权记录。' : '评测侧资产尚未登记本机展示用途。';
const mediaReview = '/api/pilot/evidence?document=media';

function action(title, method, symbol, className = 'button subtle') {
  const button = node('button', title, className);
  button.type = 'button';
  button.addEventListener('click', method);
  if (symbol) button.prepend(icon(symbol));
  return button;
}

function image(row, fallback, lazy) {
  const picture = node('img');
  picture.alt = row.title ? `${row.title} · ${source(row)}` : `${source(row)} 登记的影像资料`;
  if (row.width && row.height) { picture.width = row.width; picture.height = row.height; }
  picture.decoding = 'async';
  if (lazy) picture.loading = 'lazy';
  picture.addEventListener('error', fallback, {once: true});
  picture.src = imageURL(row, lazy);
  return picture;
}

function lightbox(rows, start, opener) {
  let position = start;
  const dialog = node('dialog', '', 'record-dialog lightbox');
  const heading = node('header', '', 'dialog-heading');
  const title = node('h2');
  title.id = 'mediaTitle';
  const close = action('', () => dialog.close(), 'close', 'icon-button');
  close.autofocus = true;
  close.setAttribute('aria-label', '关闭影像');
  close.title = '关闭影像';
  heading.append(title, close);
  dialog.setAttribute('aria-labelledby', title.id);
  const picture = node('div', '', 'media-frame');
  const meta = node('p', '', 'chart-note');
  const counter = node('p');
  counter.setAttribute('aria-live', 'polite');
  const result = node('p');
  result.setAttribute('role', 'status');
  const controls = node('div', '', 'dialog-tools');
  const previous = action('上一张', () => move(-1), 'previous');
  const next = action('下一张', () => move(1), 'next');
  const zoom = action('原始尺寸', () => {
    const enlarged = picture.classList.toggle('zoom');
    zoom.textContent = enlarged ? '适应窗口' : '原始尺寸';
    zoom.setAttribute('aria-pressed', String(enlarged));
  }, 'expand');
  const copy = action('复制引用', async () => {
    try {
      const row = rows[position];
      await navigator.clipboard.writeText([label(row), source(row), row.upstream, row.path, license(row),
        row.sha256 && 'SHA-256 ' + row.sha256].filter(Boolean).join('\n'));
      result.textContent = '已复制引用信息。';
    } catch { result.textContent = '无法访问剪贴板。可选中下方文件名和来源信息复制。'; }
  }, 'copy');
  const download = link('#', '保存原件', 'button subtle', 'download');
  download.setAttribute('download', '');
  const rights = node('p', '', 'chart-note');
  controls.append(previous, next, zoom, copy, download);
  dialog.append(heading, picture, meta, controls, counter, result, rights);
  document.body.append(dialog);
  dialog.addEventListener('close', () => { dialog.remove(); opener.focus(); }, {once: true});
  dialog.addEventListener('keydown', event => {
    if (event.key === 'ArrowLeft') { event.preventDefault(); move(-1); }
    if (event.key === 'ArrowRight') { event.preventDefault(); move(1); }
  });
  function move(change) {
    const target = position + change;
    if (target < 0 || target >= rows.length) return;
    position = target;
    draw();
  }
  function draw() {
    const row = rows[position];
    title.textContent = label(row);
    meta.textContent = `${description(row)} · ${license(row)}${row.credit ? ' · ' + row.credit : ''}`;
    counter.textContent = `第 ${position + 1} 张，共 ${rows.length} 张`;
    result.textContent = '';
    rights.textContent = row.previewable && row.uses?.download === 'yes'
      ? '按登记权限保存。训练或再分发须取得对应授权。'
      : '原件下载未放行。可查阅登记信息并复制引用。';
    rights.append(' ', link(row.licence_url || mediaReview, row.licence_url ? '查看许可' : '查看影像许可核对'));
    download.hidden = !row.previewable || row.uses?.download !== 'yes';
    if (!download.hidden) download.href = imageURL(row);
    previous.disabled = position === 0;
    next.disabled = position === rows.length - 1;
    zoom.disabled = !row.previewable;
    zoom.setAttribute('aria-pressed', 'false');
    zoom.textContent = '原始尺寸';
    picture.classList.remove('zoom');
    const fallback = () => {
      if (rows[position] !== row) return;
      picture.replaceChildren(icon('blocked'), node('p', reason(row)));
      zoom.disabled = true;
      download.hidden = true;
    };
    if (row.previewable) picture.replaceChildren(image(row, fallback, false));
    else fallback();
  }
  draw();
  dialog.showModal();
}

function gallery(host, rows) {
  for (const [index, row] of rows.entries()) {
    const card = node('figure', '', 'media-card');
    const open = event => lightbox(rows, index, event.currentTarget);
    const frame = row.previewable ? action('', open, '', 'media-frame') : node('div', '', 'media-frame');
    if (row.previewable) {
      frame.setAttribute('aria-label', '打开影像：' + label(row));
      frame.title = '打开影像';
      frame.append(image(row, () => frame.replaceChildren(icon('warning'), node('span', '原件暂不可预览')), true));
    } else frame.append(icon('blocked'), node('span', '仅文件信息'));
    const caption = node('figcaption');
    caption.append(node('h3', label(row)), node('p', description(row)), node('p', license(row), 'badge'),
      node('p', row.scope || '用途未登记', 'badge'),
      node('p', row.previewable ? '内容预览 · 用途按许可' : reason(row)),
      link(row.licence_url || mediaReview, row.licence_url ? '查看许可' : '查看影像许可核对'));
    card.append(frame, caption, action(row.previewable ? '查看与引用' : '查看文件信息', open, row.previewable ? 'preview' : 'info'));
    host.append(card);
  }
}

export async function renderMedia(host, {featured = false, family = '', only = false, initialQuery = ''} = {}) {
  const marker = node('p', '正在读取影像登记…', 'empty');
  marker.setAttribute('role', 'status');
  host.replaceChildren(marker);
  try {
    const data = await read('/api/raw/media');
    if (!marker.isConnected) return;
    const groups = Object.entries(data.items.reduce((acc, item) => {
      acc[item.family] = (acc[item.family] || 0) + 1;
      return acc;
    }, {}));
    const intro = node('div', '', 'section-intro');
    intro.append(node('h2', featured ? '影像资料精选' : '本机影像索引'),
      node('p', `${num(data.total)} 条影像记录 · ${groups.map(([k, count]) => `${names[k] || k} ${count}`).join(' / ')}`));
    const grid = node('div', '', 'media-grid');
    host.replaceChildren(intro);
    if (featured) {
      const items = data.items.filter(row => row.previewable).slice(0, 4);
      intro.append(link('/#media', `查看全部 ${num(data.total)} 张`, 'button subtle', 'image'));
      if (!items.length) grid.append(node('p', '没有已登记的内容预览，可在影像索引查看文件信息。', 'empty'));
      gallery(grid, items);
      host.append(grid);
      return;
    }
    const tools = node('div', '', 'page-buttons');
    const select = node('select');
    select.setAttribute('aria-label', '影像来源');
    select.append(new Option('全部来源', ''), ...groups.map(([key, count]) => new Option(`${names[key] || key} · ${count}`, key)));
    select.value = family;
    const layout = node('select');
    layout.setAttribute('aria-label', '影像布局');
    layout.append(new Option('网格', 'grid'), new Option('列表', 'list'));
    const query = node('input');
    query.type = 'search';
    query.value = initialQuery;
    query.placeholder = '搜索影像名称';
    query.setAttribute('aria-label', query.placeholder);
    const check = node('input');
    check.type = 'checkbox';
    check.checked = only;
    const checkLabel = node('label', '只看内容预览');
    checkLabel.prepend(check);
    const scope = node('p', '本页仅展示已登记许可的本机原件，不代表可对外分发。', 'chart-note');
    const count = node('p');
    count.setAttribute('role', 'status');
    let offset = 0;
    let current = data;
    const pager = node('div', '', 'page-buttons');
    const prev = action('上一页', () => page(-50), 'previous');
    const next = action('下一页', () => page(50), 'next');
    pager.append(prev, next);
    pager.hidden = data.total <= 50;
    tools.append(select, layout, query, checkLabel, link('/#raw', '原始文件列表', 'button subtle', 'raw'));
    host.append(tools, scope, count, grid, pager);
    function draw(updateURL = false) {
      if (updateURL) {
        const url = new URL(location.href);
        const [section, search] = url.hash.split('?');
        const params = new URLSearchParams(search);
        for (const [key, value] of [['family', select.value], ['q', query.value.trim()], ['preview', check.checked ? 'yes' : '']]) {
          if (value) params.set(key, value); else params.delete(key);
        }
        url.hash = section + (params.size ? '?' + params : '');
        history.replaceState(null, '', url);
      }
      grid.dataset.layout = layout.value;
      const needle = query.value.trim().toLowerCase();
      const visible = current.items.filter(row => (!select.value || row.family === select.value) &&
        (!check.checked || row.previewable) && (!needle || label(row).toLowerCase().includes(needle)));
      count.textContent = `显示 ${num(visible.length)} 条 · ${num(visible.filter(row => row.previewable).length)} 条可预览`;
      grid.replaceChildren();
      if (visible.length) gallery(grid, visible);
      else grid.append(node('p', '当前筛选没有匹配的影像。请清除来源、关键词或预览筛选。', 'empty'));
      prev.disabled = !offset;
      next.disabled = offset + current.items.length >= data.total;
    }
    async function page(step) {
      try {
        const target = offset + step;
        prev.disabled = next.disabled = true;
        current = await read('/api/raw/media', {offset: target});
        offset = target;
        draw();
      } catch {
        draw();
        count.textContent = '影像分页读取失败，请重试。';
      }
    }
    draw();
    for (const control of [select, query, check]) control.addEventListener('input', () => draw(true));
    layout.addEventListener('change', () => { grid.dataset.layout = layout.value; });
  } catch {
    if (marker.isConnected) marker.replaceChildren(document.createTextNode('本机影像索引暂时不可读取。 '),
      action('重新读取', () => renderMedia(host, {featured, family, only, initialQuery}), 'refresh'));
  }
}
