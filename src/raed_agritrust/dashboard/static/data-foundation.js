/* Loopback-only viewer for the frozen per-purpose data foundation release. */
(() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g,
    c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt = n => Number(n || 0).toLocaleString('zh-CN');
  let view = '', after = 0, stack = [], nextCursor = null;

  async function get(path, params) {
    const response = await fetch(path + '?' + new URLSearchParams(params).toString(),
                                 {headers: {'Accept': 'application/json'}, cache: 'no-store'});
    const data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || ('HTTP ' + response.status));
    return data;
  }
  function fail(error) {
    $('notice').textContent = '无法读取冻结交付：' + error.message + '。不会退回未核验候选。';
  }
  function card(label, value, hint) {
    return '<article class="stat"><h3>' + esc(label) + '</h3><p>' + esc(value) + '</p><small>' + esc(hint || '') + '</small></article>';
  }

  function downloads(roles) {
    const labels = {members:'全量逐条记录 JSONL', accepted_ids:'accepted_auto ID',
      quarantine_ids:'quarantine ID', metadata_only_ids:'metadata_only ID',
      duplicate_linked_ids:'duplicate_linked ID'};
    $('downloads').innerHTML = Object.keys(roles).map(name =>
      '<a href="/api/data-foundation-export?role=' + encodeURIComponent(name) + '&view=' + encodeURIComponent(view) + '" download="' + esc(roles[name].file) + '">' +
      esc(labels[name] || name) + ' · ' + fmt(roles[name].bytes) + ' bytes</a>').join('');
  }

  function renderStats(s) {
    const states = s.by_terminal_state || {}, purposes = s.by_purpose_yes || {};
    let html = card('逐条扫描', fmt(s.scanned) + ' 条', '实际 qualification 行数，非派生导出相加');
    html += card('去重片段 ID', fmt(s.distinct_chunk_ids), '与扫描数一致才允许发布');
    html += card('来源族 / 批次', fmt(s.distinct_source_families) + ' / ' + fmt(s.cohorts), '评测保留族 ' + fmt(s.reserved_families) + ' 个');
    html += card('主题掩码命中', fmt(s.topic_mask_reached_qualification_rows), '候选侧 ' + fmt(s.topic_quarantined_candidate_members) + ' 个成员');
    Object.keys(states).forEach(k => { html += card(k, fmt(states[k]), '真实终态，逐条可查'); });
    Object.keys(purposes).forEach(k => { html += card(k + ' = yes', fmt(purposes[k]), '其余用途保持 unknown'); });
    html += card('正式 R1–R4', '未完成', '正式合格 0 / 专家审核 0 / 教师蒸馏 0');
    $('stats').innerHTML = html;
  }

  async function loadRecords(reset) {
    if (reset) { after = 0; stack = []; }
    try {
      const d = await get('/api/data-foundation-records', {
        view, state: $('state').value, purpose: $('purpose').value,
        split: $('split').value, cid: $('cid').value.trim(),
        limit: '10', after: String(after)
      });
      nextCursor = d.next_cursor;
      $('result-meta').textContent = '命中 ' + fmt(d.total) + ' 条，当前显示 ' + d.items.length + ' 条；视图 ' + view.slice(0, 12) + '…';
      $('records').innerHTML = d.items.length ? d.items.map(r => {
        const yes = Object.keys(r.purposes || {}).filter(k => r.purposes[k] === 'yes');
        const flags = [];
        if (r.topic_scope_quarantined) flags.push('主题隔离');
        if (r.evaluation_reserved_family) flags.push('评测保留族');
        if (r.duplicate_relation) flags.push('词面近重复关联');
        if (r.language_conflict) flags.push('语言冲突');
        flags.push('审核:' + r.review_status);
        return '<tr><td title="' + esc(r.chunk_id) + '"><code>' + esc(r.chunk_id.slice(0, 12)) + '…</code></td>' +
          '<td>' + esc(r.terminal_state) + '</td><td>' + esc(r.split) + '</td>' +
          '<td>' + esc(yes.length ? yes.join(', ') : '无') + '</td>' +
          '<td title="' + esc(r.source_family) + '">' + esc(r.source_family.slice(0, 10)) + '…</td>' +
          '<td>' + esc(flags.join(' / ')) + '</td></tr>';
      }).join('') : '<tr><td colspan="6">当前筛选没有记录。</td></tr>';
      $('prev').disabled = stack.length === 0;
      $('next').disabled = nextCursor == null;
    } catch (e) { fail(e); }
  }

  async function loadReport() {
    const name = $('report-name').value;
    try {
      const d = await get('/api/data-foundation-report', {name, view});
      const text = JSON.stringify(d.content, null, 2);
      $('report').textContent = text.length > 120000
        ? text.slice(0, 120000) + '\n…（内容过长已截断，完整文件请从交付索引下载）'
        : text;
    } catch (e) { $('report').textContent = '报告读取失败：' + e.message; }
  }

  $('filters').addEventListener('submit', e => { e.preventDefault(); loadRecords(true); });
  $('next').addEventListener('click', () => {
    if (nextCursor == null) return;
    stack.push(after); after = nextCursor; loadRecords(false);
  });
  $('prev').addEventListener('click', () => {
    if (!stack.length) return;
    after = stack.pop(); loadRecords(false);
  });
  $('report-name').addEventListener('change', loadReport);

  (async () => {
    try {
      const s = await get('/api/data-foundation', {});
      view = s.view;
      $('notice').textContent = '冻结交付已核验：' + s.run_id + '；SHA-256 ' + view.slice(0, 16) + '…；正式 R1–R4 尚未完成。';
      renderStats(s); downloads(s.roles || {});
      await Promise.all([loadRecords(true), loadReport()]);
    } catch (e) { fail(e); }
  })();
})();
