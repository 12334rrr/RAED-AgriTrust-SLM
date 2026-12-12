import {gateRelease, read} from './shell.js';
'use strict';
const $=id=>document.getElementById(id);
Promise.allSettled(['/api/text-training','/api/training-data'].map(async path=>{const r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error('版本不可读取');return r.json();})).then(results=>{
  const [body,qa]=results.map(r=>r.status==='fulfilled'&&r.value.status==='ready'?r.value:null);
  const parts=[];
  if(body)parts.push(`可用正文训练：${body.cpt_train.toLocaleString()}个完整段落，${body.documents.toLocaleString()}篇论文`);
  if(qa)parts.push(`可用定义问答训练：${qa.messages_train.toLocaleString()}组`);
  $('usable').textContent=parts.length?parts.join('；')+'。可直接查看、下载和加载；独立于下方严格验收统计，数据类型不累加。':'可用训练版本当前需要重新核验，请打开上方训练入口查看。';
});
const controls = '#search input, #search select, #search button:not(#refresh)';
gateRelease(controls, false);
let view='', cursor=null, serial=0, currentQuery='';
const params=()=>({purpose:$('purpose').value,scope:$('scope').value});
async function get(path,args={}) { return read(path, {...params(),...args}); }
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
function error(e){$('status').textContent=e.message;$('next').hidden=true;}
async function detail(cid){try{const j=await get('/api/quality-data-record',{id:cid,view});$('detail').hidden=false;$('proof').textContent=JSON.stringify({admission:j.admission,source:j.record.source_attribution,raw:j.record.upstream_locator,source_hash:j.record.source_hash,context:j.context},null,2);$('detail').scrollIntoView({behavior:'smooth'});}catch(e){error(e);}}
async function page(after=0,append=false){const token=serial;try{const j=await get('/api/quality-data-records',{view,q:currentQuery,after});if(token!==serial)return;if(!append)$('rows').replaceChildren();for(const item of j.items){const r=item.record,a=el('article');a.append(el('h2',r.source_attribution?.title||r.doc_id),el('span',item.admission.formal_R1_qualified?'正式合格子集':'机器筛查候选 · 待语义质量验证','tag'),el('p',`${r.language} · ${r.split} · ${r.source_id} · ${r.chunk_id}`,'meta'),el('div',r.text,'body'),el('p','待办：'+item.admission.reasons.join('；'),'meta'));const b=el('button','查看来源、用途权利及上下文');b.onclick=()=>detail(r.chunk_id);a.append(b);$('rows').append(a);}cursor=j.next_cursor;$('next').hidden=cursor===null;$('status').textContent=currentQuery?`实际BM25前10条结果：${j.items.length} 条（不是独立咨询Hit@5评测）`:`本页 ${j.items.length} 条；仅展示当前范围，隔离记录未混入。`; }catch(e){if(token===serial)error(e);}}
async function load(){const token=++serial;view='';$('rows').replaceChildren();$('detail').hidden=true;$('status').textContent='正在核验来源与资格成员…';try{const j=await get('/api/quality-data');if(token!==serial)return;view=j.view;gateRelease(controls,true);$('notice').textContent=j.notice;const c=j.qualification.counts;$('stats').replaceChildren();for(const [label,value] of [['冻结候选已扫描',c.scanned],['机器筛查待验证',c.pending_semantic_validation||0],['该审计隔离',c.quarantine||0],['正式R1合格',j.qualification.formal_R1],['当前权限及资格筛选',j.available]]){const n=el('div',undefined,'stat');n.append(el('strong',Number(value).toLocaleString('zh-CN')),el('span',label));$('stats').append(n);}await page();}catch(e){if(token===serial){error(e);gateRelease(controls,false,'原文资格数据尚未发布或未通过版本核验。');}}}
$('search').onsubmit=e=>{e.preventDefault();currentQuery=$('q').value.trim();load();};
$('browse').onclick=()=>{currentQuery='';$('q').value='';load();};
$('purpose').onchange=load;$('scope').onchange=load;$('next').onclick=()=>page(cursor,true);load();
