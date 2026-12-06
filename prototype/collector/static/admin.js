import {$, escapeHTML as e, formatMinutes, toast, api, accessGate} from '/common.js';
let page=1, pages=1, editing=null, searching=false;
const editFields=['labor_min','equipment_min','quantity','unit_label','conditions','notes'];
async function load() {
  if(searching)return; searching=true;
  try {
    const params=new URLSearchParams({q:$('search').value.trim(),status:$('status-filter').value,page:String(page)});
    const [result,stats]=await Promise.all([api(`/api/admin/units?${params}`),api('/api/stats')]);
    pages=result.pages;
    $('admin-stats').innerHTML=`<div><span>计时单元</span><strong>${stats.units}</strong></div><div><span>已完成操作</span><strong>${stats.answered}<small> / ${stats.total}</small></strong></div><div><span>尚待完成操作</span><strong>${stats.remaining}</strong></div>`;
    $('result-count').textContent=`找到 ${result.total} 条记录`;
    $('unit-list').innerHTML=result.rows.length?result.rows.map(u=>`<button class="unit-row" data-unit="${u.id}"><div class="unit-identity"><span class="id-tag">unitID ${u.id}</span><strong>${e(u.method_name)}</strong><span class="list-object">${e(u.object_name)}</span><small>objectID ${u.object_id} · methodID ${u.method_id}</small></div><div class="row-times"><span><small>总用时</small>${e(formatMinutes(u.duration_min))}</span><span><small>人工</small>${e(formatMinutes(u.labor_min))}</span><span><small>设备</small>${e(formatMinutes(u.equipment_min))}</span></div><span class="row-arrow">编辑 ↗</span></button>`).join(''):'<div class="panel empty">没有找到对应记录，请换一个 ID 或关键词。</div>';
    $('page-info').textContent=`${page} / ${pages}`; $('prev-page').disabled=page<=1; $('next-page').disabled=page>=pages;
  } catch(error) { toast(error.message); if(error.status===401)showLogin(); }
  finally {searching=false;}
}
function showLogin(){sessionStorage.removeItem('sop-admin');$('admin-main').hidden=true;$('login-panel').hidden=false;}
async function openUnit(id){
  try {
    const result=await api(`/api/admin/unit/${id}`); editing=result.unit;
    $('edit-id').textContent=`unitID ${editing.id} · objectID ${editing.object_id} · methodID ${editing.method_id}`;
    $('edit-title').textContent=editing.method_name; $('edit-object').textContent=editing.object_name;
    for(const field of editFields)$(`edit-${field}`).value=editing[field]??'';
    updateDerived();
    $('edit-source').textContent=`来源 taskID：${editing.source['来源taskID']}。${editing.source['待核对事项']||''}`;
    const fieldNames={duration_min:'总用时（自动计算）',labor_min:'人工占用',equipment_min:'设备占用',quantity:'处理量',unit_label:'单位定义',conditions:'操作条件',notes:'备注'};
    $('history-list').innerHTML=result.history.length?result.history.map(h=>`<div class="history-item"><span>${e(new Date(h.at*1000).toLocaleString('zh-CN'))} · ${e(h.actor)}</span><p>${e(h.origin==='migration'?'旧总用时迁移':fieldNames[h.field]||h.field)}：${e(JSON.parse(h.old_value)??'未填')} → ${e(JSON.parse(h.new_value)??'未填')}</p></div>`).join(''):'<p>还没有修改记录。</p>';
    $('edit-error').textContent='';$('edit-dialog').showModal();
  }catch(error){toast(error.message);}
}
$('login-form').addEventListener('submit',async event=>{
  event.preventDefault(); const button=event.submitter;button.disabled=true;
  try{const result=await api('/api/login',{method:'POST',body:{password:$('admin-password').value}});sessionStorage.setItem('sop-admin',result.token);$('admin-password').value='';$('login-panel').hidden=true;$('admin-main').hidden=false;await load();}
  catch(error){$('login-error').textContent=error.message;}finally{button.disabled=false;}
});
$('search-form').addEventListener('submit',event=>{event.preventDefault();page=1;load();});
$('status-filter').addEventListener('change',()=>{page=1;load();});
$('prev-page').addEventListener('click',()=>{if(page>1){page--;load();}});$('next-page').addEventListener('click',()=>{if(page<pages){page++;load();}});
$('unit-list').addEventListener('click',event=>{const button=event.target.closest('[data-unit]');if(button)openUnit(button.dataset.unit);});
for(const id of ['close-dialog','cancel-edit'])$(id).addEventListener('click',()=>$('edit-dialog').close());
$('edit-form').addEventListener('submit',async event=>{
  event.preventDefault(); $('save-edit').disabled=true;$('edit-error').textContent='';
  const values={};for(const field of editFields){const value=$(`edit-${field}`).value;values[field]=['duration_min','labor_min','equipment_min','quantity'].includes(field)?(value===''?null:Number(value)):value;}
  try{await api(`/api/admin/unit/${editing.id}`,{method:'PATCH',body:{values,revision:editing.revision}});$('edit-dialog').close();toast('修改已保存，历史记录已保留');await load();}
  catch(error){$('edit-error').textContent=error.message+(error.status===409?'；请关闭此窗口后重新打开记录。':'');}finally{$('save-edit').disabled=false;}
});
$('logout-button').addEventListener('click',showLogin);
function updateDerived(){const a=$('edit-labor_min').value,b=$('edit-equipment_min').value;$('edit-duration_min').value=a!==''&&b!==''?Math.max(Number(a),Number(b)):'';}
for(const field of ['labor_min','equipment_min'])$(`edit-${field}`).addEventListener('input',updateDerived);
$('export-button').addEventListener('click',async()=>{
  $('export-button').disabled=true;try{const blob=await api('/api/admin/export');const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=`实验用时采集_${new Date().toISOString().slice(0,10)}.csv`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);toast('CSV 已导出');}catch(error){toast(error.message);}finally{$('export-button').disabled=false;}
});
await accessGate(async()=>{if(sessionStorage.getItem('sop-admin')){$('admin-main').hidden=false;await load();}else showLogin();});
