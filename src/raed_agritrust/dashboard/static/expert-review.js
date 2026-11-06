/* Loopback-only viewer for the frozen, uniformly formatted expert review package. */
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
    $('notice').textContent = '无法读取冻结送审包：' + error.message + '。不会退回未核验候选。';
  }
  function card(label, value, hint) {
    return '<article class="stat"><h3>' + esc(label) + '</h3><p>' + esc(value) + '</p><small>' + esc(hint || '') + '</small></article>';
  }
  function renderStats(s) {
    let html = card('送审片段总数', fmt(s.scanned) + ' 条', '冻结选中视图全部成员，一条不漏');
    html += card('超出 100 万目标', '+' + fmt(s.above_target) + ' 条', '目标 ' + fmt(s.target) + '，均为真实去重片段');
    html += card('统一格式', '固定键集合', '每条逐行校验键集合、类型与 item_sha256');
    html += card('专家评审', '0 条', '评审区全为 null；本会话无专家');
    html += card('正式合格', '0 条', '严格就绪审计仍退出码 2');
    const c = s.counts || {};
    html += card('冻结资格库内', fmt(c.in_full_inventory || 0), '附逐用途与机器规则结论');
    html += card('内部筛查外（纳入送审）', fmt(c.outside_qualification_population || 0), '交专家判定，不计入合格');
    html += card('不同归一化文本', fmt(s.distinct_normalized_texts), '完全相同的重复行 ' + fmt(s.exact_duplicate_rows) + ' 条，如实记录不删除');
    html += card('送审主文件', (Number(s.review_items_bytes || 0) / 1073741824).toFixed(2) + ' GiB', '字节与 SHA-256 已核验');
    $('stats').innerHTML = html;
    const labels = {review_items: '全量送审 JSONL', review_items_db: '逐条索引 SQLite',
                    review_protocol: '专家评审规范 JSON', review_sheet: '评审填报表模板 CSV'};
    $('downloads').innerHTML = (s.roles || []).map(name =>
      '<a href="/api/expert-review-export?role=' + encodeURIComponent(name) +
      '&view=' + encodeURIComponent(view) + '" download="' + esc(name) + '">' +
      esc(labels[name] || name) + '</a>').join('');
  }
  async function loadRecords(reset) {
    if (reset) { after = 0; stack = []; }
    try {
      const d = await get('/api/expert-review-records',
        {view, r1_state: $('r1-state').value, language: $('language').value,
         cohort: $('cohort').value.trim(), limit: '10', after: String(after)});
      nextCursor = d.next_cursor;
      $('result-meta').textContent = '命中 ' + fmt(d.total) + ' 条，当前从第 ' + fmt(d.cursor + 1) + ' 条起。';
      $('records').innerHTML = (d.items || []).map(r =>
        '<tr><td>' + fmt(r.ordinal) + '</td><td><code>' + esc(String(r.chunk_id).slice(0, 16)) + '…</code></td><td>' +
        esc(r.r1_state) + '</td><td>' + (r.in_full_inventory ? '是' : '否') + '</td><td>' +
        esc(r.language) + '</td><td>' + fmt(r.text_chars) + '</td><td>' + esc(r.license) +
        '</td><td><button type="button" class="show" data-ordinal="' + r.ordinal + '">查看</button></td></tr>'
      ).join('') || '<tr><td colspan="8">无匹配记录。</td></tr>';
      document.querySelectorAll('.show').forEach(btn => btn.addEventListener('click', async () => {
        try {
          const d = await get('/api/expert-review-record',
                              {view, ordinal: btn.dataset.ordinal});
          $('detail').textContent = JSON.stringify(d, null, 2);
        } catch (e) { fail(e); }
      }));
      $('prev').disabled = stack.length === 0;
      $('next').disabled = nextCursor == null;
    } catch (e) { fail(e); }
  }
  async function loadReport() {
    try {
      const d = await get('/api/expert-review-report', {view, name: $('report-name').value});
      $('report').textContent = JSON.stringify(d.content, null, 2);
    } catch (e) { fail(e); }
  }
  async function init() {
    try {
      const s = await get('/api/expert-review', {});
      view = s.view;
      $('notice').textContent = '冻结送审包 ' + s.run_id + ' 已核验：' + fmt(s.scanned) +
        ' 条统一格式片段；专家评审 0、正式合格 0，仅作送审材料。';
      renderStats(s);
      await loadRecords(true);
      await loadReport();
    } catch (e) { fail(e); }
  }
  $('filters').addEventListener('submit', e => { e.preventDefault(); loadRecords(true); });
  $('report-name').addEventListener('change', loadReport);
  $('batch-form').addEventListener('submit', e => {
    e.preventDefault();
    const params = new URLSearchParams({view, offset: $('batch-offset').value,
                                        limit: $('batch-limit').value});
    window.location.href = '/api/expert-review-batch?' + params.toString();
  });
  $('next').addEventListener('click', () => {
    if (nextCursor == null) return;
    stack.push(after); after = nextCursor; loadRecords(false);
  });
  $('prev').addEventListener('click', () => {
    if (!stack.length) return;
    after = stack.pop(); loadRecords(false);
  });
  init();
})();
