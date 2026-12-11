import {$,api,button,bytes,el,facts,formatNumber,jobStates,link,setGuide,time} from './defense.js';

const active = new Set(['queued','starting','running','validating','cancelling']);
const checks = {reachable:'入口响应正常',http_error:'上次请求返回错误',network_error:'上次连接失败',timeout:'上次请求超时'};
const samples = {different:'历史对象已变化',unavailable:'历史对象未取回',http_error:'历史对象请求失败',matched:'历史样本已匹配'};
const targetTags = {verified:'已校验',pending:'未开始',queued:'排队中',downloading:'正在下载',validating:'正在校验',
  failed:'失败',retry_wait:'等待重试',blocked_access:'访问受限',blocked_by_resource:'资源受限','verified-or-cached':'已有文件，待核对'};

export async function mountDownload() {
  let catalog;
  const selected = new Set();
  let showAll = false, generation = 0;
  let latestRender = '';
  let submitting = false;
  const amount = $('amount'), first = $('first'), format = $('file-format'), estimate = $('estimate');
  const sourceHost = $('source-list'), errorHost = $('plan-error'), results = $('plan-result');
  function error(message = '') {
    errorHost.textContent = message;
    errorHost.hidden = !message;
  }
  function invalidate() {
    generation++;
    error();
    results.hidden = true;
    estimate.disabled = !selected.size;
  }
  function config() {
    return {sources:[...selected], quantity:amount.valueAsNumber, first:first.valueAsNumber, format:format.value};
  }
  function syncSelection() {
    const chosen = catalog.items.filter(s => selected.has(s.id));
    const available = (s) => format.value ? s.counts?.[format.value] || 0 : s.count;
    const total = chosen.length ? Math.min(...chosen.map(available)) : catalog.limit;
    const start = first.valueAsNumber;
    const allowed = Number.isInteger(start) ? Math.max(0, Math.min(catalog.limit,total-start+1)) : 0;
    first.max = Math.max(total,1);
    amount.max = Math.max(allowed, 1);
    amount.setCustomValidity(chosen.length && !allowed ? '所选来源没有这种格式，请选择其他格式。' : '');
    $('selection').textContent = chosen.length ? '已选 ' + chosen.length + ' 个来源。当前每个来源最多 ' + allowed + ' 个。' : '尚未选择来源。';
    invalidate();
  }
  function sourceRow(source) {
    const row = el('article', '', 'source-group');
    const label = el('label', '', 'source-choice');
    const checkbox = el('input');
    checkbox.type = 'checkbox';
    checkbox.checked = selected.has(source.id);
    checkbox.disabled = !source.available;
    checkbox.addEventListener('change', () => {
      if (checkbox.checked && selected.size >= catalog.source_limit) {
        checkbox.checked = false;
        error('每批最多选择 ' + catalog.source_limit + ' 个来源。');
        return;
      }
      if (checkbox.checked) selected.add(source.id);
      else selected.delete(source.id);
      syncSelection();
      setGuide(2, true);
    });
    label.append(checkbox, el('strong', source.name));
    const meta = el('div', '', 'source-meta');
    meta.append(el('span', source.state, source.available ? 'tag' : 'tag warn'));
    if (source.count) {
      const archive = source.formats.every(f => ['zip','gzip','xml.bz2','tar','tar.gz','gz','bz2','7z','xz'].includes(f));
      meta.append(' ' + formatNumber(source.count) + (archive ? ' 个包' : ' 个对象') + ' · ' + source.formats.join(' / '));
    }
    const more = el('details');
    more.append(el('summary','范围与来源证据'), el('p',source.reason));
    if (source.entry) more.append(link('官方或项目发布入口 ↗',source.entry));
    if (source.version) more.append(el('p','登记版本 ' + source.version));
    if (source.checked_at) more.append(el('p','上次源站检查（北京时间） ' + time(source.checked_at) + ' · ' +
      [source.check_method,checks[source.audit],source.http ? 'HTTP ' + source.http : '',samples[source.historical_sample]].filter(Boolean).join(' · ')));
    meta.append(more);
    row.append(label, meta);
    return row;
  }
  function drawSources() {
    const query = $('source-search').value.trim().toLowerCase();
    const rows = catalog.items.filter((s) => [s.name,s.publisher,...s.formats].join(' ').toLowerCase().includes(query));
    const preferred = rows.filter((s) => selected.has(s.id) || catalog.demo.includes(s.id));
    const ordered = [...preferred, ...rows.filter((s) => !preferred.includes(s))];
    const visible = showAll || query ? ordered : ordered.slice(0, 6);
    sourceHost.replaceChildren(...visible.map(sourceRow));
    if (!visible.length) sourceHost.append(el('p','没有符合搜索条件的来源。','muted'));
    if (!query && visible.length < ordered.length) {
      sourceHost.append(button('展开全部 ' + ordered.length + ' 个来源', () => {
        showAll = true; drawSources(); sourceHost.querySelectorAll('input')[visible.length]?.focus();
      }));
    } else if (!query && showAll) {
      sourceHost.append(button('收起来源目录', () => {showAll = false; drawSources(); $('source-search').focus();}));
    }
  }
  $('choose-demo').addEventListener('click', () => {
    selected.clear();
    catalog.demo.forEach((key) => selected.add(key));
    amount.value = '1';
    format.value = '';
    first.value = '1';
    $('source-search').value = '';
    drawSources();
    syncSelection();
    setGuide(2, true);
    amount.focus();
  });
  $('source-search').addEventListener('input',drawSources);
  amount.addEventListener('input',invalidate);
  format.addEventListener('change',syncSelection);
  first.addEventListener('input',syncSelection);
  $('download-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!selected.size || submitting) return;
    const pending = ++generation;
    const chosen = config();
    estimate.disabled = true;
    error();
    results.hidden = true;
    try {
      const quote = await api('quote', {body:chosen});
      if (pending !== generation) return;
      showQuote(chosen, quote);
    } catch (err) {
      if (pending === generation) error(err.message);
    } finally {
      if (pending === generation) estimate.disabled = false;
    }
  });
  function showQuote(chosen, quote) {
    const allocation = quote.groups.map((s) => s.name + ' ' + s.count + ' 个' + (s.first > 1 ? '（从第 ' + s.first + ' 个起）' : '') +
      (s.archives ? '（含 ' + s.archives + ' 个整包）' : '') +
      (s.deduplicated ? '，去重 ' + s.deduplicated + ' 个' : '')).join('；');
    const transfer = quote.unknown_sizes ? bytes(quote.min_bytes, true) + ' 至 ' + bytes(quote.max_bytes, true) +
      '（' + quote.unknown_sizes + ' 个对象的长度未知，按登记上限）' : bytes(quote.max_bytes, true);
    results.replaceChildren(facts([
      ['执行分配', allocation], ['预计新增下载', transfer], ['预计复用', quote.reuse + ' 个，' + bytes(quote.reuse_bytes,true)],
      ['所需可用空间', bytes(quote.disk_needed,true)], ['当前可用空间', bytes(quote.disk_free)],
      ['包内已知规模', quote.known_members ? formatNumber(quote.known_members) + ' 个成员' : ''],
      ['展开额外占用','0 B（保留原包）'],
    ]));
    if (!quote.ok) {
      error('磁盘空间不足。请减少数量或释放空间，再计算预计占用。');
      results.hidden = false;
      return;
    }
    const check = el('input');
    check.type = 'checkbox';
    const label = el('label');
    label.append(check,' 我已核对预计下载量和磁盘占用');
    if (quote.confirm) results.append(label);
    const start = button('开始下载 ' + quote.count + ' 个对象', async () => {
      if (submitting) return;
      submitting = true;
      start.disabled = true;
      error();
      try {
        const data = await api('start',{body:{...chosen,quote:quote.quote,confirm:check.checked}});
        setGuide(3,true);
        await poll();
        const row = document.getElementById('task-' + data.jobs[0]);
        row?.focus();
        row?.scrollIntoView({block:'center'});
      } catch (err) {
        start.disabled = quote.confirm && !check.checked;
        error(err.message);
      } finally {
        submitting = false;
      }
    }, '');
    start.disabled = quote.confirm;
    check.addEventListener('change',()=> {start.disabled = !check.checked;});
    results.append(start);
    results.hidden = false;
  }
  async function action(control, mode, id) {
    control.disabled = true;
    try {
      await api(mode,{body:{job_id:id}});
      await poll();
    } catch (err) {
      control.parentElement.after(el('p',err.message,'notice error'));
      control.disabled = false;
    }
  }
  function taskCard(job) {
    const card = el('article','','task');
    card.id = 'task-' + job.id;
    card.tabIndex = -1;
    const status = jobStates[job.status] || '状态待确认';
    card.append(el('span',status,'tag' + (job.error ? ' warn' : '')),el('h3',job.name),
      el('p','任务 ' + job.id + ' · ' + time(job.finished || job.created) + '（北京时间）','muted'));
    const progress = el('progress');
    const percent = job.count ? Math.round(100 * job.completed / job.count) : 0;
    progress.max = 100;
    const uncertain = job.byte_percent == null && active.has(job.status);
    if (job.count && !uncertain) progress.value = percent;
    progress.setAttribute('aria-label', uncertain ? '正在获取，总字节未知' : '已校验对象 ' + job.completed + '，计划对象 ' + job.count);
    const measured = job.byte_percent == null ? '源站总字节未定' : '计划字节就绪 ' + job.byte_percent + '%';
    card.append(progress,el('p','已校验 ' + job.completed + ' / ' + job.count + ' 个（' + percent + '%） · ' +
      '本次已接收 ' + bytes(job.received) + ' · 本机就绪 ' + bytes(job.received_or_reused) + ' · ' + measured,'muted'));
    if (job.error) card.append(el('p',job.error,'notice error'));
    const tools = el('div','','actions');
    if (active.has(job.status)) {
      const cancel = button('取消下载', () => action(cancel,'cancel',job.id));
      cancel.disabled = job.status === 'cancelling';
      tools.append(cancel);
    } else if (job.status !== 'completed') {
      const retry = button('重试', () => action(retry,'retry',job.id));
      tools.append(retry);
    }
    if (job.completed) {
      const jump = link('查看本次获取的数据','/browse?job=' + encodeURIComponent(job.id),'button');
      jump.addEventListener('click',()=>setGuide(4,true));
      tools.append(jump);
    }
    card.append(tools);
    const details = el('details');
    const list = el('ul','','link-list');
    details.append(el('summary','查看对象结果' + (job.failed ? ' · ' + job.failed + ' 个有错误' : '')),list);
    details.addEventListener('toggle', async () => {
      if (!details.open) return;
      list.replaceChildren(el('li','正在读取…'));
      try {
        const data = await api('job',{params:{id:job.id}});
        list.replaceChildren(...data.items.map(t => el('li',t.name + ' · ' + (targetTags[t.state] || '待确认') + (t.error ? ' · ' + t.error : ''))));
      } catch (err) { list.replaceChildren(el('li',err.message)); }
    });
    card.append(details);
    return card;
  }
  let pollRequest = 0, initialTaskLink = location.hash.startsWith('#task-') ? location.hash.slice(1) : '';
  async function poll() {
    const current = ++pollRequest;
    const host = $('task-list');
    try {
      const {jobs} = await api('jobs');
      if (current !== pollRequest) return;
      const value = JSON.stringify(jobs);
      if (value === latestRender) return;
      latestRender = value;
      const cards = jobs.map(taskCard);
      const prior = new Map([...host.querySelectorAll('.task')].map(node => [node.id,node]));
      cards.forEach(card => {
        const existing = prior.get(card.id);
        if (!existing) return;
        if (existing.contains(document.activeElement) || existing.querySelector('details[open]')) {
          card.querySelector('details').open = existing.querySelector('details').open;
          if (existing.contains(document.activeElement)) {
            const focused = document.activeElement;
            const selector = [...existing.querySelectorAll('button,a,summary')].indexOf(focused);
            if (selector >= 0) card.dataset.restoreFocus = selector;
          }
        }
      });
      host.replaceChildren(...(cards.length ? cards : [el('p','暂无下载任务。选用样本或从来源目录开始。','notice')]));
      if (initialTaskLink) {
        document.getElementById(initialTaskLink)?.scrollIntoView({block:'center'});
        initialTaskLink = '';
      }
      const restore = host.querySelector('[data-restore-focus]');
      restore?.querySelectorAll('button,a,summary')[Number(restore.dataset.restoreFocus)]?.focus({preventScroll:true});
    } catch (err) {
      if (current !== pollRequest) return;
      latestRender = '';
      host.replaceChildren(el('p',err.message,'notice error'));
    }
  }
  poll();
  setInterval(() => { if (!document.hidden) poll(); }, 1500);
  try {
    catalog = await api('sources');
    const formats = [...new Set(catalog.items.filter(s=>s.available).flatMap(s=>s.formats))].sort();
    format.append(...formats.map((value)=>new Option(value,value)));
    $('choose-demo').disabled = !catalog.demo.length;
    drawSources();
    syncSelection();
  } catch (err) {
    sourceHost.replaceChildren(el('p',err.message,'notice error'));
  }
}
