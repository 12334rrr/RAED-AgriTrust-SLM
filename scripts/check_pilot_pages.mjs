import assert from 'node:assert/strict';
import {mkdir, readFile, readdir, writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';

const origin = process.env.PILOT_ORIGIN || 'http://127.0.0.1:8767';
const chrome = process.env.PILOT_DEVTOOLS || 'http://127.0.0.1:9229';
const output = resolve(process.argv[2] || 'data/interim/pilot-browser');
await mkdir(output, {recursive: true});

const routes = [
  ['overview', '/pilot', '#pilotContent .metric-card'],
  ['consult', '/pilot/consult', '.pilot-examples button'],
  ['knowledge', '/pilot/knowledge', '.pilot-inline-form'],
  ['distill', '/pilot/distill', '.pilot-evidence mark'],
  ['eval', '/pilot/eval', '[data-pilot-chart=pilot-pesticide-waterfall]'],
  ['model', '/pilot/model', '.pilot-panel table'],
  ['ledger', '/#acceptance', '.pilot-ledger-row'],
  ['defense', '/defense?slide=3', '.pilot-slide:not([hidden])'],
  ['charts', '/#gallery?view=pilot', '#pilotContent [data-pilot-chart]:last-child'],
];
const measurements = [];

async function withPage(name, width, path, run, stub) {
  const target = await (await fetch(chrome + '/json/new?about:blank', {method: 'PUT'})).json();
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((ready, fail) => {
    socket.addEventListener('open', ready, {once: true});
    socket.addEventListener('error', fail, {once: true});
  });
  let id = 0;
  const queue = new Map();
  const errors = [];
  const failed = [];
  socket.addEventListener('message', event => {
    const {id, method, params, result, error} = JSON.parse(event.data);
    if (queue.has(id)) {
      const {ready, fail} = queue.get(id);
      queue.delete(id);
      if (error) fail(new Error(error.message)); else ready(result);
    } else if (method === 'Runtime.exceptionThrown') errors.push(params.exceptionDetails.exception?.description || params.exceptionDetails.text);
    else if (method === 'Runtime.consoleAPICalled' && params.type === 'error') errors.push(params.args.map(arg => arg.value || arg.description).join(' '));
    else if (method === 'Network.responseReceived' && params.response.status >= 400)
      failed.push([params.response.status, new URL(params.response.url).pathname]);
  });
  const rpc = (method, params = {}) => new Promise((ready, fail) => {
    const request = ++id;
    queue.set(request, {ready, fail});
    socket.send(JSON.stringify({id: request, method, params}));
  });
  async function js(expression) {
    const payload = await rpc('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true});
    if (payload.exceptionDetails) throw Error(payload.exceptionDetails.exception?.description || payload.exceptionDetails.text);
    return payload.result.value;
  }
  async function wait(expression) {
    for (let attempt = 0; attempt < 90; attempt++) {
      if (await js(expression)) return;
      await new Promise(ready => setTimeout(ready, 50));
    }
    throw Error('页面条件未满足 ' + expression);
  }
  const selector = value => 'document.querySelector(' + JSON.stringify(value) + ')';
  const click = value => js(selector(value) + '.click()');
  const shot = async (suffix = '') => {
    const {data} = await rpc('Page.captureScreenshot', {format: 'png'});
    await writeFile(resolve(output, '_' + name + '-' + width + suffix + '.png'), Buffer.from(data, 'base64'));
  };
  const checkLayout = async () => {
    const layout = await js(`({viewport: innerWidth, document: document.documentElement.scrollWidth})`);
    assert.ok(layout.document <= layout.viewport + 1, JSON.stringify(layout));
  };
  try {
    for (const domain of ['Page', 'Runtime', 'Network']) await rpc(domain + '.enable');
    await rpc('Emulation.setDeviceMetricsOverride', {width, height: 900, deviceScaleFactor: 1, mobile: false});
    await rpc('Network.setBlockedURLs', {urls: ['https://*']});
    if (stub) await rpc('Page.addScriptToEvaluateOnNewDocument', {source: stub});
    const navigation = await rpc('Page.navigate', {url: origin + path});
    assert.ok(!navigation.errorText, navigation.errorText);
    await run({js, wait, selector, click, rpc, shot, checkLayout});
    await checkLayout();
    assert.deepEqual(errors, []);
    assert.deepEqual(failed, []);
    console.log('PASS', name, width);
  } catch (error) {
    console.error('FAIL', name, width, {errors, failed});
    await shot('-error');
    throw error;
  } finally {
    socket.close();
    await fetch(chrome + '/json/close/' + target.id);
  }
}

for (const width of [1440, 768, 390]) {
  for (const [name, path, ready] of routes) {
    await withPage(name, width, path, async ({js, wait, selector, rpc, click, shot, checkLayout}) => {
      await wait('!!' + selector(ready));
      const grades = await js(`Array.from(document.querySelectorAll('#pilotContent .pilot-value strong')).every(
        node => node.parentElement.querySelector('.grade-badge[href]'))`);
      assert.ok(grades, '数值元素缺少带链接的等级');
      if (name === 'overview') {
        const elapsed = await js('performance.now()');
        measurements.push({width, elapsed_ms: Math.round(elapsed)});
        assert.ok(elapsed <= 1500, '驾驶舱就绪超过 1500 ms，耗时 ' + elapsed);
      }
      if (width !== 768) await shot();
      if (name === 'consult') {
        const states = ['answer', 'answer', 'answer', 'answer', 'abstain', 'clarify', 'abstain'];
        const expected = [/289,065,681 t/, /3,714.1 kg\/ha/, /Area harvested/, /27.2 mg/, /系统不生成用量建议/, /年份/, /预测/];
        for (const [index, state] of states.entries()) {
          await js(`document.querySelectorAll('.pilot-examples button')[${index}].click()`);
          await wait(`!!document.querySelector('.pilot-consult .decision-badge[data-decision=${state}]') &&
            !document.querySelector('form button[type=submit]').disabled`);
          const response = await js("document.querySelector('.pilot-consult > :last-child').textContent");
          assert.match(response, expected[index]);
          assert.equal(await js("document.querySelectorAll('.pilot-trace li').length"), 6);
          if (index === 4) assert.equal(await js("document.querySelectorAll('.pilot-evidence').length"), 0);
          if (width !== 768) {
            await js("document.querySelector('.pilot-consult > :last-child').scrollIntoView({block:'start'})");
            await shot('-case-' + (index + 1));
          }
          await checkLayout();
        }
        await js(`const form = document.querySelector('.pilot-form'); form.reset();
          for (const input of form.querySelectorAll('select,input')) input.value = '';
          form.elements.q.value = '2023 年玉米产量是多少？'; form.requestSubmit();`);
        await wait("document.querySelector('.decision-badge')?.dataset.decision === 'clarify'");
      }
      if (name === 'knowledge') {
        await js("const form = document.querySelector('.pilot-inline-form'); form.elements.q.value = 'FAOSTAT QCL'; form.requestSubmit()");
        await wait("!!document.querySelector('.pilot-evidence-grid .pilot-evidence')");
      }
      if (name === 'ledger') {
        assert.equal(await js("document.querySelectorAll('.pilot-ledger-row').length"), 9);
        await js("Array.from(document.querySelectorAll('.pilot-controls button')).find(b => b.textContent.includes('展开全部')).click()");
        assert.equal(await js("document.querySelectorAll('.pilot-ledger-row[open]').length"), 9);
        if (width === 1440) {
          await rpc('Page.setDownloadBehavior', {behavior: 'allow', downloadPath: output});
          await js("document.querySelectorAll('.pilot-controls button')[1].click()");
          await js("document.querySelectorAll('.pilot-controls button')[2].click()");
        }
      }
      if (name === 'defense') {
        assert.equal(await js("document.querySelector('.pilot-slide:not([hidden]) > .eyebrow').textContent"), '技术路线');
        await js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight'}))");
        assert.match(await js('location.search'), /slide=4/);
        assert.equal(await js("document.querySelectorAll('.pilot-slide').length"), 8);
        if (width === 1440) {
          const {data} = await rpc('Page.printToPDF', {preferCSSPageSize: true, printBackground: true});
          await writeFile(resolve(output, '_defense-print.pdf'), Buffer.from(data, 'base64'));
        }
      }
      if (name === 'charts') {
        assert.equal(await js("document.querySelectorAll('[data-pilot-chart]').length"), 6);
        await wait("document.querySelectorAll('.pilot-canvas canvas').length === 6");
        await click('[data-pilot-chart] .page-buttons button:first-child');
        assert.ok(await js("!document.querySelector('[data-pilot-chart] .table-wrap').hidden"));
        assert.ok(await js("document.querySelector('[data-pilot-chart=pilot-distill-funnel] .page-buttons button:nth-child(2)').disabled"));
        if (width === 1440) {
          await click('[data-pilot-chart] .page-buttons button:first-child');
          await rpc('Page.setDownloadBehavior', {behavior: 'allow', downloadPath: output});
          await click('[data-pilot-chart] .page-buttons button:nth-child(2)');
          await click('[data-pilot-chart] .page-buttons button:nth-child(3)');
        }
      }
    });
  }
}

await withPage('degraded', 390, '/pilot', async ({wait, click, shot}) => {
  await wait("!!document.querySelector('#pilotContent .release-state button')");
  await shot();
  await click('#pilotContent .release-state button');
  await wait("!!document.querySelector('#pilotContent .metric-card')");
}, `
  const live = window.fetch.bind(window);
  let attempts = 0;
  window.fetch = (path, params) => path === '/api/pilot/overview' && attempts++ === 0
    ? Promise.resolve(new Response(JSON.stringify({status:'unavailable',action:'请核对本机挂载后重新检查。'}), {status:503}))
    : live(path, params);
`);
await withPage('media', 390, '/#media', async ({js, wait, click, shot}) => {
  await wait("document.querySelectorAll('.media-card').length === 45 && !!document.querySelector('.media-card img')");
  await wait("document.querySelector('.media-card img').naturalWidth > 0");
  assert.ok(await js("document.querySelector('.media-card img').naturalWidth <= 1600"));
  await click('.media-card button.media-frame');
  assert.ok(await js("document.querySelector('.lightbox').open"));
  await js("document.querySelector('.lightbox').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight'}))");
  await shot();
  await click('.lightbox .dialog-heading button');
  await wait("!document.querySelector('.lightbox')");
});

for (const [name, path, condition] of [
  ['gallery-current', '/#gallery', "document.querySelectorAll('#chartGrid .chart-card').length === 8"],
  ['gallery-historical', '/#gallery?view=historical', "document.querySelectorAll('#chartGrid .chart-card').length === 31"],
  ['storage', '/#storage', "!!document.querySelector('#chartGrid canvas')"],
  ['download', '/download', "!!document.querySelector('input[list]') && !!document.querySelector('datalist option')"],
  ['qualification', '/#qualification', "location.pathname === '/qualification' && !!document.querySelector('#content a')"],
  ['original-audit', '/#audit', "!!document.querySelector('#acceptance table')"],
]) {
  await withPage(name, 390, path, async ({wait, shot}) => {
    await wait(condition);
    await shot();
  });
}

for (let attempt = 0; attempt < 20; attempt++) {
  if ((await readdir(output)).some(name => name.startsWith('pilot-metrics-') && name.endsWith('.png'))) break;
  await new Promise(ready => setTimeout(ready, 100));
}
const files = await readdir(output);
for (const extension of ['csv', 'md']) {
  const ledger = files.find(file => file.startsWith('pilot-ledger-') && file.endsWith('.' + extension));
  assert.ok(ledger, '缺少台账下载 ' + extension);
  assert.match(await readFile(resolve(output, ledger), 'utf-8'), /等级/);
}
for (const extension of ['csv', 'png']) {
  assert.ok(files.some(file => file.startsWith('pilot-metrics-') && file.endsWith('.' + extension)), '缺少图表下载 ' + extension);
}
await writeFile(resolve(output, '_timings.json'), JSON.stringify(measurements, null, 2));
