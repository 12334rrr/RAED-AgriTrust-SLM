// All values originate in the audited snapshot. Joint distributions are used
// only where the audit actually supplies them; global-only panels are labelled.
const visual = {
  brand: '#236b56', wheat: '#b9853e', soil: '#6f5a45', info: '#3e7187', danger: '#a53f35',
  violet: '#6c5e80', teal: '#397d7e', sand: '#9b7755', olive: '#667942',
  surface: '#ffffff', muted: '#eef3ec', border: '#dce5dd', ink: '#1f3128', text: '#52655a',
};
export const palette = [visual.brand, visual.wheat, visual.soil, visual.info, visual.danger,
  visual.violet, visual.teal, visual.sand, visual.olive];
export const stateNames = {content_candidate: '内容候选', needs_review: '待内容审核', rejected_content: '已拒绝', metadata_only: '仅题录', duplicate_content: '精确重复', duplicate_input: '输入重复', parse_failed: '解析失败'};
export const purposeNames = {download: '访问 / 下载', index: '咨询索引', train: '训练', distill: '蒸馏', redistribute: '再分发', external_teacher: '外部教师'};
export const langNames = {zh: '中文', en: '英语', bn: '孟加拉语', unknown: '未知', pt: '葡萄牙语', es: '西班牙语', nld: '荷兰语', de: '德语', swe: '瑞典语', pol: '波兰语', fr: '法语', ru: '俄语', tur: '土耳其语', ind: '印尼语', ukr: '乌克兰语'};
export const num = value => new Intl.NumberFormat('zh-CN', {maximumFractionDigits: 2}).format(value ?? 0);
export const compact = value => Math.abs(value) >= 1e6 ? `${(value / 1e6).toFixed(1)}百万` : Math.abs(value) >= 1e4 ? `${(value / 1e4).toFixed(1)}万` : num(value);
export const bytes = value => value >= 2 ** 30 ? `${(value / 2 ** 30).toFixed(2)} GiB` : value >= 2 ** 20 ? `${(value / 2 ** 20).toFixed(2)} MiB` : value >= 1024 ? `${(value / 1024).toFixed(1)} KiB` : `${num(value)} B`;
export const pct = (part, total) => total ? part / total * 100 : 0;
const sum = values => values.reduce((total, value) => total + value, 0);
const states = ['content_candidate', 'needs_review', 'rejected_content', 'metadata_only'];
const stateColors = [visual.brand, visual.wheat, visual.danger, visual.info];
const percent = value => `${num(value)}%`;
const language = code => langNames[code] || code;

export function languageTotals(sources) {
  const result = {};
  for (const item of sources) for (const [key, value] of Object.entries(item)) {
    if (key.startsWith('language:')) result[key.slice(9)] = (result[key.slice(9)] || 0) + value;
  }
  return result;
}

export function foldedTerms(signals) {
  const result = new Map();
  for (const [term, count] of Object.entries(signals)) {
    const key = term.normalize('NFKC').toLocaleLowerCase('en');
    result.set(key, (result.get(key) || 0) + count);
  }
  return [...result].sort((a, b) => b[1] - a[1]);
}

export function baseOption() {
  return {color: palette, animation: false, textStyle: {fontFamily: '"PingFang SC","Microsoft YaHei","Noto Sans SC",system-ui,sans-serif', fontSize: 11, color: visual.text},
    aria: {enabled: true, decal: {show: false}},
    tooltip: {trigger: 'item', renderMode: 'richText', confine: true, backgroundColor: visual.surface, borderColor: visual.border, textStyle: {color: visual.ink}},
    legend: {type: 'scroll', top: 0, textStyle: {fontSize: 11, color: visual.text}}};
}

function axes(labels, horizontal = false, unit = '') {
  const category = {type: 'category', data: labels, axisLine: {lineStyle: {color: visual.border}}, axisTick: {show: false}, axisLabel: {fontSize: 11, interval: 0}};
  const value = {type: 'value', name: unit, splitLine: {lineStyle: {color: visual.muted}}, axisLabel: {formatter: compact, fontSize: 11}};
  return {grid: {left: horizontal ? 115 : 62, right: 25, top: 50, bottom: 62}, xAxis: horizontal ? value : category, yAxis: horizontal ? category : value,
    tooltip: {...baseOption().tooltip, trigger: 'axis', axisPointer: {type: 'shadow'}}};
}

function bars(labels, values, horizontal = false, unit = '条') {
  return {...axes(labels, horizontal, unit), legend: {show: false}, series: [{type: 'bar', data: values, barMaxWidth: 28,
    itemStyle: {borderRadius: horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]}, label: {show: true, position: horizontal ? 'right' : 'top', formatter: p => compact(p.value), color: visual.text, fontSize: 11}}]};
}

function donut(entries, rose = false) {
  return {legend: {type: 'scroll', bottom: 0, top: null, textStyle: {fontSize: 11}}, series: [{type: 'pie', radius: rose ? ['15%', '69%'] : ['47%', '72%'],
    center: ['50%', '43%'], roseType: rose ? 'radius' : undefined, avoidLabelOverlap: true,
    itemStyle: {borderColor: visual.surface, borderWidth: 3, borderRadius: 3},
    label: {formatter: '{b}\n{d}%', fontSize: 11, color: visual.text}, data: entries.map(([name, value]) => ({name, value}))}]};
}

function tree(entries) {
  return {legend: {show: false}, series: [{type: 'treemap', data: entries, left: 0, right: 0, top: 10, bottom: 25, roam: false,
    breadcrumb: {bottom: 0, itemStyle: {color: visual.brand}}, label: {show: true, formatter: p => `${p.name}\n${compact(p.value)}`, fontSize: 11},
    upperLabel: {show: true, height: 25}, itemStyle: {borderColor: visual.surface, borderWidth: 3, gapWidth: 3}, levels: [{itemStyle: {borderWidth: 0}}, {colorSaturation: [.2, .6]}]}]};
}

function heat(xLabels, yLabels, values, maximum, formatter = num) {
  return {...axes(xLabels), grid: {left: 105, right: 45, top: 25, bottom: 78},
    xAxis: {type: 'category', data: xLabels, axisLabel: {fontSize: 11, interval: 0, rotate: xLabels.length > 6 ? 25 : 0}, axisLine: {show: false}, axisTick: {show: false}},
    yAxis: {type: 'category', data: yLabels, axisLabel: {fontSize: 11}, axisLine: {show: false}, axisTick: {show: false}},
    tooltip: {...baseOption().tooltip, trigger: 'item', formatter: p => `${yLabels[p.value[1]]} · ${xLabels[p.value[0]]}\n${formatter(p.value[2])}`},
    visualMap: {min: 0, max: maximum || 1, calculable: true, orient: 'horizontal', left: 'center', bottom: 2, itemWidth: 12, itemHeight: 140,
      inRange: {color: [visual.border, visual.text, visual.text, visual.text]}, textStyle: {fontSize: 11}},
    series: [{type: 'heatmap', data: values, label: {show: xLabels.length <= 8, formatter: p => formatter(p.value[2]), fontSize: 11}, itemStyle: {borderColor: visual.surface, borderWidth: 2}}]};
}

function observedLine(points, field, transform = x => x) {
  const data = [];
  let previous;
  for (const point of points) {
    const time = Date.parse(point.at);
    if (previous && (time - previous.time > 90000 || point.pid !== previous.pid)) data.push([previous.time + 1, null]);
    const value = typeof field === 'function' ? field(point) : point[field];
    data.push([time, value == null ? null : transform(value)]);
    previous = {time, pid: point.pid};
  }
  return data;
}

export const rawTypeNames = {json: 'JSON / JSONL', xml: 'XML / RDF', web: '网页', table: '表格',
  document: '文档', image: '图片', archive: '归档', text: '文本与许可', code: '代码与配置', other: '其他'};

export function buildRawCharts(inventory, family = '') {
  if (!inventory?.files) return [];
  const groups = Object.values(inventory.groups).filter(group => !family || group.name === family);
  const scope = family ? '本机原始库存 · ' + family : '本机原始库存';
  const result = [];
  const add = (id, section, title, note, entries, unit, filterField = '') => {
    if (!entries.length) return;
    const sorted = [...entries].sort((a, b) => b[1] - a[1]);
    const visible = sorted.slice(0, 10).reverse();
    const option = {...baseOption(), ...bars(visible.map(row => row[0]), visible.map(row => row[1]), true, unit)};
    option.grid = {...option.grid, left: 108, right: 56, top: 30, bottom: 32};
    option.yAxis.axisLabel = {...option.yAxis.axisLabel, width: 95, overflow: 'truncate'};
    option.tooltip = {...option.tooltip, valueFormatter: unit === '字节' ? bytes : num};
    if (unit === '字节') {
      const gib = value => num(value / 2 ** 30);
      option.xAxis.name = 'GiB';
      option.xAxis.nameLocation = 'middle';
      option.xAxis.nameGap = 22;
      option.xAxis.axisLabel.formatter = gib;
      option.series[0].label.formatter = p => gib(p.value);
    }
    result.push({id, section, title, note, scope, kind: '横向条形图', option,
      rows: sorted.map(([类别, 数值]) => ({类别, [unit]: 数值})),
      wide: sorted.length > 5, filterField, family});
  };
  const addDonut = (id, section, title, note, entries) => {
    if (!entries.some(([, count]) => count > 0)) return;
    result.push({id, section, title, note, scope, kind: '环形图',
      option: {...baseOption(), ...donut(entries.filter(([, count]) => count > 0))},
      rows: entries.map(([类别, 文件数]) => ({类别, 文件数}))});
  };
  const selected = family && groups[0];
  const types = family ? Object.entries(selected?.types ?? {}) : inventory.types;
  const typeBytes = family ? Object.entries(selected?.type_bytes ?? {}) : inventory.type_bytes;
  const images = family ? Object.entries(selected?.image_formats ?? {}) : inventory.image_formats;
  const fileTypes = entries => (entries || []).map(([type, count]) => [rawTypeNames[type] || type, count]);
  add('raw-family', 'overview', '各来源的原始文件数', '图中显示前 10 项，数据表包含全部来源。点击条形进入原始文件筛选。',
    groups.map(group => [group.name, group.files]), '文件数', 'family');
  add('raw-volume', 'storage', '各来源的库存容量', '容量按本机原件实际字节统计，归档对象按落盘文件计。',
    groups.map(group => [group.name, group.bytes]), '字节', 'family');
  add('raw-types', 'sources', '原始文件类型分布', '每个文件按扩展名归类。点击条形查看相应类型的原件。',
    fileTypes(types), '文件数', 'type');
  add('raw-type-bytes', 'storage', '不同文件类型占用容量', '容量单位为实际字节。点击条形查看对应类型的原件。',
    fileTypes(typeBytes), '字节', 'type');
  addDonut('raw-image-formats', 'sources', '本机图片格式分布', '按图片扩展名和落盘数量统计。在原始文件页可筛选图片并查看文件信息。', images || []);
  const previewCount = sum(groups.map(group => group.previewable || 0));
  addDonut('raw-preview-coverage', 'overview', '原始内容预览覆盖', '每个文件按当前登记的展示范围统计。',
    [['内容预览', previewCount], ['文件信息', sum(groups.map(group => group.files)) - previewCount]]);
  add('raw-preview-by-family', 'quality', '按来源查看可预览文件', '仅统计已登记可展示内容的原件。点击条形查看该来源。',
    groups.filter(group => group.previewable > 0).map(group => [group.name, group.previewable]), '文件数', 'family');
  add('raw-checks', 'quality', '本机原件核验状态', '核验状态描述落盘和登记情况，不代表知识片段或正式验收。',
    [['已核验', sum(groups.map(group => group.verified || 0))], ['历史登记', sum(groups.map(group => group.historical || 0))],
     ['待核验', sum(groups.map(group => group.unverified || 0))]], '文件数');
  return result;
}

export function buildCharts(snapshot, selectedSource = '') {
  const s = snapshot.summary, a = snapshot.audit, f = snapshot.files;
  const historical = snapshot.files === undefined;
  const all = Object.entries(s.per_source).map(([name, item]) => ({name, ...item}));
  const selected = selectedSource ? all.filter(item => item.name === selectedSource) : all;
  const scope = selectedSource || '全部来源';
  const totals = field => sum(selected.map(item => item[field] || 0));
  const charts = [];
  const add = (id, section, title, kind, note, option, rows, full = false, wide = false) => {
    if (historical && !rows.length) return;
    const label = full ? '全量快照' : scope;
    charts.push({id, section, title, kind, note,
      scope: historical ? `历史 · ${snapshot.run.client_date} · ${label}` : label,
      exportRun: snapshot.run_id, option: {...baseOption(), ...option}, rows, wide});
  };
  const sourceRows = all.map(item => ({来源: item.name, 原始输入: item.input_records, 规范记录: item.canonical_records, 候选片段: item.candidate_unique_chunks || 0}));
  const canonical = totals('canonical_records');
  const canonicalEntries = states.map(state => [stateNames[state], totals(state)]).filter(([, value]) => value > 0);
  add('source-volume', 'overview', '来源规模与候选片段', '分组柱状图', '原始输入、规范记录和片段各有独立计数口径，不能相加。点击来源柱可筛选。',
    {...axes(selected.map(item => item.name)), xAxis: {...axes(selected.map(item => item.name)).xAxis, axisLabel: {rotate: 20, fontSize: 11, interval: 0}},
      series: [['原始输入', 'input_records'], ['规范记录', 'canonical_records'], ['候选片段', 'candidate_unique_chunks']].map(([name, field]) => ({name, type: 'bar', barMaxWidth: 15, data: selected.map(item => item[field] || 0)}))}, selected.map(item => sourceRows.find(row => row.来源 === item.name)), false, true);
  add('canonical-states', 'overview', '规范记录的质量状态', '环形图', '四种状态互斥，分母为规范记录；仅题录不等于可训练正文。',
    {...donut(canonicalEntries), series: [{...donut(canonicalEntries).series[0], data: states.filter(key => totals(key) > 0).map(key => ({name: stateNames[key], value: totals(key), itemStyle: {color: stateColors[states.indexOf(key)]}}))}],
      graphic: [{type: 'text', left: 'center', top: '37%', style: {text: compact(canonical), fill: visual.text, fontSize: 23, fontWeight: 600}}]}, canonicalEntries.map(([状态, 数量]) => ({状态, 数量})));
  const terminalStates = Object.keys(s.validation.input_terminal_states);
  const sankeySources = selected.map(item => ({name: item.name}));
  const sankeyLinks = [];
  for (const item of selected) {
    sankeyLinks.push({source: '原始输入', target: item.name, value: item.input_records});
    for (const state of terminalStates) if (item[`input_terminal:${state}`]) sankeyLinks.push({source: item.name, target: stateNames[state], value: item[`input_terminal:${state}`]});
  }
  add('input-flow', 'overview', '原始输入去向', '桑基图', '所有连线均以原始输入条目计；终态互斥且守恒。悬停可查看数量。',
    {legend: {show: false}, series: [{type: 'sankey', left: 10, right: 115, top: 10, bottom: 10, nodeWidth: 13, nodeGap: 13, draggable: false,
      data: [{name: '原始输入'}, ...sankeySources, ...terminalStates.filter(state => selected.some(item => item[`input_terminal:${state}`])).map(state => ({name: stateNames[state]}))],
      links: sankeyLinks, lineStyle: {color: 'source', opacity: .22, curveness: .5}, emphasis: {focus: 'adjacency'}, label: {fontSize: 11}, layoutIterations: 40}]},
    sankeyLinks.map(item => ({起点: item.source, 终点: item.target, 原始输入条数: item.value})), false, true);
  const split = Object.entries(a.split_family_distribution || {}).map(([name, value]) =>
    [name, typeof value === 'object' && value !== null ? value.source_families : value]);
  add('family-splits', 'overview', '来源族拆分', '环形图', '这是来源族数量，分母不是记录数。比例来自实测，未替换成配置中的 90 / 5 / 5。',
    donut(split.map(([name, value]) => [{train: '训练族', dev: '开发族', test: '测试族'}[name] || name, value])), split.map(([拆分, 来源族数]) => ({拆分, 来源族数})), true);

  const ordered = [...all].sort((x, y) => y.input_records - x.input_records);
  add('source-treemap', 'sources', '来源占比', '矩形树图', '面积按原始输入条数计算；小来源仍可通过数据表查看。',
    tree(selected.map(item => ({name: item.name, value: item.input_records}))), selected.map(item => ({来源: item.name, 原始输入: item.input_records})));
  add('source-sunburst', 'sources', '来源与质量层级', '旭日图', '内圈是来源，外圈是规范记录的互斥质量状态。点击扇区下钻，中心返回。',
    {legend: {show: false}, series: [{type: 'sunburst', radius: ['10%', '89%'], sort: null, emphasis: {focus: 'ancestor'}, label: {fontSize: 11, rotate: 'radial'},
      data: selected.map(item => ({name: item.name, value: item.canonical_records, children: states.filter(key => item[key]).map((key, index) => ({name: stateNames[key], value: item[key], itemStyle: {color: stateColors[states.indexOf(key)]}}))}))}]},
    selected.flatMap(item => states.map(状态 => ({来源: item.name, 状态: stateNames[状态], 规范记录: item[状态] || 0}))));
  add('source-quality-stack', 'sources', '每个来源的质量构成', '百分比堆叠条形图', '每根条的分母为该来源规范记录；悬停显示比例。',
    {...axes(selected.map(item => item.name), true, '%'), xAxis: {...axes([], true).xAxis, max: 100, axisLabel: {formatter: percent}}, color: stateColors,
      series: states.map(key => ({name: stateNames[key], type: 'bar', stack: 'state', data: selected.map(item => pct(item[key] || 0, item.canonical_records)), barMaxWidth: 23}))},
    selected.flatMap(item => states.map(key => ({来源: item.name, 状态: stateNames[key], 数量: item[key] || 0, 百分比: pct(item[key] || 0, item.canonical_records)}))));
  let cumulative = 0;
  const pareto = ordered.map(item => {cumulative += item.input_records; return pct(cumulative, sum(all.map(item => item.input_records)));});
  add('source-pareto', 'sources', '来源集中程度', '帕累托图', '按全部来源的输入数量降序；折线表示累计占比。该比较固定使用全量来源。',
    {...axes(ordered.map(item => item.name)), xAxis: {...axes(ordered.map(item => item.name)).xAxis, axisLabel: {rotate: 20, fontSize: 11, interval: 0}},
      yAxis: [{type: 'value', axisLabel: {formatter: compact}, splitLine: {lineStyle: {color: visual.muted}}}, {type: 'value', min: 0, max: 100, axisLabel: {formatter: v => `${v}%`}, splitLine: {show: false}}],
      series: [{name: '输入条数', type: 'bar', data: ordered.map(item => item.input_records), barMaxWidth: 25}, {name: '累计占比', type: 'line', yAxisIndex: 1, data: pareto, lineStyle: {color: visual.wheat}, itemStyle: {color: visual.wheat}}]},
    ordered.map((item, i) => ({来源: item.name, 输入条数: item.input_records, 累计占比百分比: pareto[i]})), true);
  add('source-bubbles', 'sources', '解析产率与内容候选比例', '气泡散点图', '横轴：解析成功 / 输入；纵轴：内容候选 / 规范记录。气泡大小随规范记录数变化，最小气泡保留可见尺寸。',
    {grid: {left: 62, right: 35, top: 20, bottom: 70}, xAxis: {type: 'value', min: 0, max: 105, name: '解析成功率 %', nameLocation: 'middle', nameGap: 30},
      yAxis: {type: 'value', min: 0, max: 100, name: '内容候选比例 %'}, legend: {show: false},
      tooltip: {...baseOption().tooltip, formatter: p => `${p.name}\n解析成功：${percent(p.value[0])}\n内容候选：${percent(p.value[1])}\n规范记录：${num(p.value[2])}`},
      series: selected.map((item, i) => ({type: 'scatter', name: item.name, symbolSize: Math.max(12, Math.sqrt(item.canonical_records / Math.max(...all.map(r => r.canonical_records))) * 100),
        itemStyle: {color: palette[i % palette.length], opacity: .65}, label: {show: true, formatter: item.name, position: 'top', fontSize: 11},
        data: [{name: item.name, value: [pct(item.parsed_success, item.input_records), pct(item.content_candidate || 0, item.canonical_records), item.canonical_records]}]}))},
    selected.map(item => ({来源: item.name, 解析成功率: pct(item.parsed_success, item.input_records), 内容候选比例: pct(item.content_candidate || 0, item.canonical_records), 规范记录: item.canonical_records})));
  const parallelFields = [['解析成功', item => pct(item.parsed_success, item.input_records)], ['内容候选', item => pct(item.content_candidate || 0, item.canonical_records)],
    ['精确保留', item => pct(item.deduplicated_records, item.canonical_records)], ['高风险信号', item => pct(item.high_risk || 0, item.canonical_records)], ['待内容审核', item => pct(item.needs_review || 0, item.canonical_records)]];
  add('source-parallel', 'sources', '来源处理特征对照', '平行坐标图', '数值均为百分比；解析轴分母为输入，其余轴为规范记录。高风险与待审是规则信号，不是质量分数。拖动坐标轴可刷选。',
    {parallel: {left: 55, right: 45, top: 50, bottom: 40}, parallelAxis: parallelFields.map(([name], dim) => ({dim, name, min: 0, max: 100, nameTextStyle: {fontSize: 11}})),
      series: selected.map((item, i) => ({name: item.name, type: 'parallel', lineStyle: {width: 2, opacity: .65, color: palette[i]}, data: [parallelFields.map(([, fn]) => fn(item))]}))},
    selected.map(item => Object.fromEntries([['来源', item.name], ...parallelFields.map(([name, fn]) => [name + '百分比', fn(item)])])));
  const terminalHeat = selected.flatMap((item, y) => terminalStates.map((state, x) => [x, y, pct(item[`input_terminal:${state}`] || 0, item.input_records)]));
  add('source-terminal-heat', 'sources', '来源 × 输入终态', '热力图', '单元格为该来源原始输入中此终态所占百分比，每行合计 100%。',
    heat(terminalStates.map(key => stateNames[key]), selected.map(item => item.name), terminalHeat, 100, v => `${v.toFixed(1)}%`),
    selected.flatMap(item => terminalStates.map(key => ({来源: item.name, 输入终态: stateNames[key], 条数: item[`input_terminal:${key}`] || 0, 百分比: pct(item[`input_terminal:${key}`] || 0, item.input_records)}))), false, true);

  const langs = Object.entries(languageTotals(selected)).sort((x, y) => y[1] - x[1]);
  const topLangs = [...langs.slice(0, 7), ...(langs.length > 7 ? [['其余语种', sum(langs.slice(7).map(item => item[1]))]] : [])];
  add('languages', 'content', '语言构成', '环形图', '按规范记录计；未知语种保留为独立项。前七项以外合并为其余语种。',
    donut(topLangs.map(([name, value]) => [language(name), value])), langs.map(([语种, 规范记录]) => ({语种, 规范记录})));
  const langColumns = ['zh', 'en', 'bn', 'unknown', 'other'];
  const langValue = (item, code) => code === 'other' ? sum(Object.entries(item).filter(([key]) => key.startsWith('language:') && !langColumns.includes(key.slice(9))).map(([, value]) => value)) : item[`language:${code}`] || 0;
  const langHeat = selected.flatMap((item, y) => langColumns.map((code, x) => [x, y, pct(langValue(item, code), item.canonical_records)]));
  add('language-heat', 'content', '来源 × 语种', '热力图', '每行分母为该来源规范记录；其他语种归为一列。',
    heat(langColumns.map(code => code === 'other' ? '其他' : language(code)), selected.map(item => item.name), langHeat, 100, v => `${v.toFixed(1)}%`),
    selected.flatMap(item => langColumns.map(code => ({来源: item.name, 语种: code, 条数: langValue(item, code), 百分比: pct(langValue(item, code), item.canonical_records)}))));
  const radarSources = selectedSource ? selected : all.filter(item => ['AGRIS-ODS', 'Mxode', 'KrishokChat'].includes(item.name));
  add('language-radar', 'content', '语言画像对照', '雷达图', '各轴都是语言占比，没有人为评分；默认比较三个主要语言不同的来源。',
    {radar: {center: ['50%', '56%'], radius: '62%', indicator: langColumns.map(code => ({name: code === 'other' ? '其他语种' : language(code), max: 100})), axisName: {fontSize: 11}},
      series: [{type: 'radar', data: radarSources.map(item => ({name: item.name, value: langColumns.map(code => pct(langValue(item, code), item.canonical_records)), areaStyle: {opacity: .1}}))}]},
    radarSources.map(item => Object.fromEntries([['来源', item.name], ...langColumns.map(code => [code + '百分比', pct(langValue(item, code), item.canonical_records)])])));
  const graphLanguages = ['zh', 'en', 'bn', 'other'];
  const graphNodes = [...selected.map(item => ({id: 'source:' + item.name, name: item.name, category: 0, symbolSize: 27})), ...graphLanguages.map(code => ({id: 'language:' + code, name: code === 'other' ? '其他 / 未知' : language(code), category: 1, symbolSize: 40}))];
  const graphLinks = selected.flatMap(item => graphLanguages.map(code => ({source: 'source:' + item.name, target: 'language:' + code,
    value: code === 'other' ? item.canonical_records - sum(['zh', 'en', 'bn'].map(k => item['language:' + k] || 0)) : item['language:' + code] || 0}))).filter(item => item.value > 0);
  add('language-network', 'content', '来源与语种关联', '关系网络图', '连线为实际语种记录数；线宽仅用于区分量级。可拖动、缩放及高亮关联节点。',
    {legend: {show: false}, tooltip: {...baseOption().tooltip, formatter: p => p.dataType === 'edge' ? `${p.data.source.slice(7)} → ${p.data.target.slice(9)}\n${num(p.value)} 条` : p.name},
      series: [{type: 'graph', layout: 'circular', data: graphNodes, links: graphLinks.map(item => ({...item, lineStyle: {width: Math.max(1, Math.log10(item.value) / 1.5)}})),
        categories: [{name: '来源'}, {name: '语言'}], roam: true, label: {show: true, fontSize: 11, position: 'right'}, edgeSymbol: ['none', 'arrow'], edgeSymbolSize: 5,
        lineStyle: {opacity: .3, curveness: .14}, emphasis: {focus: 'adjacency'}, circular: {rotateLabel: false}}]}, graphLinks.map(item => ({来源: item.source.slice(7), 语种: item.target.slice(9), 记录数: item.value})));
  const lengthOrder = ['0-24', '25-199', '200-1199', '1200-1999', '2000-7999', '8000+'];
  add('character-lengths', 'content', '正文字符长度区间', '区间柱状图', '单位是字符，未使用模型 tokenizer。区间宽度不同，此图展示条数，不是概率密度。',
    bars(lengthOrder, lengthOrder.map(key => s.distributions.character_lengths[key] || 0)), lengthOrder.map(区间 => ({区间, 规范记录: s.distributions.character_lengths[区间] || 0})), true);
  const years = Object.entries(s.distributions.publication_years).filter(([year]) => /^\d{4}$/.test(year)).map(([year, value]) => [Number(year), value]).sort((x, y) => x[0] - y[0]);
  add('publication-years', 'content', '出版年份分布', '面积折线图', `年份标签可重叠；未知年份 ${num(s.distributions.publication_years.unknown || 0)} 条单独保留。晚于运行年份的标签需要审核。`,
    {grid: {left: 62, right: 30, top: 20, bottom: 70}, xAxis: {type: 'value', min: 'dataMin', max: 'dataMax', axisLabel: {formatter: v => String(Math.round(v))}}, yAxis: {type: 'value', axisLabel: {formatter: compact}},
      dataZoom: [{type: 'inside'}, {type: 'slider', bottom: 0, height: 20, start: 60, end: 100}], legend: {show: false},
      tooltip: {...baseOption().tooltip, formatter: p => `${p.value[0]} 年\n${num(p.value[1])} 个年份标签`},
      series: [{type: 'line', data: years.map(item => ({value: item, itemStyle: {color: item[0] > Number(snapshot.run.client_date.slice(0, 4)) ? visual.danger : palette[0]}})), symbolSize: 4, areaStyle: {opacity: .13}, lineStyle: {width: 2}}]},
    years.map(([年份, 标签次数]) => ({年份, 标签次数})), true, true);
  const decades = [...new Set(years.map(([year]) => Math.floor(year / 10) * 10))];
  add('publication-heat', 'content', '年份的十年视图', '热力图', '横轴为年份个位数、纵轴为十年段；有数据的年份标签按原始审计累计，缺项显示为 0。',
    heat(Array.from({length: 10}, (_, i) => String(i)), decades.map(value => `${value} 年代`), years.map(([year, value]) => [year % 10, decades.indexOf(Math.floor(year / 10) * 10), value]), Math.max(...years.map(item => item[1]))),
    years.map(([年份, 标签次数]) => ({年份, 标签次数})), true);
  const terms = foldedTerms(s.distributions.domain_signals);
  add('domain-terms', 'content', '农业领域词信号', '横向条形图', '展示前 15 个词；仅合并 NFKC 与大小写变体，不合并翻译或同义词。信号可重叠，不能当作唯一领域文档数。',
    {...bars(terms.slice(0, 15).map(item => item[0]).reverse(), terms.slice(0, 15).map(item => item[1]).reverse(), true, '信号次数'), grid: {left: 105, right: 65, top: 15, bottom: 35}},
    terms.map(([词项, 信号次数]) => ({词项, 信号次数})), true);
  add('domain-treemap', 'content', '领域信号的相对体量', '矩形树图', '面积按词信号次数计算，不表示互斥学科占比。前 35 个词可点击下钻或查看完整表。',
    tree(terms.slice(0, 35).map(([name, value]) => ({name, value}))), terms.map(([词项, 信号次数]) => ({词项, 信号次数})), true);
  const fields = [['作物字段', s.distributions.crop_slots], ['地区字段', s.distributions.region_slots]];
  add('field-completeness', 'content', '作物与地区字段完整性', '百分比条形图', '上游明确提供才算已知。未知字段未推断填充；没有可信坐标，因此当前不绘制地理地图。',
    {...axes(fields.map(item => item[0]), true, '%'), xAxis: {...axes([], true).xAxis, max: 100, axisLabel: {formatter: percent}},
      series: ['upstream_provided', 'unknown'].map((key, index) => ({name: index ? '未知' : '上游提供', type: 'bar', stack: 'fields', data: fields.map(([, value]) => pct(value[key], sum(Object.values(value)))), barMaxWidth: 32}))},
    fields.flatMap(([字段, values]) => Object.entries(values).map(([状态, 记录数]) => ({字段, 状态, 记录数}))), true);
  const classes = {bibliographic_metadata: '题录', research_abstract: '研究摘要', unreviewed_web_document: '待审网页', unverified_qa: '未经验证的 QA'};
  add('evidence-classes', 'content', '材料类型分布', '南丁格尔玫瑰图', '材料类型来自上游来源分类，研究摘要不是专家认可，QA 也尚未验证。',
    donut(Object.entries(s.distributions.authority_levels).map(([key, value]) => [classes[key] || key, value]), true),
    Object.entries(s.distributions.authority_levels).map(([类型, 记录数]) => ({类型: classes[类型] || 类型, 记录数})), true);

  const representatives = totals('deduplicated_records'), duplicates = canonical - representatives;
  add('dedup-waterfall', 'quality', '精确正文去重前后', '瀑布图', '所有状态一起参与精确去重；代表记录仍包含题录、拒绝和待审数据。不是有效知识片段数。',
    {...axes(['规范记录', '重复折叠', '代表记录']), legend: {show: false},
      series: [{type: 'bar', stack: 'waterfall', itemStyle: {color: 'transparent'}, emphasis: {disabled: true}, data: [0, representatives, 0]},
        {type: 'bar', name: '规范记录', stack: 'waterfall', data: [canonical, {value: duplicates, itemStyle: {color: visual.wheat}}, representatives], barMaxWidth: 58,
          label: {show: true, position: 'top', formatter: p => `${p.dataIndex === 1 ? '−' : ''}${num(p.value)}`, fontSize: 11}}]},
    [{步骤: '规范记录', 记录数: canonical}, {步骤: '折叠精确重复', 记录数: -duplicates}, {步骤: '代表记录', 记录数: representatives}]);
  const near = s.near_duplicate;
  const nearPairs = [['已验证候选对', near.verified_pairs], ['近重复关联', near.near_links], ['条件差异保护', near.protected_condition_mismatch], ['溢出候选桶', near.overflow_buckets], ['超大待审对', near.oversize_pair_pending]];
  add('near-duplicates', 'quality', '近重复处理观察', '棒棒糖图', '这些计数单位不同且可能重叠，不求和；全局召回率、翻译及语义改写覆盖尚未实测。',
    {...axes(nearPairs.map(item => item[0]), true, '计数'), legend: {show: false}, series: [{type: 'bar', data: nearPairs.map(item => item[1]), barWidth: 2, itemStyle: {color: visual.text}},
      {type: 'scatter', symbolSize: 12, data: nearPairs.map((item, i) => [item[1], i]), label: {show: true, position: 'right', formatter: p => num(p.value[0]), fontSize: 11}}]},
    nearPairs.map(([观察项, 数量]) => ({观察项, 数量})), true);
  const purposes = Object.keys(s.purpose_decisions);
  const reasonLabels = {claims_support_pending: '主张证据待补', quality_pending_expert: '质量待专家', source_unmapped: '来源未映射', source_unmapped_or_ambiguous: '来源映射有缺口', source_unregistered: '来源未登记', status_not_approved: '来源未放行', three_filters_not_passed: '三重过滤未通过', benchmark_or_eval_origin_excluded: '基准来源排除'};
  const reasons = [...new Set(purposes.flatMap(key => Object.keys(s.purpose_decisions[key]).filter(k => k.startsWith('reason:')).map(k => k.slice(7))))];
  add('purpose-reasons', 'quality', '逐用途阻断原因', '热力图', '每个单元格是该原因对应的规范记录数；同一条记录可有多个原因，各列不能相加。',
    heat(purposes.map(key => purposeNames[key]), reasons.map(key => reasonLabels[key] || key), reasons.flatMap((reason, y) => purposes.map((purpose, x) => [x, y, s.purpose_decisions[purpose]['reason:' + reason] || 0])), s.counts.canonical_unique_records, compact),
    reasons.flatMap(原因 => purposes.map(用途 => ({用途: purposeNames[用途], 原因: reasonLabels[原因] || 原因, 规范记录数: s.purpose_decisions[用途]['reason:' + 原因] || 0}))), true, true);
  const mapping = Object.entries(s.id_mapping);
  add('legacy-mapping', 'quality', '旧知识库 ID 迁移', '环形图', '无法解析的历史映射保留为待处理，未强行匹配；旧知识库没有被覆盖。',
    {...donut(mapping.map(([key, value]) => [key === 'resolved' ? '已解析' : '未解析', value])), color: [visual.brand, visual.wheat]},
    mapping.map(([状态, 行数]) => ({状态, 行数})), true);
  add('formal-index-funnel', 'quality', '候选片段到正式索引', '漏斗图', '三个层次都以片段计数。正式出口为 0，不能用候选数代替合格数；零值仍在标签与数据表中显示。',
    {legend: {show: false}, series: [{type: 'funnel', left: '12%', width: '76%', top: 25, bottom: 25, minSize: '8%', maxSize: '100%', gap: 10, sort: 'descending',
      label: {show: true, position: 'inside', formatter: p => `${p.name}\n${num(p.value)}`, fontSize: 11},
      data: [{name: '候选唯一片段', value: s.counts.candidate_unique_chunks}, {name: '正式合格片段', value: s.counts.formal_index_chunks}, {name: '已索引片段', value: s.index_coverage.indexed}]}]},
    [{阶段: '候选唯一片段', 片段数: s.counts.candidate_unique_chunks}, {阶段: '正式合格片段', 片段数: s.counts.formal_index_chunks}, {阶段: '已索引片段', 片段数: s.index_coverage.indexed}], true);
  for (const [requirement, title, target, countKey] of [['R1', '合格知识片段', 1000000, 'formal_index_chunks'], ['R3', '合格证据蒸馏样本', 20000, 'formal_r3_samples'], ['R4', '正式独立评测题', 500, 'formal_r4_items']]) {
    const qualified = s.counts[countKey];
    add('target-' + requirement.toLowerCase(), 'quality', `${requirement} · ${title}`, '仪表盘', `目标 ${num(target)}；合格 ${num(qualified)}；缺口 ${num(Math.max(0, target - qualified))}。未测的接地率、准确率保持“未实测”。`,
      {legend: {show: false}, series: [{type: 'gauge', startAngle: 210, endAngle: -30, min: 0, max: 100, radius: '83%', progress: {show: true, width: 15}, axisLine: {lineStyle: {width: 15, color: [[1, visual.border]]}},
        axisTick: {show: false}, splitLine: {length: 9, lineStyle: {color: visual.border}}, axisLabel: {distance: 23, fontSize: 11, color: visual.text}, pointer: {show: false}, anchor: {show: false},
        title: {offsetCenter: [0, '42%'], fontSize: 12}, detail: {offsetCenter: [0, '0%'], fontSize: 35, color: visual.text, formatter: v => `${v.toFixed(0)}%`}, data: [{value: pct(qualified, target), name: '正式合格目标完成度'}]}]},
      [{要求: requirement, 目标: target, 正式合格: qualified, 缺口: target - qualified}], true);
  }

  const observedRuns = (a.resources?.operational_restarts || []).map(item => ({name: `进程 ${item.recorded_pid}`, start: Date.parse(item.started_at),
    end: Date.parse(item.interrupted_at || item.last_observed_at), note: item.interrupted_at ? '已记录中断时刻' : '末次观察时刻；精确停止时间未知'}));
  if (a.resources?.final_invocation) observedRuns.push({name: '末次成功调用', start: Date.parse(a.resources.final_invocation.started_at),
    end: Date.parse(a.resources.final_invocation.finished_at), note: '来自调用记录；不含完成清单写入尾段'});
  observedRuns.sort((x, y) => x.start - y.start);
  add('process-gantt', 'storage', '清洗调用的观察时段', '甘特时间轴', '仅画记录中明确的开始与中断 / 最后观察 / 调用结束窗口，不推断空白时段的原因；全部日期可在数据表中查看。',
    {legend: {show: false}, grid: {left: 118, right: 30, top: 25, bottom: 55}, xAxis: {type: 'time', axisLabel: {fontSize: 11}},
      yAxis: {type: 'category', data: observedRuns.map(item => item.name), axisLabel: {fontSize: 11}, axisLine: {show: false}, axisTick: {show: false}},
      tooltip: {...baseOption().tooltip, formatter: p => `${observedRuns[p.value[2]].name}\n${new Date(p.value[0]).toLocaleString('zh-CN')}\n至 ${new Date(p.value[1]).toLocaleString('zh-CN')}\n${observedRuns[p.value[2]].note}`},
      series: [{type: 'custom', encode: {x: [0, 1], y: 2}, data: observedRuns.map((item, index) => [item.start, item.end, index]),
        renderItem: (params, api) => {
          const start = api.coord([api.value(0), api.value(2)]), end = api.coord([api.value(1), api.value(2)]);
          const left = Math.max(start[0], params.coordSys.x), right = Math.min(end[0], params.coordSys.x + params.coordSys.width);
          return {type: 'rect', shape: {x: left, y: start[1] - 9, width: Math.max(0, right - left), height: 18, r: 3}, style: {fill: palette[api.value(2)], opacity: .8}};
        }}]}, observedRuns.map(item => ({调用: item.name, 开始时间: new Date(item.start).toISOString(), 结束或观察时间: new Date(item.end).toISOString(), 口径: item.note})), true, true);

  if (historical) {
    const directories = {processed: '加工目录', interim: '中间目录', quarantine: '隔离目录', report: '报告目录'};
    const storage = Object.entries(a.final_storage).map(([key, value]) => ({目录: directories[key] || key,
      文件数: value.files, 字节数: value.logical_file_bytes}));
    const option = bars(storage.map(item => item.目录), storage.map(item => item.字节数), true, '字节');
    option.xAxis.axisLabel.formatter = bytes;
    option.series[0].label.formatter = p => bytes(p.value);
    add('archive-directory-bytes', 'storage', '清洗完成时的运行目录体积', '横向条形图',
      '使用完成审计记录的目录逻辑字节。', option, storage, true);
    return charts;
  }

  const stored = f.filter(item => item.bytes > 0);
  const roles = [...new Set(stored.map(item => item.role))];
  add('storage-tree', 'storage', '正式清单中的文件体积', '矩形树图', '仅汇总清单列出的文件，包括原文数据库；不含分片副本，不能当作整个运行目录占用。面积按字节计算。',
    {...tree(roles.map(role => ({name: {quarantine: '隔离出口', metadata_sidecar: '出处与处理元数据', quarantine_originals_and_state: '原文与状态库'}[role] || role,
      value: sum(stored.filter(item => item.role === role).map(item => item.bytes)), children: stored.filter(item => item.role === role).map(item => ({name: item.name, value: item.bytes}))}))),
      tooltip: {...baseOption().tooltip, formatter: p => `${p.name}\n${bytes(p.value)}`}}, f.map(item => ({文件: item.name, 角色: item.role, 字节数: item.bytes, 行数: item.rows})), true, true);
  const histogramLabels = ['<1 KiB', '1–4 KiB', '4–16 KiB', '16–64 KiB', '64–256 KiB', '256 KiB–1 MiB', '1–4 MiB', '4–16 MiB', '16–64 MiB', '64–256 MiB', '256 MiB–1 GiB', '≥1 GiB'];
  add('raw-file-histogram', 'storage', '原始输入文件大小', '对数区间柱状图', '仅 primary 文件；除首尾区间外按四倍体积分桶。展示文件数，不是数据记录数。',
    {...bars(histogramLabels, snapshot.input.size_histogram, false, '文件'), xAxis: {...axes(histogramLabels).xAxis, axisLabel: {rotate: 35, fontSize: 11, interval: 0}}, grid: {left: 55, right: 25, top: 25, bottom: 92}},
    histogramLabels.map((区间, i) => ({区间, 原始文件数: snapshot.input.size_histogram[i]})), true);
  const fileSources = snapshot.input.sources.filter(item => !selectedSource || item.source === selectedSource);
  add('raw-file-boxplot', 'storage', '各来源文件体积五数概括', '箱线图', '须 / 箱依次为 min、Q1、中位数、Q3、max，使用全部 primary 文件，非抽样。纵轴对数刻度；单文件来源箱体会退化。',
    {...axes(fileSources.map(item => item.source)), xAxis: {...axes(fileSources.map(item => item.source)).xAxis, axisLabel: {rotate: 22, fontSize: 11, interval: 0}},
      yAxis: {type: 'log', logBase: 10, name: '字节（对数）', axisLabel: {formatter: bytes}, splitLine: {lineStyle: {color: visual.muted}}}, legend: {show: false},
      tooltip: {...baseOption().tooltip, formatter: p => `${fileSources[p.dataIndex].source}\nmin：${bytes(p.value[1])}\nQ1：${bytes(p.value[2])}\n中位：${bytes(p.value[3])}\nQ3：${bytes(p.value[4])}\nmax：${bytes(p.value[5])}`},
      series: [{type: 'boxplot', data: fileSources.map(item => item.five_numbers.map(value => Math.max(1, value))), itemStyle: {color: visual.border, borderColor: visual.text}}]},
    fileSources.map(item => ({来源: item.source, 文件数: item.files, 最小字节: item.five_numbers[0], Q1字节: item.five_numbers[1], 中位字节: item.five_numbers[2], Q3字节: item.five_numbers[3], 最大字节: item.five_numbers[4]})));
  const phases = Object.entries(snapshot.run.stage_seconds);
  const phaseNames = {normalize: '规范化', dedup: '去重', split: '来源族拆分', chunk: '切块', validate: '校验', export: '出口导出'};
  add('stage-duration', 'storage', '各阶段已记录耗时', '横向条形图', 'normalize 与 validate 不含中断前的未提交尝试；阶段数值不能替代含恢复间隔的总墙钟时间。',
    bars(phases.map(([key]) => phaseNames[key] || key), phases.map(([, value]) => value / 60), true, '分钟'),
    phases.map(([阶段, 秒数]) => ({阶段: phaseNames[阶段] || 阶段, 秒数})), true);
  const points = snapshot.resource_series;
  const timeAxes = {grid: {left: 65, right: 30, top: 38, bottom: 65}, xAxis: {type: 'time', axisLabel: {fontSize: 11}},
    yAxis: {type: 'value', splitLine: {lineStyle: {color: visual.muted}}}, tooltip: {...baseOption().tooltip, trigger: 'axis'},
    dataZoom: [{type: 'inside'}, {type: 'slider', bottom: 0, height: 20}]};
  add('memory-history', 'storage', '清洗进程内存观察', '时间折线图', '45 秒采样；不同进程及超过 90 秒的采样间隔断线。图中为工作集，无法推断完整生命周期的精确峰值。',
    {...timeAxes, legend: {show: false}, yAxis: {...timeAxes.yAxis, name: 'MiB'}, series: [{name: '采样工作集 MiB', type: 'line', showSymbol: false, connectNulls: false,
      data: observedLine(points, 'memory', value => value / 2 ** 20), lineStyle: {width: 2}, areaStyle: {opacity: .08}}]},
    points.map(item => ({时间: item.at, PID: item.pid, 工作集字节: item.memory})), true, true);
  add('storage-history', 'storage', '运行目录体积变化', '时间面积图', '逻辑文件大小包含已提交的分片副本；观测峰值不是 NTFS 精确分配峰值。中断和采样缺口保持断线。',
    {...timeAxes, yAxis: {...timeAxes.yAxis, name: 'GiB'}, series: ['quarantine', 'interim', 'processed'].map((key, i) => ({name: {quarantine: '隔离目录', interim: '中间目录', processed: '正式目录'}[key],
      type: 'line', stack: 'directories', showSymbol: false, connectNulls: false, data: observedLine(points, item => item.storage[key], value => value / 2 ** 30), areaStyle: {opacity: i === 0 ? .3 : .25}, lineStyle: {width: 2}}))},
    points.map(item => ({时间: item.at, 隔离字节: item.storage.quarantine, 中间字节: item.storage.interim, 正式字节: item.storage.processed})), true, true);
  add('input-progress', 'storage', '已提交输入游标', '阶梯时间图', '展示采样时已提交的输入位置，不是当前实时进度；全量清洗已完成。缺口没有线性插值。',
    {...timeAxes, legend: {show: false}, yAxis: {...timeAxes.yAxis, name: '条', axisLabel: {formatter: compact}},
      series: [{name: '已提交输入', type: 'line', step: 'end', showSymbol: false, connectNulls: false, data: observedLine(points, 'input_cursor'), lineStyle: {width: 2}}]},
    points.map(item => ({时间: item.at, 输入游标: item.input_cursor, PID: item.pid})), true);
  add('file-roles', 'storage', '输入资产角色', '极坐标柱状图', '分母是清单中的物理文件数；诊断、夹具、归档副本与支持附件不能计作独立训练记录。',
    {polar: {radius: ['18%', '72%'], center: ['50%', '48%']}, angleAxis: {type: 'category', data: Object.keys(snapshot.input.roles), axisLabel: {fontSize: 11}},
      radiusAxis: {type: 'log', min: 1, logBase: 10, axisLabel: {fontSize: 11}}, legend: {show: false},
      series: [{type: 'bar', coordinateSystem: 'polar', data: Object.values(snapshot.input.roles), roundCap: true, itemStyle: {color: visual.text}}]},
    Object.entries(snapshot.input.roles).map(([资产角色, 文件数]) => ({资产角色, 文件数})), true);
  add('output-files', 'storage', '出口文件行数与体积', '气泡散点图', '每个点是一份非空 JSONL 出口；数据库不参与。文件内容互有关联，行数和大小不能重复累计为独立样本。',
    {grid: {left: 72, right: 30, top: 25, bottom: 60}, xAxis: {type: 'log', name: '行数', nameLocation: 'middle', nameGap: 30, axisLabel: {formatter: compact}},
      yAxis: {type: 'log', name: '文件大小（字节）', axisLabel: {formatter: bytes}}, legend: {show: false},
      tooltip: {...baseOption().tooltip, formatter: p => `${p.name}\n${num(p.value[0])} 行\n${bytes(p.value[1])}`},
      series: [{type: 'scatter', symbolSize: 16, itemStyle: {opacity: .72}, data: f.filter(item => item.rows > 0 && item.bytes > 0).map((item, i) => ({name: item.name, value: [item.rows, item.bytes], itemStyle: {color: palette[i % palette.length]}}))}]},
    f.filter(item => item.rows > 0 && item.bytes > 0).map(item => ({文件: item.name, 行数: item.rows, 字节数: item.bytes})), true);
  const formatSources = Object.entries(snapshot.input.source_extensions || {}).filter(([source]) => !selectedSource || source === selectedSource);
  add('input-format-tree', 'storage', '原始文件的来源与格式', '树状图', '仅 primary 文件，节点旁是文件数。点击来源展开格式分支，拖动或缩放查看层级。',
    {legend: {show: false}, series: [{type: 'tree', left: 100, right: 120, top: 15, bottom: 15, roam: true, expandAndCollapse: true, initialTreeDepth: 1, symbolSize: 7,
      label: {position: 'left', verticalAlign: 'middle', align: 'right', fontSize: 11, formatter: p => `${p.name} · ${num(p.data.value)}`},
      leaves: {label: {position: 'right', align: 'left'}}, lineStyle: {color: visual.text, width: 1.3},
      data: [{name: '原始文件', value: sum(formatSources.flatMap(([, values]) => Object.values(values))), children: formatSources.map(([source, values]) => ({name: source,
        value: sum(Object.values(values)), children: Object.entries(values).map(([name, value]) => ({name, value}))}))}]}]},
    formatSources.flatMap(([来源, values]) => Object.entries(values).map(([格式, 文件数]) => ({来源, 格式, 文件数}))), false, true);
  return charts;
}
