import {$,api,button,bytes,el,facts,formatNumber,link,stateLabels,time} from './defense.js';

export async function mountBrowse() {
  const form = $('browse-form'), dialog = $('file-dialog'), body = $('file-body');
  const initial = new URLSearchParams(location.search);
  const job = initial.get('job') || '';
  let request = 0, detailRequest = 0, opener;
  const state = form.elements.namedItem('state');

  function browserUrl(params) {
    const query = new URLSearchParams(params);
    return '/browse' + (query.size ? '?' + query : '');
  }
  function params(offset) {
    const data = Object.fromEntries([...new FormData(form)].filter(([, value]) => value));
    if (job) data.job = job;
    if (offset) data.offset = offset;
    return data;
  }
  function fillOptions(select, rows, value) {
    for (const [id, name] of rows) select.add(new Option(name, id));
    if (value && ![...select.options].some(o=>o.value===value)) select.add(new Option('当前筛选项',value));
    if (value) select.value = value;
  }
  function access(item) {
    if (item.status === 'changed') return '文件发生变化，请重新校验。';
    if (item.status === 'unverified') return '原件尚未通过本机校验。';
    if (item.preview || item.save) return [item.preview ? '可预览' : '',item.save ? '可保存原件' : ''].filter(Boolean).join(' · ');
    return '可查看文件信息';
  }
  function renderFile(item) {
    const row = el('article','','file-card');
    row.append(el('span',stateLabels[item.status] || '待确认','tag'),
      el('h3',item.name), el('p',item.source + ' · ' + item.format + ' · ' + bytes(item.bytes),'muted'),
      el('p',time(item.date) + '（北京时间） · ' + access(item),'muted'));
    const trigger = button('查看原件',()=>show(item.id,trigger));
    trigger.setAttribute('aria-label','查看原件 ' + item.name);
    const actions = el('div','','actions');
    actions.append(trigger);
    row.append(actions);
    return row;
  }
  async function load(offset) {
    const current = ++request;
    const picker = $('paging');
    picker.replaceChildren();
    $('files-count').textContent = '正在读取…';
    try {
      const data = await api('files',{params:params(offset)});
      if (current !== request) return;
      if (offset && data.total <= offset) {
        history.replaceState(null,'',browserUrl(params(0)));
        await load(0);
        return;
      }
      const page = Math.floor(data.offset / data.limit) + 1;
      const pages = Math.ceil(data.total / data.limit);
      $('files-count').textContent = data.total ? formatNumber(data.total) + ' 个文件 · 第 ' + page + ' / ' + pages + ' 页' : '0 个文件';
      $('files').replaceChildren(...data.items.map(renderFile));
      if (!data.items.length) {
        const filtered = [...new FormData(form).values()].some(Boolean);
        $('files').append(el('p',job ? '本次任务暂无可用结果。请返回下载记录检查校验状态。'
          : filtered ? '没有文件符合当前条件。请修改或清除筛选。'
          : '本机库存为空，可前往数据下载获取样本。','notice'));
      }
      if (pages > 1) {
        const previous = button('上一页',()=>move(Math.max(0,offset-data.limit)));
        previous.disabled = page === 1;
        const next = button('下一页',()=>move(offset+data.limit));
        next.disabled = page === pages;
        const input = el('input');
        input.type = 'number'; input.min = 1; input.max = pages; input.value = page;
        input.setAttribute('aria-label','跳转页码');
        input.className = 'page-number';
        picker.append(previous,next,input,button('跳转',() => {
          if (input.reportValidity() && input.valueAsNumber >= 1) move((input.valueAsNumber-1)*data.limit);
        }));
      }
    } catch (err) {
      if (current !== request) return;
      $('files-count').textContent = err.message;
      $('files').replaceChildren();
    }
  }
  function move(offset) {
    history.pushState(null,'',browserUrl(params(offset)));
    load(offset);
    $('files-count').tabIndex = -1;
    $('files-count').focus();
  }
  function restore() {
    const query = new URLSearchParams(location.search);
    form.elements.namedItem('q').value = query.get('q') || '';
    $('browse-family').value = query.get('family') || '';
    $('browse-format').value = query.get('format') || '';
    state.value = query.get('state') || '';
    load(Math.max(0,Number(query.get('offset')) || 0));
  }
  form.addEventListener('submit',(event)=>{event.preventDefault();move(0);});
  addEventListener('popstate',restore);
  $('refresh-stock').addEventListener('click',async () => {
    const refresh = $('refresh-stock');
    refresh.disabled = true;
    try {await api('refresh',{body:{}}); location.reload(); }
    catch (err) { $('files-count').textContent = err.message;refresh.disabled = false; }
  });
  if (job) {
    const banner = $('job-filter');
    banner.hidden = false;
    banner.append('正在查看任务 ' + job + ' 的已校验结果。 ',link('返回下载记录','/get-data#task-' + encodeURIComponent(job)));
  }
  try {
    const [stock, sources] = await Promise.all([api('overview'),api('sources')]);
    fillOptions($('browse-family'),[...new Map([...sources.items.map(s=>[s.family,s.publisher || s.name]),
      ...Object.entries(stock.groups).map(([key,row])=>[key,row.name])])],initial.get('family'));
    fillOptions($('browse-format'),Object.keys(stock.formats).sort().map(f=>[f,f]),initial.get('format'));
  } catch (err) {
    $('files-count').textContent = err.message;
  }
  restore();

  dialog.addEventListener('close',() => {detailRequest++; opener?.focus();});
  async function show(id,trigger) {
    const current = ++detailRequest;
    opener = trigger;
    $('file-title').textContent = '查看原件';
    body.replaceChildren(el('p','正在读取文件信息…','notice'));
    dialog.showModal();
    try {
      const item = await api('detail',{params:{id}});
      if (current !== detailRequest) return;
      $('file-title').textContent = item.name;
      const upstream = item.upstream ? link('打开发布原件 ↗',item.upstream) : '来源链接待核';
      if (item.upstream) { upstream.target = '_blank'; upstream.rel = 'noreferrer'; }
      body.replaceChildren(facts([
        ['来源',item.source],['发布入口',upstream],['版本',item.version || '以本机登记日期为准'],
        ['本机日期（北京时间）',time(item.date)],['文件大小',bytes(item.bytes,true)],['校验状态',stateLabels[item.status] || '待确认'],
        ['用途标记',item.scope],['许可',item.licence || ''],['发布者与资料',item.source_title || ''],
        ['SHA-256',item.sha256 || '尚无冻结散列'],
      ]),el('p',access(item),'muted'));
      const actions = el('div','','actions');
      if (item.save) actions.append(link('保存文件','/api/defense/save?id=' + encodeURIComponent(id),'button'));
      if (item.preview) actions.append(button('加载预览',async () => {
        const control = actions.querySelector('button');
        control.disabled = true;
        try {
          const preview = await api('preview',{params:{id}});
          if (current !== detailRequest) return;
          if (preview.mode === 'table') {
            const wrapper = el('div','','preview-table');
            wrapper.tabIndex = 0;
            wrapper.setAttribute('aria-label','原件表格预览，可横向滚动');
            wrapper.setAttribute('role','region');
            const table = el('table');
            const tbody = el('tbody');
            for (const values of preview.rows) {
              const row = el('tr');
              row.append(...values.map(value => el('td',value)));
              tbody.append(row);
            }
            table.append(tbody);
            wrapper.append(table);
            body.append(el('h3','原件表格预览'),wrapper);
          } else {
            const pre = el('pre',preview.text);
            pre.tabIndex = 0;
            pre.setAttribute('aria-label','原件内容预览');
            body.append(el('h3',preview.mode === 'fields' ? '获准公开的元数据字段' : '原件纯文本预览'),pre);
          }
          if (preview.truncated) body.append(el('p','预览已截断。','muted'));
          if (preview.mode === 'fields') actions.append(button('保存公开字段',() => {
            const url = URL.createObjectURL(new Blob([preview.text],{type:'application/json'}));
            const download = link('保存公开字段',url);
            download.download = item.name.replace(/\.json$/i,'') + '-公开字段.json';
            download.click();
            setTimeout(()=>URL.revokeObjectURL(url),1000);
          }));
        } catch (err) {
          if (current !== detailRequest) return;
          body.append(el('p',err.message,'notice error'));
          control.disabled = false;
        }
      }));
      body.append(actions);
    } catch (err) {
      if (current !== detailRequest) return;
      body.replaceChildren(el('p',err.message,'notice error'));
    }
  }
}
