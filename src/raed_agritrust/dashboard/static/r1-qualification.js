/* Loopback-only viewer for the frozen task-spec R1 qualification release. */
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
    $('notice').textContent = '无法读取冻结资格版本：' + error.message + '。不会退回候选计数。';
  }
  function card(label, value, hint) {
    return '<article class="stat"><h3>' + esc(label) + '</h3><p>' + esc(value) + '</p><small>' + esc(hint || '') + '</small></article>';
  }
  function renderStats(s) {
    let html = card('逐条重放', fmt(s.scanned) + ' 条', '从冻结原件逐行重算，非派生导出相加');
    html += card('任务书口径合格', fmt(s.qualified_by_task_spec) + ' 条', '权限 / 去重 / 切块质量 / 原文保真全部通过');
    html += card('隔离排除', fmt(s.excluded) + ' 条', '逐条带具体规则与理由');
    html += card('距 100 万目标', fmt(s.gap) + ' 条', '目标 ' + fmt(s.target) + '，数量尚未达标');
    html += card('严格内部协议', fmt(s.internal_protocol_qualified), '逐行可问责语义审查仍缺');
    html += card('专家 / 人工审核', fmt(s.expert_qualified) + ' / ' + (s.human_review_performed ? '是' : '否'), '语义重复召回未测');
    html += card('正式 R1 验收', s.formal_R1_acceptance ? '完成' : '未完成', '严格就绪审计仍退出码 2');
    const rules = s.by_rule_failure || {};
    Object.keys(rules).sort((a, b) => rules[b] - rules[a]).forEach(k => {
      html += card('规则拒绝 · ' + k, fmt(rules[k]), '可逐条检索复核');
    });
    $('stats').innerHTML = html;
    const labels = {members: '全量逐条决策 SQLite', qualified_ids: '合格 ID 清单 JSONL',
                    qualified_corpus: '合格原文语料 JSONL'};
    $('downloads').innerHTML = (s.roles || []).map(name =>
      '<a href="/api/r1-auto-qualification-export?role=' + encodeURIComponent(name) +
      '&view=' + encodeURIComponent(view) + '" download="' + esc(name) + '">' +
      esc(labels[name] || name) + '</a>').join('');
  }
  async function loadRecords(reset) {
    if (reset) { after = 0; stack = []; }
    try {
      const d = await get('/api/r1-auto-qualification-records',
        {view, state: $('state').value, cid: $('cid').value.trim(), limit: '10', after: String(after)});
      nextCursor = d.next_cursor;
      $('result-meta').textContent = '命中 ' + fmt(d.total) + ' 条，当前从第 ' + fmt(d.cursor + 1) + ' 条起。';
      $('records').innerHTML = (d.items || []).map(r => {
        const reasons = (r.reasons || []).slice(0, 3).join(', ') || '全部规则通过';
        return '<tr><td><code>' + esc(r.chunk_id.slice(0, 16)) + '…</code></td><td>' + esc(r.state) +
          '</td><td>' + esc(r.split) + '</td><td>' + esc((r.purposes || {}).index || 'unknown') +
          '</td><td>' + esc(String(r.source_id).slice(0, 24)) + '</td><td>' + esc(reasons) + '</td></tr>';
      }).join('') || '<tr><td colspan="6">无匹配记录。</td></tr>';
      $('prev').disabled = stack.length === 0;
      $('next').disabled = nextCursor == null;
    } catch (e) { fail(e); }
  }
  async function loadReport() {
    try {
      const d = await get('/api/r1-auto-qualification-report',
                          {view, name: $('report-name').value});
      $('report').textContent = JSON.stringify(d.content, null, 2);
    } catch (e) { fail(e); }
  }
  async function init() {
    try {
      const s = await get('/api/r1-auto-qualification', {});
      view = s.view;
      $('notice').textContent = '冻结版本 ' + s.run_id + ' 已核验；只展示逐条重放证据，不代表正式验收。';
      renderStats(s);
      await loadRecords(true);
      await loadReport();
    } catch (e) { fail(e); }
  }
  $('filters').addEventListener('submit', e => { e.preventDefault(); loadRecords(true); });
  $('report-name').addEventListener('change', loadReport);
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
