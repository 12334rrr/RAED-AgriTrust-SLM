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
   if(run.expected_objects!=null)section.append(element('p','已校验原件 '+number(run.verified_objects)+' / '+number(run.expected_objects)+'；'+number(run.verified_bytes)+' 字节；已记录请求 '+number(run.requests)));
   if(run.index_eligible_chunks!=null)section.append(element('p','自动许可/质量规则允许索引 '+number(run.index_eligible_chunks)+' 片段；隔离 '+number(run.index_quarantined_chunks)+'；索引ID覆盖 '+number(run.indexed_id_coverage==null?null:run.indexed_id_coverage*100)+'%'));
   section.append(element('p',JSON.stringify(run.object_states||{})));
   if(run.failures?.length){const details=element('details','');details.append(element('summary','失败与冷却对象（最多30项）'));const list=element('ul','');for(const f of run.failures)list.append(element('li',f.id+' · '+f.state+' · '+f.reason));details.append(list);section.append(details);}
   host.append(section);
  }
  const body=document.querySelector('#sources');body.replaceChildren();for(const source of data.sources){const tr=element('tr','');for(const value of [source.source_family_name,source.status,source.blocker+'；'+source.next_action])tr.append(element('td',value));body.append(tr);}
 }catch(error){document.querySelector('#notice').textContent=error.message;}
}
refresh();setInterval(refresh,15000);
