const escape = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');

async function jget(url) { const r = await fetch(url, {signal: AbortSignal.timeout(15000)}); const j = await r.json(); if (j.error) throw new Error(j.error); return j; }
function cell(v) { const s = String(v); const cls = s === 'yes' ? 'yes' : s === 'no' ? 'no' : 'unknown'; return `<td class="${cls}">${escape(s)}</td>`; }
async function init() {
  const runs = await jget('/api/qual-runs');
  const sel = document.getElementById('run');
  sel.replaceChildren(...runs.runs.map(r => new Option(r.run_id)));
  sel.disabled = loadButton.disabled = !runs.runs.length;
  if (!runs.runs.length) renderUnavailable('本机没有可读取的资格审核运行。');
  if (runs.runs.length) await loadRun();
}
async function loadRun() {
  const run = document.getElementById('run').value;
  if (!run) return;
  const data = await jget('/api/qual-overview?run=' + encodeURIComponent(run));
  const el = document.getElementById('content');
  const m = data.manifest, r = data.rights || {};
  const stats = r.research_stats || {};
  const totals = r.verdict_totals || {};
  const purposes = ['download', 'index', 'train', 'distill', 'redistribute', 'external_teacher'];
  let html = `<h2>权利研究（截至 ${escape(r.review_cutoff_date || '未知')}，版本 ${escape(r.review_version || '-')}）</h2>`;
  html += `<p class="small">研究者身份：${escape(r.researcher_identity || '-')}；需人工确认：${r.human_approval_required ? '是' : '否'}；
           完成查证 ${stats.researched ?? '-'}，未达 ${stats.unreached ?? '-'}，缺记录 ${stats.missing_research ?? '-'}。</p>`;
  html += '<table><tr><th>用途</th>' + ['yes', 'no', 'unknown'].map(k => `<th>${k}</th>`).join('') + '</tr>';
  for (const p of purposes) {
    const t = totals[p] || {};
    html += `<tr><td>${p}</td><td>${t.yes ?? 0}</td><td>${t.no ?? 0}</td><td>${t.unknown ?? 0}</td></tr>`;
  }
  html += '</table>';
  html += `<h2>来源权利矩阵（${Object.keys(r.matrix || {}).length} 个来源）</h2>`;
  html += '<table><tr><th>source_id</th><th>status</th><th>置信度</th><th>可达性</th>';
  for (const p of purposes) html += `<th>${p}</th>`;
  html += '<th>人工动作</th></tr>';
  for (const [sid, row] of Object.entries(r.matrix || {})) {
    const action = row.human_approval_required ? '待人工确认' : '已确认';
    html += `<tr><td>${escape(sid)}</td><td>${escape(row.status)}</td><td>${escape(row.confidence || '-')}</td><td>${escape(row.reachability || '-')}</td>`;
    for (const p of purposes) html += cell((row.rights || {})[p]);
    html += `<td>${action}</td></tr>`;
  }
  html += '</table>';
  const e = (m.eligibility) || {};
  html += `<h2>资格重算与正式出口</h2><p class="small">
    sidecar 行数 ${e.rows ?? '-'}；与基线不同 ${e.changed_from_baseline ?? '-'}；任一用途 eligible ${e.records_with_any_eligible_purpose ?? '-'}。
    正式 R1/普通QA/R3/R4 均以 readiness 为准（当前全部 0 或 not_measured，候选量单列）。</p>`;
  html += `<p class="small">数据集映射（资格后）：${escape(JSON.stringify(r.dataset_mapping_after || {}))}</p>`;
  el.innerHTML = html;
}

const loadButton = document.getElementById('loadRun');
function renderUnavailable(message) {
  const help = document.createElement('a');
  help.href = '/#help'; help.textContent = '查看版本与挂载说明';
  const host = document.getElementById('content');
  host.replaceChildren(document.createTextNode(message + ' '), help);
}
const unavailable = () => renderUnavailable('资格审核运行未就绪。请核对本机发布版本后刷新。');
loadButton.addEventListener('click', () => loadRun().catch(unavailable));
init().catch(unavailable);
