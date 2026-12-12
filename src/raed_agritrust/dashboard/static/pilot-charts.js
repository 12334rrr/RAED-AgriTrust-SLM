import {link, node, wrapTable} from './shell.js';

const gradeNames = {measured: '实测', pilot: '试运行', historical: '历史口径', unmet: '未达成'};

export function action(text, callback, className = 'button subtle') {
  const button = node('button', text, className);
  button.type = 'button';
  button.addEventListener('click', callback);
  return button;
}

export function save(name, content, mime) {
  const blob = URL.createObjectURL(new Blob([content], {type: mime}));
  const anchor = link(blob, '');
  anchor.download = name;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(blob), 1000);
}

export function csv(rows) {
  const encode = value => {
    const text = String(value ?? '');
    return '"' + (typeof value === 'string' && /^[=+\-@\t\r]/.test(text) ? "'" + text : text).replaceAll('"', '""') + '"';
  };
  return '\ufeff' + rows.map(row => row.map(encode).join(',')).join('\r\n');
}

export function chartCard({id, title, data, source, note, options, rows, hasData = true}) {
  const panel = node('section', '', 'table-panel pilot-chart');
  const date = data.source_date || data.generated_at.slice(0, 10);
  panel.dataset.pilotChart = id;
  panel.append(node('h3', title), node('p', note, 'chart-note'));
  const host = node('div', '', 'pilot-canvas');
  host.setAttribute('role', 'img');
  host.setAttribute('aria-label', title);
  const dateLabel = node('p', `${source} · ${date}`, 'chart-note');
  panel.append(host, dateLabel);
  if (data.evidence) dateLabel.append(' · ', link(data.evidence.url, '查看统计口径', 'text-button'));
  let instance;
  const exportCsv = action('导出 CSV', () => save(id + '-' + date + '.csv', csv(rows), 'text/csv;charset=utf-8'));
  const exportPng = action('导出 PNG', () => {
    const url = instance?.getDataURL({type: 'png', pixelRatio: 2, backgroundColor: token('--surface')});
    if (!url) return;
    const output = link(url, '');
    output.download = id + '-' + date + '.png';
    document.body.append(output);
    output.click();
    output.remove();
  });
  exportPng.disabled = true;
  exportCsv.disabled = !hasData;
  const controls = node('div', '', 'page-buttons');
  const table = node('table');
  table.setAttribute('aria-label', title + '数据表');
  const [headers, ...records] = rows;
  const header = table.createTHead().insertRow();
  for (const field of headers) {
    const cell = node('th', field);
    cell.scope = 'col';
    header.append(cell);
  }
  const body = table.createTBody();
  for (const row of records) {
    const tr = body.insertRow();
    const grade = row[headers.indexOf('等级')];
    const evidence = row[headers.indexOf('证据')];
    for (const [i, field] of row.entries()) {
      const cell = tr.insertCell();
      if (headers[i] === '等级' && evidence) {
        const badge = link(evidence, gradeNames[field] || field, 'grade-badge');
        badge.dataset.grade = field;
        cell.append(badge);
      } else if (headers[i] === '证据' && evidence) cell.append(link(evidence, '查看证据'));
      else cell.textContent = field ?? '未测';
    }
  }
  panel.append(table);
  wrapTable(table);
  const tableBox = table.parentElement;
  tableBox.hidden = true;
  const toggle = action('查看数据表', () => {
    tableBox.hidden = !tableBox.hidden;
    host.hidden = !tableBox.hidden;
    toggle.textContent = tableBox.hidden ? '查看数据表' : '查看图表';
    toggle.setAttribute('aria-pressed', String(!tableBox.hidden));
  });
  toggle.setAttribute('aria-pressed', 'false');
  controls.append(toggle, exportCsv, exportPng);
  if (!hasData) controls.append(node('span', '暂无样本记录可供导出。'));
  panel.append(controls);
  let wasConnected = false;

  function token(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  const resize = new ResizeObserver(() => {
    if (!host.clientWidth || !host.clientHeight) return;
    if (!window.echarts) {
      host.textContent = '本地图表组件暂不可用。可查看本页数据表。';
      resize.disconnect();
      return;
    }
    if (instance) {
      instance.resize();
      return;
    }
    try {
      instance = window.echarts.init(host);
      const colors = ['--chart-1', '--chart-2', '--chart-3', '--chart-4'].map(token);
      instance.setOption({
        animation: false, color: colors,
        textStyle: {color: token('--ink')},
        tooltip: {trigger: 'axis', confine: true, renderMode: 'richText'},
        grid: {left: 100, right: 24, top: 22, bottom: 48},
        ...options({colors, target: token('--pilot-target'), gap: token('--pilot-gap')}),
      });
      exportPng.disabled = !hasData;
    } catch {
      instance?.dispose();
      instance = null;
      host.textContent = '当前统计图表无法绘制。可查看本页数据表。';
      resize.disconnect();
    }
  });
  // Observe the card only once it enters the document. Tear down when its page is replaced.
  resize.observe(host);
  const lifetime = new MutationObserver(() => {
    if (panel.isConnected) {wasConnected = true; return;}
    if (!wasConnected) return;
    resize.disconnect();
    instance?.dispose();
    lifetime.disconnect();
  });
  lifetime.observe(document.getElementById('pilotContent'), {childList: true, subtree: true});
  return panel;
}

const value = {type: 'value'};
const categories = labels => ({type: 'category', data: labels, axisLabel: {interval: 0, width: 90, overflow: 'truncate'}});
const bars = values => ({type: 'bar', data: values, barMaxWidth: 22});
const records = values => [['指标', '值', '单位', '等级', '证据'], ...values.map(row => [
  row.label, row.value, row.unit, row.grade, row.evidence?.url,
])];

export function chartsFor(name, data) {
  const metrics = data.rows?.filter(row => ['R1', 'R3', 'R4', 'R5'].includes(row.id));
  const chart = (id, title, note, options, rows, hasData, source = '本机试运营', facts = data) =>
    chartCard({id: 'pilot-' + id, title, data: facts, source, note, options, rows, hasData});
  switch (name) {
    case 'overview':
      return [
        chart('metrics', '技术指标数量进度', '目标线表示数量目标。单卡推理按实测验收，数量进度待测。',
          ({target}) => ({
            xAxis: {...value, max: 1.05, axisLabel: {formatter: v => Math.round(v * 100) + '%'}},
            yAxis: categories(metrics.map(row => row.id)),
            series: [{...bars(metrics.map(row => row.progress ?? '-')), showBackground: true,
              backgroundStyle: {color: target, opacity: 0.18},
              markLine: {silent: true, symbol: 'none', data: [{xAxis: 1}], label: {show: false}}}],
          }), [['指标', '当前', '数量目标', '数量进度', '等级', '证据'], ...metrics.map(row =>
            [row.id, row.current, row.numeric_target ?? row.target, row.progress, row.grade, row.evidence.url])]),
        chart('milestones', '计划里程碑', '起止月份相对于计划起点，当前工程工作对应数据与检索阶段。',
          ({colors}) => ({
            xAxis: {...value, name: '月'}, yAxis: categories(data.milestones.map(row => row[0])),
            series: [{...bars(data.milestones.map(row => row[1] - 1)), stack: 'plan', itemStyle: {opacity: 0}, tooltip: {show: false}},
              {...bars(data.milestones.map(row => ({value: row[2] - row[1] + 1,
                itemStyle: {color: row[0] === data.stage ? colors[0] : colors[1]}}))), stack: 'plan'}],
          }), [['阶段', '起月', '止月', '等级', '证据'], ...data.milestones.map(row => [...row, 'pilot', data.plan_evidence.url])],
          true, '研究计划'),
      ];
    case 'knowledge':
      return [chart('kb-composition', '知识资产构成', '参考卡片、食品版本记录与统计观测使用各自的数量口径。横轴使用对数刻度。',
        () => ({
          xAxis: {type: 'log', min: 1}, yAxis: categories(data.metrics.slice(0, 3).map(row => row.label)),
          series: [bars(data.metrics.slice(0, 3).map(row => row.value || '-'))],
        }), records(data.metrics.slice(0, 3)), data.metrics.slice(0, 3).some(row => row.value > 0))];
    case 'distill':
      return [chart('distill-funnel', '三重过滤漏斗', '等待首批样本。阴影表示过滤流程结构。',
        ({target}) => ({
          tooltip: {show: false}, series: [{
            type: 'funnel', left: '12%', width: '76%', sort: 'none', label: {show: true, formatter: '{b}'},
            data: data.funnel.map((row, i) => ({name: row.label, value: data.funnel.length - i,
              itemStyle: {color: target, opacity: 0.25}})),
          }],
        }), [['阶段', '输入', '通过', '拒绝', '等级', '证据'], ...data.funnel.map(row =>
          [row.label, row.input, row.passed, row.rejected, 'unmet', data.evidence.url])], data.funnel.some(row => row.input))];
    case 'eval':
      return [
        chart('eval-dims', '幻觉维度正式题覆盖', '虚线为示意分配，正式验收按总量、维度覆盖和农药子集核对。',
          () => ({
            xAxis: {...value, max: data.illustrative_target * 1.1}, yAxis: categories(data.dimensions.map(row => row.label)),
            series: [{...bars(data.dimensions.map(row => row.value)), markLine: {silent: true, symbol: 'none',
              data: [{xAxis: data.illustrative_target}], label: {show: false}}}],
          }), records(data.dimensions)),
        chart('pesticide-waterfall', '农药来源准备与放行', '各环节统计单位不同，柱形独立读数。末项为已完成资格核对的标签。',
          ({colors}) => ({
            xAxis: value, yAxis: categories(data.pesticide.preparation.map(row => row.label)),
            series: [bars(data.pesticide.preparation.map(row => ({value: row.value, itemStyle: {
              color: row.grade === 'historical' ? colors[1] : colors[0],
            }})))],
          }), records(data.pesticide.preparation), true,
          data.pesticide.mounted ? '本机来源复核' : '历史来源复核', {...data, ...data.pesticide}),
      ];
    default: return [];
  }
}
