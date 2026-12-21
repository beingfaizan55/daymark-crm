'use strict';

let leadFilter='', leadView='list';
const leadType=key=>data.leadTypes.find(t=>t.key===key);
const leadById=id=>data.leads.find(r=>r.id===Number(id));
const openLead=r=>!['Lost','Converted'].includes(r.stage);
const leadStaff=()=>data.staff.filter(u=>!['Suspended','Viewer'].includes(u.role)).map(u=>[u.id,u.name]);
const leadPeople=()=>people([...data.records,...data.leads]);
const leadIdentity=r=>({kind:r.kind,id:r.id,version:r.version,revision:data.leadRevision});
const leadMoney=rs=>money(rs.reduce((n,r)=>n+Math.round(r.amount*100),0)/100);

function leadReport(items){
  return `<section class="card"><h2>Lead pipelines · All time</h2>
    <p>Conversion means a lead created a deal or a module record. A deal may still be open.</p>
    <div class="scroll"><table><thead><tr><th>Pipeline</th><th>Open</th><th>Qualified</th><th>Converted</th><th>Lost</th><th>Conversion</th><th>Open value</th></tr></thead>
    <tbody>${data.leadTypes.map(t=>{
      const group=items.filter(r=>r.kind===t.key), open=group.filter(openLead), converted=group.filter(r=>r.stage==='Converted').length;
      return `<tr><td>${btn('leadPipeline',esc(t.pipeline),'flat',t.key)}</td><td>${open.length}</td>
        <td>${open.filter(r=>r.qualified).length}</td><td>${converted}</td><td>${group.filter(r=>r.stage==='Lost').length}</td>
        <td>${percentage(converted,group.length)}</td><td>${leadMoney(open)}</td></tr>`;
    }).join('')}</tbody></table></div></section>`;
}
function leadTaskRow(r){
  return btn('leadOpen',`${avatar(r.name,r.id)}<span class="grow"><b>${esc(r.next)}</b>
    <small>${esc(r.name)} · ${esc(r.title)} · Lead</small><small>${esc(person(r.owner))}</small></span>${badge(r)}`,'row',r.id);
}
function leadDates(){
  return data.leads.filter(r=>r.due&&openLead(r)).map(r=>({date:r.due,time:'',key:r.id,lead:true,
    name:r.title,module:r.name,label:r.next,status:r.stage,owner:r.owner}));
}
function dueLeads(){
  const until=new Date(data.today+'T00:00:00Z');
  until.setUTCDate(until.getUTCDate()+data.automation.lead);
  return leadDates().filter(d=>(d.owner===data.me||(!d.owner&&owner))&&d.date<=until.toISOString().slice(0,10))
    .sort((a,b)=>a.date.localeCompare(b.date));
}
function leadDashboard(){
  if(!data.leads.length)return '';
  const open=data.leads.filter(openLead);
  return `<section class="between wrap card leadStrip"><div><h3>Lead pipeline</h3>
    <small>${open.length} open · ${open.filter(r=>r.qualified).length} qualified · ${leadMoney(open)} estimated</small></div>
    ${btn('page','View leads '+icon('arrow'),'flat','Leads')}</section>`;
}
function leadPage(){
  if(!data.leadTypes.length)return empty('Your workspace owner needs to finish industry setup.');
  if(!leadType(leadFilter))leadFilter=leadView==='board'?data.leadTypes[0].key:'';
  const types=data.leadTypes.map(t=>[t.key,t.pipeline]);
  return `<div class="between wrap filters leadTools">
    ${select('Pipeline','leadPipeline',leadView==='list'?[['','All pipelines'],...types]:types,leadFilter)}
    ${select('Owner','leadOwner',[['','Everyone'],[0,'Unassigned'],...leadStaff()])}
    <div class="flex">${['list','board'].map(mode=>`<button data-act="leadView" data-val="${mode}" aria-pressed="${leadView===mode}">${mode==='list'?'List':'Board'}</button>`).join('')}</div>
    ${owner?btn('leadSettings',icon('Settings')+'Lead settings'):''}</div>
    <div class="flex wrap leadSearch"><input id="leadQuery" type="search" aria-label="Search leads" placeholder="Search leads, contacts, sources or requirements">
      ${select('Show','leadStatus',['All','Open','Qualified','Due or late','Converted','Lost'])}</div>
    <div id="leadResults">${leadResults()}</div>`;
}
function leadResults(query='',uid='',filter='All'){
  const items=data.leads.filter(r=>(!leadFilter||r.kind===leadFilter)&&(!uid||String(r.owner)===uid)&&
    [r.name,r.email,r.title,r.company,r.phone,r.whatsapp,r.source,r.stage,...Object.values(r.values)].join(' ').toLowerCase().includes(query.trim().toLowerCase()));
  const open=items.filter(openLead), qualified=open.filter(r=>r.qualified), due=open.filter(r=>r.due&&r.due<=data.today);
  const list=({All:items,Open:open,Qualified:qualified,'Due or late':due})[filter]||items.filter(r=>r.stage===filter);
  const metrics=[['Open leads',open.length],['Qualified',qualified.length],['Due or late',due.length],['Estimated value',leadMoney(open)]];
  const summary=`<div class="grid stats">${metrics.map(([k,v],i)=>`<div class="card ${i?'':'first'}">${k}<strong>${v}</strong></div>`).join('')}</div>`;
  if(leadView==='board')return summary+pipelineBoard(leadType(leadFilter),list);
  if(!list.length)return summary+`<section class="card">${empty(data.leads.length?'No matching leads.':'Add an enquiry to start tracking leads. Select Board to see each pipeline.')}</section>`;
  return summary+`<section class="card scroll"><table><thead><tr><th>Enquiry</th><th>Lead type</th><th>Stage</th><th>Score</th><th>Owner</th><th>Estimate</th><th>Follow-up</th></tr></thead>
    <tbody>${list.map(r=>`<tr data-act="leadOpen" data-val="${r.id}"><td>${btn('leadOpen',esc(r.title),'flat',r.id)}<small>${esc(r.name)} · ${esc(r.source)}</small></td>
      <td>${esc(leadType(r.kind).name)}</td><td>${esc(r.stage)}</td><td><span class="badge ${r.qualified?'':'gray'}">${r.score} pts${r.qualified?' · Qualified':''}</span></td>
      <td>${esc(person(r.owner))}</td><td>${money(r.amount)}</td><td>${openLead(r)?badge(r):'—'}</td></tr>`).join('')}</tbody></table></section>`;
}
function filterLeads(){
  const results=root.querySelector('#leadResults');
  if(!results)return;
  leadFilter=root.querySelector('[name=leadPipeline]').value;
  results.innerHTML=leadResults(root.querySelector('#leadQuery').value,root.querySelector('[name=leadOwner]').value,root.querySelector('[name=leadStatus]').value);
}
function leadInput(f,value){
  const title=f.label+(f.type==='money'?' ('+data.cfg.currency+')':'')+(f.required?' *':'');
  const attrs={text:'maxlength="254"',number:'type="number" step="any"',money:'type="number" step="0.01" min="0"',
    date:'type="date" max="9999-12-31"',time:'type="time"'};
  return f.type==='choice'?select(title,f.key,[['','Select…'],...f.options],value):
    input(title,f.key,value,attrs[f.type]+(f.required?' required':''));
}
function leadSpecific(t,r){
  return `<div class="grid">${select('Pipeline stage','stage',[...t.stages,'Lost',...(r?.stage==='Converted'?['Converted']:[])],r?.stage)}
    ${select('Source','source',t.sources,r?.source)}</div>
    <h3>${esc(t.name)} requirements</h3>
    <div class="grid">${t.fields.map(f=>leadInput(f,r?.values[f.key])).join('')}</div>
    <div class="leadScore" aria-live="polite"></div>
    ${!r&&t.step?`<small>Leave follow-up empty to schedule “${esc(t.step)}” in ${t.days} days.</small>`:''}`;
}
function updateLeadScore(form,t){
  let score=0;
  for(const f of t.fields){
    const el=form.elements.namedItem(f.key),parent=f.when&&form.elements.namedItem(f.when);
    const show=!parent||(!parent.disabled&&parent.value===f.equals);
    el.closest('label').hidden=!show;
    el.disabled=!show;
    el.required=show&&f.required;
    if(show&&el.value.trim()&&(!f.match||el.value.trim().toLowerCase()===f.match.toLowerCase()))score+=f.points;
  }
  form.querySelector('.leadScore').textContent=score+' pts · '+(score>=t.threshold?'Qualified':'Needs '+(t.threshold-score)+' more points to qualify');
}
function leadEditor(id=0,contactId=0,initialType="",initialStage=""){
  const r=leadById(id), t=leadType(r?.kind||initialType||leadFilter)||data.leadTypes[0];
  const locked=me.role==='Viewer'||r?.stage==='Converted';
  const persons=leadPeople(),contacts=[[0,'New contact'],...persons.map(c=>[c.contactId,c.name+' · '+c.email])];
  if(r)contactId=r.contactId;
  const assigned=leadStaff();
  if(r?.owner&&!assigned.some(([k])=>k===r.owner))assigned.push([r.owner,person(r.owner)+' · inactive']);
  modal.innerHTML=`<form id="saveLead" data-id="${id}" class="stack leadDialog">
    <div class="between"><h2>${r?'Lead #'+id:'New lead'}</h2>${btn('close','Close','flat')}</div>
    <fieldset class="stack" ${locked?'disabled':''}>
    <div class="grid">${select('Lead type','kind',data.leadTypes.map(x=>[x.key,x.name]),t.key)}
      ${input('Enquiry title','title',r?.title,'required maxlength="160" placeholder="What are they looking for?"')}</div>
    ${select('Contact','contactId',contacts,contactId)}
    <section class="stack" id="newLeadPerson">
      <div class="grid">${input('Full name','name','','required maxlength="254"')}${input('Email','email','','required type="email" maxlength="254"')}</div>
      ${input('Company','company','','maxlength="254"')}<div id="leadDuplicate"></div>
    </section>
    <div class="grid">${input('Phone','phone',r?.phone,'maxlength="40"')}${input('WhatsApp','whatsapp',r?.whatsapp,'maxlength="40"')}</div>
    <section id="leadSpecific" class="stack">${leadSpecific(t,r)}</section>
    <div class="grid">${input('Estimated value ('+data.cfg.currency+')','amount',r?.amount,'type="number" min="0" max="9999999999.99" step="0.01"')}
      ${select('Priority','priority',['Low','Normal','High'],r?.priority||'Normal')}
      ${select('Assigned to','owner',[['auto','Apply assignment rule'],[0,'Unassigned'],...assigned],r?.owner??'auto')}
      ${input('Follow-up date','due',r?.due,'type="date" max="9999-12-31"')}</div>
    ${input('Next action','next',r?.next,'maxlength="254"')}
    <label>Notes<textarea name="notes" maxlength="2000">${esc(r?.notes)}</textarea></label>
    </fieldset>
    ${msg}<div class="flex wrap">${locked?'':submit(r?'Save changes':'Save lead')}
    ${r&&!locked&&openLead(r)&&r.qualified?btn('leadConvert','Convert lead','',id):''}
    ${r?btn('customer','Contact history','flat',r.contactId):''}</div>
    ${r?.conversion?conversionLink(r):''}
    </form>
    ${r?`<hr class="divider"><div class="between"><h3>Lead activity</h3>${me.role!=='Viewer'?btn('leadLog','Log interaction','',id):''}</div>
      <div class="leadHistory">${timeline([...r.events].reverse())}</div>`:''}`;
  const form=modal.querySelector('#saveLead'),e=form.elements;
  e.kind.disabled=!!r||!!initialType;
  if(initialStage)e.stage.value=initialStage;
  e.contactId.disabled=!!r;
  function identity(){
    const section=form.querySelector('#newLeadPerson');
    section.hidden=e.contactId.value!=='0';
    for(const el of section.querySelectorAll('input'))el.disabled=section.hidden;
  }
  identity();
  e.contactId.onchange=identity;
  e.email.oninput=()=>{
    const same=persons.find(p=>p.email===e.email.value.trim().toLowerCase());
    form.querySelector('#leadDuplicate').innerHTML=same?btn('leadMatch','Use existing contact · '+esc(same.name),'flat',same.contactId):'';
  };
  e.kind.onchange=()=>{
    form.querySelector('#leadSpecific').innerHTML=leadSpecific(leadType(e.kind.value));
    updateLeadScore(form,leadType(e.kind.value));
  };
  form.oninput=event=>{
    if(event.target!==e.kind)updateLeadScore(form,leadType(e.kind.value));
    const convert=form.querySelector('[data-act=leadConvert]');
    if(convert){convert.disabled=true;convert.textContent='Save changes before converting'}
  };
  updateLeadScore(form,t);
  if(r?.conversion)form.querySelector('.leadScore').textContent=r.score+' pts at conversion';
  modal.showModal();
  modal.scrollTop=0;
}
function conversionLink(r){
  const c=r.conversion;
  if(c.target==='deal'&&data.records.some(d=>d.id===c.id))return btn('edit','Open deal #'+c.id,'',c.id);
  const m=moduleByKey(c.target);
  if(m?.enabled&&m.items.some(x=>x.id===c.id))return btn('moduleItem','Open '+esc(m.name)+' #'+c.id,'',m.key+':'+c.id);
  return '<small>Converted · Destination no longer available to this account.</small>';
}
function conversionDialog(r){
  const t=leadType(r.kind), m=moduleByKey(t.target);
  if(t.target!=='deal'&&!m?.editable)throw Error('Destination unavailable. Ask the owner to review access or the lead type.');
  modal.innerHTML=`<form class="stack leadDialog" id="convertLead" data-id="${r.id}">
    <div class="between"><h2>Convert lead</h2>${btn('close','Cancel','flat')}</div>
    <p>${esc(r.name)} · ${esc(r.title)} · ${r.score} pts</p>
    <h3>${m?esc(m.name)+' · '+esc(m.stages[0]):'New deal · '+money(r.amount)}</h3>
    <p>Conversion closes this enquiry and keeps its history. It can only be converted once.</p>
    ${m?`<div class="grid">${m.fields.map(f=>{
      const field=t.fields.find(x=>x.label.toLowerCase()===f.label.toLowerCase()&&x.type===f.type);
      return leadInput(f,field?r.values[field.key]:'');
    }).join('')}</div>`:''}
    ${msg}${submit(m?'Create module record':'Create deal')}</form>`;
  modal.showModal();
}

function leadSettings(){
  modal.innerHTML=`<div class="stack"><div class="between"><h2>Lead settings</h2>${btn('close','Close','flat')}</div>
    <p>Each type has its own pipeline, form, scoring, assignment and conversion rules.</p>
    ${btn('leadTypeEditor',icon('plus')+'New lead type','primary')}
    <div>${data.leadTypes.map(t=>btn('leadTypeEditor',`<span class="grow"><b>${esc(t.name)}</b>
      <small>${esc(t.pipeline)} · ${t.fields.length} fields · ${t.threshold} pts</small></span>${icon('arrow')}`,'row',t.key)).join('')}</div></div>`;
  modal.showModal();
}
function leadFieldRow(f={}){
  const key=f.key||'f'+crypto.randomUUID().replaceAll('-','');
  const kinds=[['text','Text'],['choice','Choice'],['money','Currency'],['number','Number'],['date','Date'],['time','Time']];
  return `<section class="leadField stack" data-key="${key}">
    <div class="grid">${input('Field label','fieldTitle',f.label,'required maxlength="40"')}
      ${select('Format','format',f.key?kinds.filter(([k])=>k===f.type):kinds,f.type)}</div>
    ${input('Choices · separate with |','options',f.options?.join('|'),'placeholder="Cash|Financing"')}
    <div class="grid">${input('Points','points',f.points??20,'type="number" min="0" max="100" required')}
      ${input('Only score this answer','match',f.match,'placeholder="Any nonempty answer" maxlength="254"')}</div>
    <div class="grid"><label>Show when<select name="when" data-initial="${esc(f.when)}"></select></label>
      ${input('Equals','equals',f.equals,'maxlength="40" placeholder="Exact choice"')}</div>
    <div class="between"><label class="done"><input type="checkbox" name="mandatory" ${f.required?'checked':''}>Required when shown</label>
      ${btn('removeLeadField','Remove field','flat')}</div></section>`;
}
function leadConditions(){
  const choices=[];
  for(const row of modal.querySelectorAll('.leadField')){
    const get=k=>row.querySelector('[name='+k+']');
    const when=get('when'),key=when.dataset.initial??when.value;
    delete when.dataset.initial;
    when.innerHTML='<option value="">Always</option>'+choices.map(([k,v])=>`<option value="${k}">${esc(v)}</option>`).join('');
    when.value=choices.some(([k])=>k===key)?key:'';
    get('equals').disabled=!when.value;
    const choice=get('format').value==='choice';
    get('options').closest('label').hidden=!choice;
    get('options').required=choice;
    if(choice)choices.push([row.dataset.key,get('fieldTitle').value||'Untitled choice']);
  }
}
function leadTypeEditor(key){
  const t=leadType(key), targets=[['deal','New deal'],...activeModules().map(m=>[m.key,m.name])];
  if(t&&!targets.some(([k])=>k===t.target))targets.unshift([t.target,'Disabled module · select another']);
  const routes=[['creator','Lead creator'],['rotate','Round robin · active editors'],['unassigned','Unassigned'],...leadStaff()];
  modal.innerHTML=`<form id="saveLeadType" class="stack leadDialog" data-key="${key}">
    <div class="between"><h2>${t?'Edit lead type':'New lead type'}</h2>${btn('close','Cancel','flat')}</div>
    <div class="grid">${input('Lead type','typeName',t?.name,'required maxlength="40" placeholder="Buyer"')}
      ${input('Pipeline name','pipeline',t?.pipeline,'required maxlength="40" placeholder="Property sales"')}</div>
    <div class="grid"><label>Stages · one per line<textarea name="stages" rows="4" required>${esc(t?.stages.join('\n')||'New\nQualified\nProposal')}</textarea></label>
      <label>Sources · one per line<textarea name="sources" rows="4" required>${esc(t?.sources.join('\n')||'Website\nReferral\nPhone\nOther')}</textarea></label></div>
    <small>Converted and Lost are included. Used stages, sources and field values must be preserved.</small>
    <div class="grid">${select('Automatic assignment','route',routes,t?.route)}
      ${select('Convert into','target',targets,t?.target)}
      ${input('First follow-up','step',t?.step??'Follow up on enquiry','maxlength="254"')}
      ${input('Days after creation','days',t?.days??1,'type="number" required min="0" max="365"')}</div>
    ${input('Minimum score to convert','threshold',t?.threshold??0,'type="number" required min="0" max="2000"')}
    <h3>Form fields and qualification</h3>
    <small>Each answer can earn points. Set an exact answer to score only that value. To show a field conditionally, choose an earlier choice field and enter its matching option.</small>
    <div class="stack" id="leadFields">${(t?.fields||[]).map(leadFieldRow).join('')}</div>
    ${btn('addLeadField',icon('plus')+'Add field')}${msg}${submit('Save lead type')}</form>`;
  const list=modal.querySelector('#leadFields');
  list.onchange=leadConditions;
  leadConditions();
  modal.showModal();
  modal.scrollTop=0;
}
function leadDefinition(form,b){
  const lines=s=>s.split('\n').map(v=>v.trim()).filter(Boolean);
  const fields=[...form.querySelectorAll('.leadField')].map(row=>{
    const get=k=>row.querySelector('[name='+k+']');
    return {key:row.dataset.key,label:get('fieldTitle').value,type:get('format').value,required:get('mandatory').checked,
      points:Number(get('points').value),match:get('match').value.trim(),when:get('when').value,equals:get('equals').value.trim(),
      options:get('options').value.split('|').map(v=>v.trim()).filter(Boolean)};
  });
  return {kind:form.dataset.key,revision:data.leadRevision,name:b.typeName,pipeline:b.pipeline,fields,
    stages:lines(b.stages),sources:lines(b.sources),route:b.route,target:b.target,days:Number(b.days),step:b.step,threshold:Number(b.threshold)};
}
async function submitLead(form,b){
  const r=leadById(form.dataset.id);
  let payload;
  if(form.id==='saveLeadType')payload=leadDefinition(form,b);
  else if(form.id==='saveLead'){
    const t=leadType(form.elements.kind.value);
    const values=Object.fromEntries(t.fields.filter(f=>b[f.key]!==undefined).map(f=>[f.key,b[f.key]]));
    payload={...b,kind:t.key,revision:data.leadRevision,values,id:r?.id||0,version:r?.version,
      contactId:r?.contactId||Number(b.contactId),owner:b.owner==='auto'?'auto':Number(b.owner)};
    if(!r&&form.dataset.chatThread){
      payload.chatThread=Number(form.dataset.chatThread);
      payload.chatVersion=chatCurrent().version;
    }
    if(!r&&payload.contactId)payload.email=leadPeople().find(p=>p.contactId===payload.contactId).email;
  }else if(form.id==='leadNote')payload={...leadIdentity(r),...b};
  else payload={...leadIdentity(r),moduleRevision:data.moduleRevision,destination:b};
  const result=await api(form.id,payload);
  modal.close();
  if(form.id==='saveLeadType'){leadFilter=result.key;if(page==='Pipeline')selectPipeline(result.key)}
  if(form.id==='saveLead'&&leadFilter)leadFilter=payload.kind;
  await refresh();
  if(['leadNote','convertLead'].includes(form.id))leadEditor(result.id);
  notice(({saveLeadType:'Lead type saved',saveLead:'Lead saved',leadNote:'Interaction logged',convertLead:'Lead converted'})[form.id]);
}
function leadAction(a,v){
  switch(a){
    case 'leadOpen':return leadEditor(Number(v));
    case 'leadForContact':return leadEditor(0,Number(v));
    case 'leadMatch':{
      const el=modal.querySelector('[name=contactId]');
      el.value=v;el.onchange();return;
    }
    case 'leadView':leadView=v;paint();return;
    case 'leadPipeline':selectPipeline(v);page='Pipeline';paint();window.scrollTo(0,0);return;
    case 'leadSettings':return leadSettings();
    case 'leadTypeEditor':return leadTypeEditor(v);
    case 'leadConvert':return conversionDialog(leadById(v));
    case 'leadLog':
      modal.innerHTML=`<form class="stack" id="leadNote" data-id="${v}">
        <div class="between"><h2>Log lead interaction</h2>${btn('close','Cancel','flat')}</div>
        ${select('Type','medium',['Note','Call','Meeting','Email','WhatsApp'])}
        <label>Details<textarea name="note" required maxlength="2000"></textarea></label>${msg}${submit('Log interaction')}</form>`;
      modal.showModal();return;
    case 'addLeadField':{
      const list=modal.querySelector('#leadFields');
      if(list.childElementCount>=20)throw Error('Use up to 20 fields.');
      list.insertAdjacentHTML('beforeend',leadFieldRow());leadConditions();list.lastElementChild.querySelector('input').focus();
    }
  }
}
async function moveLead(id,stage,kind){
  const r=leadById(id);
  if(!r||r.kind!==kind||stage===r.stage||r.stage==='Converted')return;
  if(stage==='Converted'){
    if(!r.qualified||!openLead(r))throw Error('Only qualified open leads can be converted.');
    return conversionDialog(r);
  }
  await api('saveLead',{...r,revision:data.leadRevision,stage});
  await refresh();
}
