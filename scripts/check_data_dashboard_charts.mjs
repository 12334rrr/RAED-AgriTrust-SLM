// Offline chart model and SVG renderer checks. This does not automate a browser.
import fs from 'node:fs';
import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
import {buildCharts, foldedTerms} from '../src/raed_agritrust/dashboard/static/charts.mjs';

const require = createRequire(import.meta.url);
const echarts = require('../src/raed_agritrust/dashboard/static/vendor/echarts.min.js');
const snapshotPath = process.argv[2];
if (!snapshotPath) throw new Error('Usage: node scripts/check_data_dashboard_charts.mjs LOCAL_SUMMARY_JSON [REPORT_JSON]');
const snapshot = JSON.parse(fs.readFileSync(snapshotPath, 'utf8'));
const allCharts = buildCharts(snapshot);
const counts = snapshot.summary.counts;
const familyRows = allCharts.find(chart => chart.id === 'family-splits').rows;
assert.ok(familyRows.every(row => Number.isFinite(row.来源族数)), 'source family chart needs numeric counts');
assert.equal(familyRows.reduce((sum, row) => sum + row.来源族数, 0),
  Object.values(snapshot.audit.split_family_distribution || {}).reduce((sum, value) =>
    sum + (typeof value === 'object' ? value.source_families : value), 0));
const states = allCharts.find(chart => chart.id === 'canonical-states').rows;
assert.equal(states.reduce((sum, row) => sum + row.数量, 0), counts.canonical_unique_records);
const flows = allCharts.find(chart => chart.id === 'input-flow').rows;
for (const [source, stats] of Object.entries(snapshot.summary.per_source)) {
  assert.equal(flows.filter(row => row.起点 === source).reduce((sum, row) => sum + row.原始输入条数, 0), stats.input_records);
}
assert.equal(foldedTerms({CROP: 2, crop: 3})[0][1], 5);
for (const id of ['target-r1', 'target-r3', 'target-r4']) assert.equal(allCharts.find(chart => chart.id === id).rows[0].正式合格, 0);
let renderCount = 0;
for (const source of ['', ...Object.keys(snapshot.summary.per_source)]) {
  const charts = buildCharts(snapshot, source);
  for (const chart of charts) {
    if (chart.scope === '全量快照') assert.deepEqual(chart.rows, allCharts.find(item => item.id === chart.id).rows);
    assert.equal(typeof chart.note, 'string');
    assert.ok(chart.note.length > 8);
    for (const width of [360, 760]) {
      const instance = echarts.init(null, null, {renderer: 'svg', ssr: true, width, height: 380});
      try {
        instance.setOption(chart.option);
        const svg = instance.renderToSVGString();
        assert.ok(svg.startsWith('<svg'), chart.id);
        assert.ok(!/NaN|Infinity/.test(svg), chart.id + ' has non-finite coordinates');
        renderCount++;
      } finally {instance.dispose();}
    }
  }
}
const report = {passed: true, chart_count: allCharts.length, presentation_forms: [...new Set(allCharts.map(chart => chart.kind))],
  render_count: renderCount, widths: [360, 760], source_scopes: 1 + Object.keys(snapshot.summary.per_source).length,
  assertions: ['canonical_state_conservation', 'per_source_input_flow_conservation', 'global_only_statistics_invariant', 'formal_gauges_use_qualified_counts', 'finite_svg_coordinates'],
  scope: 'offline_ECharts_SVG_models_not_browser_UI_validation'};
if (process.argv[3]) fs.writeFileSync(process.argv[3], JSON.stringify(report, null, 2) + '\n');
console.log(JSON.stringify(report));
