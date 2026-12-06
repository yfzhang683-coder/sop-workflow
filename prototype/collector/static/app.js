import {$, escapeHTML, formatMinutes, toast, api, accessGate} from '/common.js';
let client=localStorage.getItem('sop-client');
if(!client){client=`${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;localStorage.setItem('sop-client',client);}
const fields=['labor_min','equipment_min'],short={labor_min:'labor',equipment_min:'equipment'};
let current=null,busy=false,skipped=new Set(),retryTimer=null,selected={};
let personal=Number(localStorage.getItem('sop-personal-pairs')||0);
const nameInput=$('worker-name');nameInput.value=localStorage.getItem('sop-name')||'';
nameInput.addEventListener('input',()=>localStorage.setItem('sop-name',nameInput.value));
function progress(stats){
  $('progress').max=stats.total;$('progress').value=stats.answered;
  $('progress-text').textContent=`已完成 ${stats.answered.toLocaleString()} / ${stats.total.toLocaleString()} 项操作`;
  $('personal-count').textContent=`本机已填 ${personal} 项操作`;
  $('field-progress').innerHTML=Object.values(stats.fields).map(x=>`<span>${escapeHTML(x.label)} <b>${x.answered}/${x.total}</b></span>`).join('');
}
function draftKey(){return current&&`sop-pair-draft-${current.unit.id}`;}
function stash(){if(current)sessionStorage.setItem(draftKey(),JSON.stringify({revision:current.unit.revision,selected,hours:Object.fromEntries(fields.map(f=>[f,$(`${short[f]}-hours`).value]))}));}
function setBusy(value){
  busy=value;$('question').setAttribute('aria-busy',String(value));
  $('question').querySelectorAll('button,input').forEach(x=>{const f=x.dataset.field||x.closest('[data-panel]')?.dataset.panel;x.disabled=value||!!(f&&current?.unit[f]!=null);});
}
function renderChoices(){
  for(const f of fields){const value=selected[f],saved=current.unit[f]!=null;
    $(`${short[f]}-selection`).textContent=value==null?'待选择':`${formatMinutes(value)}${saved?' · 已记录':''}`;
    document.querySelectorAll(`button[data-field="${f}"]`).forEach(b=>b.setAttribute('aria-pressed',String(value!=null&&Number(b.dataset.minutes)===value)));
  }
  const complete=fields.every(f=>selected[f]!=null);
  $('derived-total').textContent=complete?formatMinutes(Math.max(...fields.map(f=>selected[f]))):'待选择';
  $('pair-hint').textContent=complete?'两项已选好，正在保存…':selected.labor_min!=null?'再选设备占用时间，即可保存。':selected.equipment_min!=null?'再选人工占用时间，即可保存。':'两项选好后，自动保存并进入下一题。';
}
async function next(){
  clearTimeout(retryTimer);setBusy(true);$('save-pair').hidden=true;
  try{
    const result=await api('/api/next',{method:'POST',body:{client,excluded:[...skipped]}});
    progress(result.stats);current=result.question;$('question').hidden=!current;$('empty-state').hidden=!!current;
    if(!current){
      const messages={complete:['全部操作已收集完毕','人工和设备时长均已填写，总用时已自动计算。管理员仍可审核和修改。'],deferred:['还有暂时跳过的操作','这些操作仍未完成，可以重新尝试或请管理员核对操作口径。'],busy:['其他同事正在填写剩余操作','稍后会自动检查是否还有未完成项。']};
      [$('empty-title').textContent,$('empty-copy').textContent]=messages[result.state];if(result.state==='busy')retryTimer=setTimeout(next,10000);return;
    }
    const u=current.unit;
    $('question-kind').textContent='同一操作 · 两项一起填';$('question-id').textContent=`unitID ${u.id}`;
    $('operation-title').textContent=u.method_name;$('object-name').textContent=u.object_name;$('unit-label').textContent=u.unit_label;
    $('conditions').textContent=u.conditions;$('object-id').textContent=u.object_id;$('method-id').textContent=u.method_id;
    $('source-ids').textContent=u.source['来源taskID'];$('additions').textContent=u.source['加入物名称']||'无 / 未注明';$('source-notes').textContent=u.source['待核对事项']||'';
    let draft=null;try{draft=JSON.parse(sessionStorage.getItem(draftKey()));}catch{}if(draft?.revision!==u.revision)draft=null;
    selected=Object.fromEntries(fields.map(f=>[f,u[f]??draft?.selected?.[f]??null]));
    for(const f of fields)$(`${short[f]}-hours`).value=draft?.hours?.[f]??(u[f]!=null&&![0,10,30,60].includes(u[f])?String(u[f]/60):'');
    renderChoices();$('question').querySelector('details').open=false;$('question').classList.remove('arrive');void $('question').offsetWidth;$('question').classList.add('arrive');
    if(fields.every(f=>selected[f]!=null)){$('save-pair').hidden=false;$('pair-hint').textContent='已恢复未提交的选择，请点“重试保存并继续”。';}
  }catch(error){toast(error.message);if(!current){$('empty-state').hidden=false;$('empty-title').textContent='暂时无法读取题目';$('empty-copy').textContent=error.message;}}
  finally{setBusy(false);}
}
async function save(){
  if(busy||!current||fields.some(f=>selected[f]==null))return;const key=draftKey();setBusy(true);$('save-pair').hidden=true;
  try{
    const result=await api('/api/answer',{method:'POST',body:{client,unitID:current.unit.id,revision:current.unit.revision,...selected,actor:nameInput.value.trim()||'匿名工人'}});
    personal++;localStorage.setItem('sop-personal-pairs',String(personal));sessionStorage.removeItem(key);progress(result.stats);toast(`已保存，总用时 ${formatMinutes(result.unit.duration_min)}`);await next();
  }catch(error){toast(error.message);if(error.status===409)await next();else{$('save-pair').hidden=false;$('pair-hint').textContent='未确认保存成功，选择已保留，请重试。';}}
  finally{setBusy(false);}
}
function choose(field,minutes){
  if(busy||!current||current.unit[field]!=null)return;if(!Number.isFinite(minutes)||minutes<0||minutes>5256000)return toast('请输入有效的非负小时数');
  selected[field]=minutes;stash();renderChoices();if(fields.every(f=>selected[f]!=null))save();
}
function skip(){if(busy||!current)return;stash();skipped.add(String(current.unit.id));toast('已暂时跳过，仍保留为未完成');next();}
document.querySelectorAll('button[data-minutes]').forEach(b=>b.addEventListener('click',()=>choose(b.dataset.field,Number(b.dataset.minutes))));
document.querySelectorAll('.pair-custom').forEach(form=>{form.addEventListener('submit',event=>{event.preventDefault();const f=form.dataset.field,input=$(`${short[f]}-hours`);if(input.value.trim()==='')return toast('请输入小时数');choose(f,Number(input.value)*60);});form.querySelector('input').addEventListener('input',stash);});
$('save-pair').addEventListener('click',save);$('skip-button').addEventListener('click',skip);$('retry-button').addEventListener('click',()=>{skipped.clear();next();});
let touchStart=null;
$('question').addEventListener('touchstart',event=>{touchStart=event.target.closest('input,button,summary,details')?null:{x:event.touches[0].clientX,y:event.touches[0].clientY};},{passive:true});
$('question').addEventListener('touchend',event=>{if(!touchStart)return;const t=event.changedTouches[0];if(touchStart.x-t.clientX>120&&Math.abs(touchStart.y-t.clientY)<60)skip();touchStart=null;},{passive:true});
await accessGate(async()=>{$('worker-main').hidden=false;await next();});
