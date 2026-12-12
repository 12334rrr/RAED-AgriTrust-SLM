import {gateRelease, read} from './shell.js';
const $ = id => document.getElementById(id);
const make = (tag, text = '', cls = '') => {const e = document.createElement(tag); e.textContent = text; if (cls) e.className = cls; return e;};
const controls = '#searchForm input, #searchForm select, #searchButton';
gateRelease(controls, false);
let version = '', cursor = 0, history = [], query = '', language = '', request = 0, summary;
const api = read;
function delivery(id, title, count, unit, description, browse, download, filename, view) {
  if (!Number.isSafeInteger(count) || count < 1 || !/^[a-f0-9]{64}$/.test(view)) throw Error('发布数量或版本无效');
  const box=$(id), n=make('p','','delivery-count');n.append(make('strong',count.toLocaleString()),document.createTextNode(' '+unit));
  const actions=make('div','','delivery-actions'),open=make('a','查看数据'),save=make('a','下载 '+filename);
  open.href=browse;save.href=download;save.download=filename;actions.append(open,save);
  const proof=make('details'),label=make('summary','发布版本');proof.append(label,make('code',view));
  box.replaceChildren(make('h2',title),n,make('p',description),actions,proof);
}
api('/api/training-data').then(d=>{
  if(d.status!=='ready')throw Error('当前训练版本尚未就绪');
  const languages=Object.entries(d.languages||{}).map(([k,v])=>`${k} ${v}`).join(' / ');
  delivery('trainingStatus','证据问答 SFT',d.messages_train,'组',`完整定义、原文引用与训练 messages。可用于本机证据使用SFT；${languages}。问答与 messages 是同一批数据。`,'/training-data','/api/training-data-export?'+new URLSearchParams({view:d.view,role:'messages_train'}),'messages-train.jsonl',d.view);
}).catch(()=>{$('trainingStatus').textContent='证据问答当前未通过核验，暂停提供数量与下载。请查看训练数据页和发布说明。';});
api('/api/text-training').then(d=>{
  if(d.status!=='ready')throw Error('正文训练版本尚未发布');
  delivery('corpusStatus','完整正文训练',d.cpt_train,'段',`来自 ${d.documents.toLocaleString()} 篇论文的完整英文段落。已核对出处、许可、来源族拆分和文本规则，可用于本机继续预训练、阅读及检索。`,'/text-training','/api/text-training-export?'+new URLSearchParams({view:d.view,role:'cpt_train'}),'cpt-train.jsonl',d.view);
}).catch(()=>{$('corpusStatus').textContent='正文训练当前未通过核验，暂停提供数量与下载。请查看正文训练页和发布说明。';});
function sourceLink(url, label) {
  const a = make('a', label);
  try {const u = new URL(url); if (u.protocol !== 'https:') return make('span', label); a.href = u.href; a.target = '_blank'; a.rel = 'noopener noreferrer';} catch {return make('span', label);}
  return a;
}
function save(data, name) {const a = document.createElement('a'); const url = URL.createObjectURL(new Blob([data], {type:'application/x-ndjson;charset=utf-8'})); a.href=url; a.download=name; a.click(); setTimeout(()=>URL.revokeObjectURL(url),1000);}
async function detail(row) {
  $('detailTitle').textContent = row.source_attribution.title; $('detailBody').replaceChildren(make('p','正在读取已发布上下文…')); $('detail').showModal();
  try {
    const d = await api('/api/library-record', {id:row.chunk_id,view:version}); const r=d.record, a=r.source_attribution;
    const dl=make('dl');
    for (const [k,v] of [['作者',a.authors.join('；')],['许可',r.license],['原文位置',`${r.char_start}–${r.char_end} · ${r.position.coordinate_system}`],['版本',a.revision_timestamp || r.doc_version],['用途','本机阅读、引用和检索实验'],['审核方式','来源及阅读规则自动核对；未冒称专家验证'],['处理说明',a.changes],['原件位置',r.upstream_locator.path],['原件 SHA',r.source_hash]]) dl.append(make('dt',k),make('dd',v));
    const links=make('p'); links.append(sourceLink(a.revision_url || a.source_url,'原文与版本'),document.createTextNode('　'),sourceLink(a.license_url,'许可说明'));
    const saveButton=make('button','保存本条 JSON');saveButton.onclick=()=>save(JSON.stringify(r,null,2)+'\n',r.chunk_id+'.json');
    $('detailBody').replaceChildren(dl,links,saveButton,make('h3','本文已发布段落'),make('p','按原文次序展示；坐标间缺口表示未发布部分，不补写原文。','scope'));
    for(const s of d.context.segments){const part=make('section','','segment');part.append(make('small',`原文字符 ${s.start}–${s.end}`),make('div',s.text,'text'));$('detailBody').append(part);}
    const raw=make('details'),title=make('summary','查看完整记录 JSON');raw.append(title,make('pre',JSON.stringify(r,null,2),'json'));$('detailBody').append(raw);
  } catch(e){$('detailBody').replaceChildren(make('p',e.message,'error'));}
}
async function load() {
  const token=++request; $('searchButton').disabled=true; $('results').setAttribute('aria-busy','true'); $('resultInfo').textContent='正在检索本地正文…';
  try {
    const d=await api('/api/library-records',{view:version,q:query,language,after:cursor,limit:10});if(token!==request)return;
    $('resultInfo').textContent=`${query ? '匹配' : '当前范围'} ${d.total.toLocaleString()} 条正文${query ? ` · “${query}”` : ''}`;
    $('results').replaceChildren(...d.items.map(({record:r})=>{const card=make('article','','card');const meta=make('div','','meta');meta.append(make('span',r.language==='zh'?'中文':'English','tag'),make('span',r.evidence_level.startsWith('encyclopedia')?'百科背景':'农业研究原文'),make('span',r.license));card.append(meta,make('h2',r.source_attribution.title),make('div',r.text,'text'));const bottom=make('div','','card-bottom');bottom.append(make('span',r.title_path.slice(1).join(' / ') || '原文正文'));const b=make('button','阅读上下文与来源');b.onclick=()=>detail(r);bottom.append(b);card.append(bottom);return card;}));
    if(!d.items.length)$('results').append(make('p','没有匹配内容。可清空关键词浏览，或切换语言。'));
    const prev=make('button','上一页');prev.disabled=!history.length;prev.onclick=()=>{cursor=history.pop();load();};const next=make('button','下一页');next.disabled=d.next_cursor==null;next.onclick=()=>{history.push(cursor);cursor=d.next_cursor;load();};$('pages').replaceChildren(prev,next);
  }catch(e){if(token===request){$('results').replaceChildren(make('p',e.message,'error'));$('resultInfo').textContent='当前资料无法读取';$('pages').replaceChildren();}}
  finally{if(token===request){$('searchButton').disabled=false;$('results').removeAttribute('aria-busy');}}
}
function search(){query=$('query').value.trim();language=$('language').value;cursor=0;history=[];load();}
$('searchForm').onsubmit=e=>{e.preventDefault();search();};$('language').onchange=search;
for(const b of $('examples').querySelectorAll('button'))b.onclick=()=>{$('query').value=b.dataset.query;$('language').value='';search();};
$('close').onclick=()=>$('detail').close();
$('export').onclick=async()=>{const b=$('export');b.disabled=true;try{const r=await fetch('/api/library-export?'+new URLSearchParams({view:version}));if(!r.ok)throw new Error('版本已变化，请刷新后导出。');save(await r.text(),summary.run_id+'.jsonl');}catch(e){$('resultInfo').textContent=e.message;}finally{b.disabled=false;}};
try{summary=await api('/api/library');if(summary.status!=='ready_for_local_reference')throw Error('阅读资料未通过核验');version=summary.view_sha256;gateRelease(controls, true);delivery('referenceStatus','阅读与检索',summary.records,'条',`${summary.documents.toLocaleString()} 篇资料，中文 ${summary.by_language.zh||0} / English ${summary.by_language.en||0}。仅放行本机阅读、引用和检索实验，训练用途未放行。`,'#searchForm','/api/library-export?'+new URLSearchParams({view:version}),summary.run_id+'.jsonl',version);$('summary').textContent=`可直接阅读与检索 ${summary.records.toLocaleString()} 条正文 · ${summary.documents.toLocaleString()} 篇资料 · 中文 ${(summary.by_language.zh||0).toLocaleString()} / English ${(summary.by_language.en||0).toLocaleString()}`;$('scope').textContent=summary.notice;$('export').disabled=false;await load();}catch(e){$('referenceStatus').textContent='阅读资料当前未通过核验，暂停提供数量与下载。';$('summary').textContent='本机尚未发布可用资料库版本';
gateRelease(controls, false, '阅读资料尚未发布或未通过版本检查。');
$('results').replaceChildren(make('p','已发布版本经过本机核验后才会开放检索与导出。','empty'));}
