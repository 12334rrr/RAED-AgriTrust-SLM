const element=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n;};
const number=v=>v==null?'未测量':Number(v).toLocaleString('zh-CN');
async function refresh(){
 try{
  const response=await fetch('/api/acquisition');if(!response.ok)throw new Error('本地队列暂不可读');
  const data=await response.json();document.querySelector('#notice').textContent=data.notice;
  document.querySelector('#updated').textContent='页面读取时间：'+new Date().toLocaleString('zh-CN')+'；每个任务的数据时间见下方。';
  const host=document.querySelector('#runs');host.replaceChildren();
  for(const run of data.runs){
   const section=element('section','');section.style.cssText='background:white;border:1px solid #dbe5dd;border-radius:12px;margin:16px 0;padding:20px';
   section.append(element('h2',run.name),element('p','状态：'+run.status+' · 数据时间：'+(run.at||'未开始')));
   if(run.active_release===false)section.append(element('p','历史发布，已由 '+run.superseded_by.join('、')+' 替换；以下历史数量不再叠加计数。'));
   if(run.supersedes?.length)section.append(element('p','替换发布 '+run.supersedes.join('、')+'：保留 '+number(run.retained_vs_prior)+'，新纳入 '+number(run.newly_indexed_vs_prior)+'，移出 '+number(run.removed_vs_prior)+'。本版本与旧版本不可相加，也不代表全库已完成语义去重。'));
   if(run.expected_objects!=null)section.append(element('p','已校验原件 '+number(run.verified_objects)+' / '+number(run.expected_objects)+'；'+number(run.verified_bytes)+' 字节；已记录请求 '+number(run.requests)));
   if(run.index_eligible_chunks!=null)section.append(element('p','自动许可/质量规则允许索引 '+number(run.index_eligible_chunks)+' 片段；隔离 '+number(run.index_quarantined_chunks)+'；索引ID覆盖 '+number(run.indexed_id_coverage==null?null:run.indexed_id_coverage*100)+'%'));
   if(run.normalized_datasets!=null)section.append(element('p','已全文件解析的统计数据集 '+number(run.normalized_datasets)+' / '+number(run.expected_datasets)+'；观测 '+number(run.observation_rows)+' 条；包括代码表在内的总表行 '+number(run.total_table_rows)+'。与目录标称行数不一致 '+number(run.catalog_count_mismatch_datasets)+' 个，保持隔离；统计记录不计入R1。'));
   if(run.triples!=null)section.append(element('p','完整词表三元组 '+number(run.triples)+'；词项 '+number(run.label_rows)+'；有词项的概念 '+number(run.distinct_concepts_with_labels)+'。三元组/词项不计入R1。'));
   if(run.metadata_items!=null)section.append(element('p','已解析目录分页 '+number(run.normalized_pages)+' / '+number(run.expected_pages)+'；唯一元数据作品 '+number(run.metadata_items)+'；观测版本 '+number(run.item_versions)+'。元数据不计R1，活目录覆盖仍须核对。'));
   if(run.parsed_pdfs!=null)section.append(element('p','已解析PDF '+number(run.parsed_pdfs)+' / '+number(run.expected_verified_pdfs)+'；失败 '+number(run.failed_pdfs)+'；总页数 '+number(run.pages)+'；文本片段精确映射页 '+number(run.exact_fragment_mapping_pages)+'。版式/表格/咨询用途未放行。'));
   if(run.fulltext_records!=null)section.append(element('p','仓库全文派生记录 '+number(run.fulltext_records)+'；附件校验 '+number(run.verified_assets)+' / '+number(run.expected_assets)+'。全文仍隔离，不计合格知识。'));
   if(run.normalization_completed)section.append(element('p','规范化已完成：'+number(run.normalized_records)+' 条规范记录、'+number(run.candidate_unique_chunks)+' 个候选片段。完成标记已确认；候选数不等于正式R1。'));
   if(run.status==='release_in_progress')section.append(element('p','已确认自动发布工作租约仍存活；正在构建，尚未发布。暂存语料 '+number(run.staged_corpus_bytes)+' 字节，不计合格片段。'));
   section.append(element('p',JSON.stringify(run.object_states||{})));
   if(run.failures?.length){const details=element('details','');details.append(element('summary','失败与冷却对象（最多30项）'));const list=element('ul','');for(const f of run.failures)list.append(element('li',f.id+' · '+f.state+' · '+f.reason));details.append(list);section.append(details);}
   host.append(section);
  }
  const body=document.querySelector('#sources');body.replaceChildren();for(const source of data.sources){const tr=element('tr','');for(const value of [source.source_family_name,source.status,source.blocker+'；'+source.next_action])tr.append(element('td',value));body.append(tr);}
 }catch(error){document.querySelector('#notice').textContent=error.message;}
}
refresh();setInterval(refresh,15000);
