'use strict';

function activeModules(){
  return data.modules.filter(m=>m.enabled);
}
function moduleByKey(key){
  return data.modules.find(m=>m.key===key);
}
function pageTitle(key){
  return moduleByKey(key)?.name||key;
}
function moduleContact(item){
  return item.contact?(data.byContact.get(item.contact)?.[0]?.name||data.leads.find(r=>r.contactId===item.contact)?.name||'Removed contact'):'';
}
function displayValue(field,value){
  if(!value)return '—';
  if(field.type==='money')return money(Number(value));
  if(field.type==='date')return day(value);
  return value;
}
function stageBar(m){
  const colors=['#247c71','#ec9f54','#828acc','#68b4bf','#bc6871','#798b57'];
  return `<div class="moduleBar">${m.stages.map((s,i)=>{
    const count=m.items.filter(r=>r.status===s).length;
    return count?`<span title="${esc(s)} · ${count}" style="flex:${count};background:${colors[i%colors.length]}"></span>`:'';
  }).join('')}</div>`;
}
function moduleSummary(m){
  const first=m.stages[0],inStage=m.items.filter(i=>i.status===first).length;
  const amount=m.fields.find(f=>f.type==='money');
  const paid=m.key==='mod_commissions'&&m.stages.includes('Paid');
  const included=paid?m.items.filter(r=>r.status==='Paid'):m.items;
  const total=amount?included.reduce((n,r)=>n+Math.round(Number(r.values[amount.key]||0)*100),0)/100:0;
  const due=m.fields.find(f=>f.type==='date');
  const today=due?m.items.filter(r=>r.values[due.key]===data.today).length:0;
  return `<article class="card moduleTile">
    <div class="between">${btn('page',esc(m.name)+icon('arrow'),'flat',m.key)}
      ${m.editable?`<button data-act="moduleItem" data-val="${m.key}" aria-label="Add record to ${esc(m.name)}">${icon('plus')}</button>`:''}</div>
    <div class="flex"><strong>${m.items.length}</strong><small>${esc(first)} · ${inStage}</small></div>
    ${stageBar(m)}
    <small>${amount?(paid?'Paid commissions':esc(amount.label)+' total')+' · '+money(total):due?esc(due.label)+' today · '+today:m.stages.length+' stages'}</small>
  </article>`;
}
function moduleOverview(){
  const enabled=activeModules();
  if(!enabled.length&&!owner)return '';
  const recent=enabled.flatMap(m=>m.items.map(r=>({m,r})))
    .sort((a,b)=>b.r.updated.localeCompare(a.r.updated)||b.r.id-a.r.id).slice(0,3);
  return `<section class="industryPanel">
    <div class="between wrap"><h2>${esc(data.cfg.industry||data.cfg.template)}</h2>
    ${owner?btn('page',icon('Settings')+'Manage modules','flat','Modules'):''}</div>
    ${enabled.length?`<div class="moduleTiles">${enabled.map(moduleSummary).join('')}</div>`:
      '<p>Enable a module or build a custom one to see records here.</p>'}
    ${recent.length?`<div class="moduleRecent"><span class="tag">Recently updated</span>${recent.map(({m,r})=>
      btn('moduleItem',esc(m.name)+' · '+esc(r.name),'flat',m.key+':'+r.id)).join('')}</div>`:''}
  </section>`;
}
function modulePage(m){
  return `<section class="card stack modulePage">
    <div class="between wrap"><h2>${m.items.length} record${m.items.length===1?'':'s'}</h2>
      ${owner?btn('configureModule',icon('Settings')+'Edit module','flat',m.key):m.editable?'':'<span class="badge gray">Read only</span>'}</div>
    ${stageBar(m)}
    <div class="flex wrap filters">${['',...m.stages].map(s=>`<button data-act="moduleFilter" data-val="${esc(s)}" aria-pressed="${!s}">${esc(s||'All')} · ${s?m.items.filter(r=>r.status===s).length:m.items.length}</button>`).join('')}</div>
    <input type="search" id="moduleSearch" placeholder="Search names, contacts and fields" aria-label="Search module records">
    <div class="scroll" id="moduleRows">${moduleRows(m)}</div></section>`;
}
function moduleRows(m,query='',status=''){
  const items=m.items.filter(r=>(!status||status===r.status)&&
    [r.name,moduleContact(r),r.notes,...Object.values(r.values)].join(' ').toLowerCase().includes(query.trim().toLowerCase()));
  if(!items.length)return empty(m.items.length?'No matching records.':m.editable?'Use Add record to get started.':'No records yet.');
  return `<table><thead><tr><th>Name</th><th>Status</th><th>Contact</th>${m.fields.map(f=>`<th>${esc(f.label)}</th>`).join('')}</tr></thead>
    <tbody>${items.map(r=>`<tr data-act="moduleItem" data-val="${m.key}:${r.id}">
      <td>${btn('moduleItem',esc(r.name),'flat',m.key+':'+r.id)}</td><td><span class="badge">${esc(r.status)}</span></td>
      <td>${esc(moduleContact(r)||'—')}</td>${m.fields.map(f=>`<td>${esc(displayValue(f,r.values[f.key]))}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}
function filterModule(){
  const status=root.querySelector('[data-act=moduleFilter][aria-pressed=true]').dataset.val;
  root.querySelector('#moduleRows').innerHTML=moduleRows(moduleByKey(page),root.querySelector('#moduleSearch').value,status);
}
function moduleItemEditor(value){
  const [key,id]=value.split(':');
  const m=moduleByKey(key),r=m.items.find(item=>item.id===Number(id));
  const contacts=[['0','No linked contact'],...leadPeople().map(c=>[c.contactId,c.name+' · '+c.email])];
  modal.innerHTML=`<form class="stack" id="saveModuleItem" data-key="${key}" data-id="${r?.id||0}">
    <div class="between"><h2>${esc(m.name)} · ${r?m.editable?'Edit record':'View record':'New record'}</h2>${btn('close','Close','flat')}</div>
    <fieldset class="stack" ${m.editable?'':'disabled'}>
    ${input('Name','name',r?.name,'required maxlength="160"')}
    <div class="grid">${select('Status','status',m.stages,r?.status)}${select('Contact','contact',contacts,r?.contact)}</div>
    <div class="grid">${m.fields.map(f=>{
      const attrs={text:'maxlength="254"',date:'type="date" max="9999-12-31"',time:'type="time"',money:'type="number" min="0" step="0.01"',number:'type="number" step="any"'};
      return input(f.label+(f.type==='money'?' ('+data.cfg.currency+')':'')+(f.required?' *':''),f.key,r?.values[f.key],attrs[f.type]+(f.required?' required':''));
    }).join('')}</div>
    <label>Notes<textarea name="notes" maxlength="2000" rows="3">${esc(r?.notes)}</textarea></label>
    </fieldset>${msg}
    <div class="between">${m.editable?submit('Save record'):''}${owner&&r?btn('deleteModuleItem','Delete record','warn',value):''}</div>
  </form>`;
  modal.showModal();
}
function modulesPage(){
  return `<section class="card stack"><h2>Sidebar and access</h2>
    <p>Arrange modules in sidebar order. Disabled modules keep their records. Access applies to all team members with the selected role.</p>
    <div>${data.modules.map((m,i)=>`<div class="row wrap moduleSetting">
      <span class="grow"><b>${esc(m.name)}</b><small>${m.items.length} records · ${m.fields.length} fields · ${m.stages.length} stages</small></span>
      <span class="badge ${m.enabled?'':'gray'}">${m.enabled?'Enabled':'Disabled'}</span>
      <div class="flex">${i?btn('moduleUp','↑<span class="sr">Move up</span>','',m.key):''}
      ${i<data.modules.length-1?btn('moduleDown','↓<span class="sr">Move down</span>','',m.key):''}
      ${btn('configureModule','Configure','',m.key)}</div></div>`).join('')}</div></section>`;
}
function moduleField(f={}){
  const types=[['text','Text'],['number','Number'],['money','Currency'],['date','Date'],['time','Time']];
  return `<div class="moduleField" data-key="${f.key||''}">
    ${input('Label','fieldLabel',f.label,'required maxlength="40"')}
    ${select('Type','fieldType',f.key?types.filter(([k])=>k===f.type):types,f.type)}
    <label class="done"><input type="checkbox" name="mandatory" ${f.required?'checked':''}>Required</label>
    ${btn('removeModuleField','Remove','flat')}</div>`;
}
function moduleBuilder(key){
  const m=moduleByKey(key);
  const levels=[['none','No access'],['view','View'],['edit','Edit']];
  modal.innerHTML=`<form id="saveModule" data-key="${key}" class="stack">
    <div class="between"><h2>${m?'Configure module':'New module'}</h2>${btn('close','Cancel','flat')}</div>
    ${input('Module name','name',m?.name,'required maxlength="40" placeholder="e.g. Inspections"')}
    <label class="done"><input type="checkbox" name="enabled" ${!m||m.enabled?'checked':''}>Enable in sidebar and dashboard</label>
    <label>Workflow stages · one per line<textarea rows="3" name="stages" required>${esc(m?.stages.join('\n')||'Planned\nIn progress\nCompleted')}</textarea></label>
    <small>Use up to 12 stages. Move records out of a stage before removing it.</small>
    <div class="between"><h3>Custom fields</h3>${btn('addModuleField',icon('plus')+'Add field')}</div>
    <small>Name, status, contact and notes are included. Saved field types are fixed.</small>
    <div id="moduleFields">${(m?.fields||[]).map(moduleField).join('')}</div>
    <h3>Team access</h3>
    <div class="moduleAccess">${['Manager','Member','Viewer'].map(role=>select(role,role,
      role==='Viewer'?levels.slice(0,2):levels,m?.access[role]||(role==='Viewer'?'view':'edit'))).join('')}</div>
    <small>Owners have full access. Only owners can delete records.</small>${msg}${submit('Save module')}
  </form>`;
  modal.showModal();
}
async function moduleAction(action,value){
  if(action==='moduleItem')return moduleItemEditor(value);
  if(action==='configureModule')return moduleBuilder(value);
  if(action==='addModuleField'){
    const list=modal.querySelector('#moduleFields');
    if(list.childElementCount>=12)throw Error('Use up to twelve fields.');
    list.insertAdjacentHTML('beforeend',moduleField());
    list.lastElementChild.querySelector('input').focus();
    return;
  }
  if(action==='moduleFilter'){
    for(const el of root.querySelectorAll('[data-act=moduleFilter]'))el.setAttribute('aria-pressed',el.dataset.val===value);
    return filterModule();
  }
  if(action==='deleteModuleItem'){
    if(!confirm('Permanently delete this record?'))return;
    const [key,id]=value.split(':');
    const r=moduleByKey(key).items.find(item=>item.id===Number(id));
    await api(action,{module:key,id:r.id,version:r.version,revision:data.moduleRevision});
    notice('Record deleted');
    modal.close();
  }else{
    await api('moveModule',{module:value,delta:action==='moduleUp'?-1:1,revision:data.moduleRevision});
  }
  await refresh();
}
async function submitModule(form,b){
  const key=form.dataset.key, m=moduleByKey(key);
  const body={module:key,revision:data.moduleRevision,name:b.name};
  if(form.id==='saveModule'){
    const fields=[...form.querySelectorAll('.moduleField')].map(row=>({
      key:row.dataset.key,label:row.querySelector('[name=fieldLabel]').value,
      type:row.querySelector('select').value,required:row.querySelector('[name=mandatory]').checked
    }));
    Object.assign(body,{fields,enabled:!!b.enabled,stages:b.stages.split('\n').map(s=>s.trim()).filter(Boolean),
      access:{Manager:b.Manager,Member:b.Member,Viewer:b.Viewer}});
  }else{
    const id=Number(form.dataset.id);
    Object.assign(body,{id,version:m.items.find(r=>r.id===id)?.version,status:b.status,
      contact:Number(b.contact),notes:b.notes,values:Object.fromEntries(m.fields.map(f=>[f.key,b[f.key]]))});
  }
  await api(form.id,body);
  modal.close();
  await refresh();
  notice(form.id==='saveModule'?'Module saved':'Record saved');
}

function collectModuleDates(){
  const dates=[];
  for(const m of activeModules()){
    const time=m.fields.find(f=>f.type==='time');
    for(const f of m.fields.filter(f=>f.type==='date')){
      for(const r of m.items){
        if(r.values[f.key])dates.push({key:m.key+':'+r.id,name:r.name,module:m.name,
          label:f.label,date:r.values[f.key],time:time?r.values[time.key]:'',status:r.status});
      }
    }
  }
  return dates.sort((a,b)=>a.date.localeCompare(b.date)||a.time.localeCompare(b.time));
}
function moduleDatesList(entries){
  return entries.map(e=>btn(e.lead?'leadOpen':'moduleItem',`<span class="grow"><b>${esc(e.name)}</b>
    <small>${esc(e.module)} · ${esc(e.label)} · ${esc(e.status)}</small></span>
    <small>${day(e.date)} ${esc(e.time)}</small>`,'row',e.key)).join('');
}
function dateNotices(){
  const end=new Date(data.today+'T00:00:00Z');
  end.setUTCDate(end.getUTCDate()+data.automation.lead);
  const last=end.toISOString().slice(0,10);
  return data.moduleDates.filter(e=>e.date>=data.today&&e.date<=last);
}
function moduleReminders(){
  const dates=dateNotices();
  if(!dates.length)return '';
  return `<section class="card"><h2>Upcoming module dates · ${dates.length}</h2>
    <p>Workspace dates within your notice period. All statuses are included.</p>
    ${moduleDatesList(dates)}</section>`;
}
