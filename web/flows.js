'use strict';

const flowTriggers={created:'Lead created',stage:'Stage changed',qualified:'Qualification reached',interaction:'Interaction logged',idle:'Lead inactive'};
const flowOps={eq:'Equals',contains:'Contains',gte:'At least',lte:'At most'};
const flowRules=()=>data.automation.flows||[];
const flowRev=()=>data.automation.flowRevision||0;
function flowFields(t){
  return [{key:'stage',label:'Stage',options:t.stages},{key:'source',label:'Source',options:t.sources},
    {key:'priority',label:'Priority',options:['Low','Normal','High']},{key:'amount',label:'Estimated value',type:'money'},
    {key:'score',label:'Qualification score',type:'number'},...t.fields];
}
function flowSummary(a){
  if(!a)return '';
  const who=k=>({rotate:'Round robin',unassigned:'Unassigned',owner:'Workspace owner',assignee:'Lead assignee'}[k]||person(Number(k)));
  return [a.assign&&who(a.assign),a.priority&&a.priority+' priority',a.next&&a.next+' · '+(a.days?'in '+a.days+'d':'today'),a.notify&&'Alert '+who(a.notify)].filter(Boolean).join(' · ');
}
function flowsPage(){
  const rules=flowRules(), runs=data.automation.runs||[];
  return `<div class="stack flowPage">
    <section class="card stack"><div class="between wrap"><h2>Lead workflows · ${rules.filter(r=>r.enabled).length} active</h2>
    ${btn('page','Deal follow-up settings '+icon('arrow'),'flat','Reminders')}</div>
    <p>Rules run on open leads in the order shown. Later actions can replace an earlier assignment, priority or follow-up.</p>
    ${rules.map(r=>{
      const t=leadType(r.kind);
      const conditions=r.conditions.map(c=>(flowFields(t).find(f=>f.key===c.field)?.label||'Removed field')+' '+flowOps[c.op].toLowerCase()+' '+c.value);
      return `<article class="flowRule stack"><div class="between wrap"><div><small>${esc(t.pipeline)}</small><h2>${esc(r.name)}</h2></div>
        <span class="flowFlag ${r.enabled?'live':''}">${r.enabled?'Active':'Paused'}</span></div>
        <div class="flowPath"><b>When</b><span>${flowTriggers[r.trigger]}${r.trigger==='idle'?' · '+r.minutes+' min':''}</span>
        ${conditions.length?'<b>If</b><span>'+esc(conditions.join(r.match==='all'?' AND ':' OR '))+'</span>':''}
        <b>Then</b><span>${esc(flowSummary(r.yes))}</span>${flowSummary(r.no)?'<b>Else</b><span>'+esc(flowSummary(r.no))+'</span>':''}</div>
        <div class="flex wrap">${btn('flowEdit','Edit','',r.key)}${btn('flowToggle',r.enabled?'Pause':'Resume','',r.key)}${btn('flowDelete','Delete','flat warn',r.key)}</div></article>`;
    }).join('')||'<p>No rules yet. Start with a template or build a workflow for any lead pipeline.</p>'}</section>
    <section class="card stack"><h2>Templates · ${esc(data.cfg.industry)}</h2>
    ${select('Choose a pipeline','templateKind',data.leadTypes.map(t=>[t.key,t.pipeline]))}
    <div class="flex wrap">${btn('flowTemplate','Prioritize qualified leads','','qualified')}${btn('flowTemplate','Flag inactive leads','','idle')}${btn('flowTemplate','Follow up after a stage change','','stage')}</div></section>
    <section class="card stack"><div class="between"><h2>Run history</h2>${btn('flowRefresh','Refresh')}</div>
    <small>Last 100 evaluations · UTC</small>
    ${runs.map(x=>`<div class="row wrap"><div class="grow"><b>${esc(x.name)} · ${esc(x.status)}</b>
      <p>${esc(x.detail)}</p><small>${x.at} · ${flowTriggers[x.trigger]}</small></div>${btn('leadOpen','Lead #'+x.lead,'flat',x.lead)}</div>`).join('')||'<p>No runs yet.</p>'}</section></div>`;
}
function flowComparison(t,c){
  const f=flowFields(t).find(x=>x.key===c.field)||flowFields(t)[0];
  const numeric=['money','number'].includes(f.type);
  const ops=f.options?.length?['eq']:numeric?['eq','gte','lte']:['eq','contains'];
  return select('Compare','op',ops.map(k=>[k,flowOps[k]]),c.op)+
    (f.options?.length?select('Value','value',f.options,c.value):input('Value','value',c.value,'required maxlength="254" '+(numeric?'type="number" step="any"':'')));
}
function flowCondition(t,c={field:'stage'}){
  return `<div class="flowCondition">${select('Field','field',flowFields(t).map(f=>[f.key,f.label]),c.field)}<div class="flowCompare">${flowComparison(t,c)}</div>
    ${btn('flowRemove','Remove','flat warn')}</div>`;
}
function flowBranch(prefix,a={}){
  const staff=leadStaff(), keep=['','No change'];
  return `<section class="stack flowBlock"><h3>${prefix==='yes'?'Then · apply these actions':'Else · when conditions fail (optional)'}</h3>
    <div class="grid">${select('Assignment',prefix+'assign',[keep,['rotate','Round robin'],['unassigned','Unassigned'],...staff],a.assign)}
    ${select('Priority',prefix+'priority',[keep,'Low','Normal','High'],a.priority)}
    ${input('Replace follow-up',prefix+'next',a.next,'maxlength="254" placeholder="Keep current action"')}
    ${input('Due in days',prefix+'days',a.days??0,'type="number" required min="0" max="365"')}
    ${select('Send in-app alert to',prefix+'notify',[['','No alert'],['owner','Workspace owner'],['assignee','Lead assignee'],...staff],a.notify)}
    ${input('Alert message',prefix+'message',a.message,'maxlength="254"')}</div></section>`;
}
function flowEditor(r={}){
  const t=leadType(r.kind)||data.leadTypes[0];
  modal.innerHTML=`<form class="stack" id="saveFlow" data-key="${esc(r.key)}">
    <div class="between"><h2>${r.key?'Edit':'New'} workflow</h2>${btn('close','Cancel','flat')}</div>
    ${input('Workflow name','name',r.name,'required maxlength="80"')}
    <section class="stack flowBlock"><h3>When</h3>
    ${select('Lead pipeline','flowKind',data.leadTypes.map(x=>[x.key,x.pipeline]),t.key)}
    <div class="grid">${select('Trigger','trigger',Object.entries(flowTriggers),r.trigger)}
    ${input('Inactive minutes','minutes',r.minutes||120,'type="number" min="1" max="525600" required')}</div>
    <small id="flowHint"></small></section>
    <section class="stack flowBlock"><div class="between wrap"><h3>If · optional</h3>${btn('flowAdd','+ Condition')}</div>
    ${select('Match','match',[['all','All conditions'],['any','Any condition']],r.match)}
    <div id="flowConditions" class="stack">${(r.conditions||[]).map(c=>flowCondition(t,c)).join('')}</div></section>
    ${flowBranch('yes',r.yes)}<div id="flowElse">${flowBranch('no',r.no)}</div>
    ${select('Status','enabled',[['on','Active'],['off','Paused']],r.enabled===false?'off':'on')}
    ${msg}<div>${submit('Save workflow')}</div></form>`;
  modal.querySelector('[name=flowKind]').dataset.previous=t.key;
  flowVisibility();
  modal.showModal();
}
function flowVisibility(){
  const form=modal.querySelector('#saveFlow'), trigger=form.elements.trigger.value;
  form.elements.minutes.closest('label').hidden=trigger!=='idle';
  form.elements.minutes.disabled=trigger!=='idle';
  form.querySelector('#flowHint').textContent=({
    idle:'Applies to existing open leads too. After the last save or interaction. Runs once per inactive period. Saving or resuming this workflow restarts its timer.',
    qualified:'Includes new leads that already meet the score threshold.',
    stage:'Runs when an existing lead enters another open stage.',
    created:'Runs once when a new open lead is saved.',
    interaction:'Runs when a team member logs an interaction on an open lead.'
  })[trigger];
  const n=form.querySelector('#flowConditions').childElementCount;
  form.querySelector('#flowElse').hidden=!n;
  form.elements.match.closest('label').hidden=n<2;
  form.querySelector('[data-act=flowAdd]').disabled=n>=8;
}
function flowChange(el){
  const t=leadType(el.form.elements.flowKind.value);
  if(el.name==='flowKind'){
    const conditions=modal.querySelector('#flowConditions');
    if(conditions.childElementCount&&!confirm('Changing pipelines clears the conditions. Continue?')){
      el.value=el.dataset.previous;return;
    }
    conditions.replaceChildren();
    el.dataset.previous=el.value;
  }
  if(el.name==='field')el.closest('.flowCondition').querySelector('.flowCompare').innerHTML=flowComparison(t,{field:el.value});
  flowVisibility();
}
async function flowAction(a,key){
  const rule=flowRules().find(r=>r.key===key);
  if(a==='flowEdit')return flowEditor(rule);
  if(a==='flowRefresh')return refresh();
  if(a==='flowTemplate'){
    const t=leadType(root.querySelector('[name=templateKind]').value), stage=t.stages[1]||t.stages[0];
    const defaults={
      idle:{name:'Review inactive '+t.name,yes:{notify:'owner',message:'No recent activity. Review this enquiry.'}},
      qualified:{name:'Prioritize qualified '+t.name,yes:{priority:'High',next:'Contact qualified lead',days:0}},
      stage:{name:'Follow up · '+stage,conditions:[{field:'stage',op:'eq',value:stage}],yes:{next:'Follow up · '+stage,days:1}}
    };
    return flowEditor({...defaults[key],kind:t.key,trigger:key});
  }
  if(a==='flowAdd'){
    const t=leadType(modal.querySelector('[name=flowKind]').value);
    modal.querySelector('#flowConditions').insertAdjacentHTML('beforeend',flowCondition(t));
    return flowVisibility();
  }
  if(a==='flowDelete'&&!confirm('Delete this workflow? Previous actions and history will remain.'))return;
  await api({flowToggle:'toggleFlow',flowDelete:'deleteFlow',flowDismiss:'dismissAlert'}[a],{key,revision:flowRev()});
  await refresh();
}
async function saveFlow(form,b){
  const conditions=[...form.querySelectorAll('.flowCondition')].map(row=>Object.fromEntries(
    [...row.querySelectorAll('input,select')].map(el=>[el.name,el.value])));
  function branch(prefix){
    const obj={};
    for(const key of ['priority','assign','next','notify'])if(b[prefix+key]?.trim())obj[key]=b[prefix+key];
    if(obj.next)obj.days=Number(b[prefix+'days']);
    if(obj.notify)obj.message=b[prefix+'message'];
    return obj;
  }
  await api('saveFlow',{key:form.dataset.key,revision:flowRev(),leadRevision:data.leadRevision,name:b.name,kind:b.flowKind,
    enabled:b.enabled==='on',trigger:b.trigger,minutes:Number(b.minutes||0),match:b.match,conditions,
    yes:branch('yes'),no:conditions.length?branch('no'):{}});
  modal.close();await refresh();notice('Workflow saved');
}
function flowAlerts(){
  return data.inbox.alerts.map(x=>`<div class="row wrap"><div class="grow"><b>${esc(x.message)}</b>
    <small>Workflow · ${x.at} UTC</small></div>${btn('flowOpen','Lead #'+x.lead,'',x.lead)}${btn('flowDismiss','Dismiss','flat',x.key)}</div>`).join('');
}
