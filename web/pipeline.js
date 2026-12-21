'use strict';

// Only keep the selection and filters for the current signed-in workspace.
const pipeline={scope:'',key:'',owner:'',query:'',filter:'',scroll:0};
function selectPipeline(key){
  Object.assign(pipeline,{scope:data.cfg.id+'/'+data.me,key,owner:'',query:'',filter:'',scroll:0});
}
function pipelineType(){
  if(pipeline.scope!==data.cfg.id+'/'+data.me){
    const first=data.leads.find(openLead)||data.leads[0];
    selectPipeline(data.records.length?'':first?.kind||'');
  }
  if(pipeline.key&&!leadType(pipeline.key))selectPipeline('');
  return leadType(pipeline.key);
}
function pipelineActions(){
  const t=pipelineType();
  if(me.role==='Viewer')return '';
  return (owner?btn('pipeConfigure',icon('Settings')+'Configure'):'')+
    btn('pipeAdd',icon('plus')+(t?'New lead':'New deal'),'primary');
}
function board(){
  const t=pipelineType();
  const options=[['','Deals'],...data.leadTypes.map(x=>[x.key,x.pipeline])];
  if(owner)options.push(['create','+ New lead pipeline…']);
  const filters=[['','All records'],['open','Open'],['due','Due or late'],['missing','No next step'],
    ...(t?[['qualified','Qualified'],['high','High priority']]:[]),['closed','Closed']];
  return `<div class="pipeToolbar">
    ${select('Pipeline','switchPipeline',options,pipeline.key)}
    <label class="pipeSearch">Search
      <span>${icon('search')}<input id="pipeQuery" type="search" value="${esc(pipeline.query)}" placeholder="${t?'Name, source, requirements…':'Name, company, deal…'}"></span>
    </label>
    ${select('Owner','pipeOwner',[['','Everyone'],[0,'Unassigned'],...data.staff.map(s=>[s.id,s.name])],pipeline.owner)}
    ${select('Show','pipeFilter',filters,pipeline.filter)}
    </div><div id="pipeResults">${pipelineResults(t)}</div>`;
}
function pipelineResults(t){
  const q=pipeline.query.toLowerCase().trim();
  const rows=t?data.leads.filter(r=>r.kind===t.key):data.records;
  const items=rows.filter(r=>{
    if(pipeline.owner&&String(r.owner)!==pipeline.owner)return false;
    const open=t?openLead(r):active(r);
    if(pipeline.filter&& !({open,closed:!open,due:open&&r.due&&r.due<=data.today,
      missing:open&&(!r.due||!r.next),qualified:open&&r.qualified,high:open&&r.priority==='High'})[pipeline.filter])return false;
    return !q||[r.name,r.title,r.email,r.company,r.detail,r.stage,r.source,r.phone,r.next,...Object.values(r.values||{})]
      .join(' ').toLowerCase().includes(q);
  });
  const open=items.filter(t?openLead:active);
  const won=items.filter(r=>r.stage===(t?'Converted':'Won'));
  const metrics=[['Open value',leadMoney(open)], [t?'Open leads':'Open deals',open.length],
    t?['Qualified',open.filter(r=>r.qualified).length]:['Due or late',open.filter(outstanding).length],
    t?['Converted',won.length]:['Won value',leadMoney(won)]];
  const target=moduleByKey(t?.target);
  const destination=t?.target==='deal'?'New deal':target?.enabled?target.name:'Unavailable';
  return `<div class="pipeMetrics">${metrics.map(([label,n])=>`<div><small>${label}</small><strong>${n}</strong></div>`).join('')}</div>
    <div class="pipeCaption between wrap">
      <div class="flex wrap"><h2>${esc(t?.pipeline||'Deal pipeline')}</h2>
        <small>${items.length} of ${rows.length} ${t?'leads':'deals'}</small>
        ${pipeline.query||pipeline.filter||pipeline.owner?btn('pipeClear','Clear filters','flat'):''}</div>
      ${t?`<small>${esc(t.name)} · Qualifies at ${t.threshold} pts · Converts to ${esc(destination)}</small>`:''}
    </div>${pipelineBoard(t,items)}`;
}
function pipelineBoard(t,items){
  const stages=t?[...t.stages,'Converted','Lost']:data.stages;
  const colors=['#3386ad','#9281cc','#d38a36','#298884','#b16c91','#7589b5'];
  const groups=indexDeals(items,'stage');
  const lanes=stages.map((stage,i)=>{
    const closed=i>=stages.length-2;
    const color=closed?(i===stages.length-1?'#bc6362':'#22835e'):colors[i%colors.length];
    const rows=groups.get(stage)||[];
    const add=!closed&&me.role!=='Viewer';
    return `<section class="lane" style="--accent:${color}" ${t?'data-lead-stage="'+esc(stage)+'"':'data-lane="'+i+'"'}>
      <div class="pipeLaneHead"><div class="flex"><i></i><h3>${esc(stage)}</h3><span>${rows.length}</span></div>
        <div class="between"><b>${leadMoney(rows)}</b>${add?`<button class="pipePlus" data-act="pipeAdd" data-val="${i}" aria-label="Add to ${esc(stage)}">${icon('plus')}</button>`:''}</div>
      </div>
      ${rows.map(r=>pipelineCard(r,t,stages)).join('')||`<div class="pipeEmpty">${closed?(t&&stage==='Converted'?'No conversions yet':'No records'):'No '+(t?'leads':'deals')+' in this stage'}</div>`}
    </section>`;
  });
  return `<div class="pipeBoard" data-kind="${t?.key||''}">
    <div class="pipeJump" role="group" aria-label="Jump to stage">
      ${stages.map((s,i)=>btn('pipeJump',esc(s)+' <b>'+(groups.get(s)?.length||0)+'</b>','',i)).join('')}
    </div>
    <div class="kanban" tabindex="0" aria-label="Pipeline stages" style="--lanes:${stages.length}">${lanes.join('')}</div></div>`;
}
function pipelineCard(r,t,stages){
  const open=t?openLead(r):active(r);
  const editable=me.role!=='Viewer'&&(!t||r.stage!=='Converted');
  const title=r.title||r.company||r.name;
  const details=t?t.fields.filter(f=>r.values[f.key]).slice(0,2).map(f=>
    `<small>${esc(f.label)} · ${esc(displayValue(f,r.values[f.key]))}</small>`).join(''):
    r.detail?`<small>${esc(data.cfg.field)} · ${esc(r.detail)}</small>`:'';
  const who=person(r.owner);
  return `<article class="pipeCard" data-id="${r.id}">
    <button type="button" class="tile" draggable="${editable}" data-act="${t?'leadOpen':'edit'}" data-val="${r.id}">
      <span class="between wrap"><strong>${money(r.amount)}</strong>
      ${t?`<span class="badge ${r.qualified?'':'gray'}">${r.score} pts${r.qualified?' · Qualified':''}</span>`:''}</span>
      <b class="pipeTitle">${esc(title)}</b>
      ${r.title||r.company?`<small>${esc(r.name)}${r.title&&r.company?' · '+esc(r.company):''}</small>`:''}
      ${t?`<small>${esc(r.source)} · ${esc(r.priority)} priority</small>`:''}
      ${details}
      ${open?`<span class="pipeNext">${esc(r.next||'No next step')}</span>
        <span class="pipeDate ${r.due&&r.due<data.today?'late':''}">${icon('Calendar')}${r.due?(r.due===data.today?'Today':day(r.due)):'No date'}</span>`:
        `<span class="pipeNext">${esc(r.stage)}${r.closedOn?' · '+day(r.closedOn):''}</span>`}
    </button>
    <div class="pipeFoot">${avatar(who,r.owner)}<small title="${esc(who)}">${esc(who)}</small>
      ${editable?`<select aria-label="Move ${esc(title)} to stage" class="pipeMove">
        <option value="">Move →</option>${stages.map((s,i)=>s===r.stage?'':`<option value="${i}">${esc(s)}</option>`).join('')}</select>`:''}
    </div></article>`;
}
function filterPipeline(){
  pipeline.query=root.querySelector('#pipeQuery').value;
  pipeline.owner=root.querySelector('[name=pipeOwner]').value;
  pipeline.filter=root.querySelector('[name=pipeFilter]').value;
  root.querySelector('#pipeResults').innerHTML=pipelineResults(pipelineType());
  pipeline.scroll=0;
  restorePipeline();
}
function pipelineAction(a,v){
  const t=page==='Pipeline'?pipelineType():leadType(leadFilter);
  if(a==='pipeClear'){selectPipeline(pipeline.key);return paint()}
  if(a==='pipeConfigure')return t?leadTypeEditor(t.key):act('page','Settings');
  if(a==='pipeJump'){
    const board=root.querySelector('.kanban'),lane=board.children[Number(v)];
    board.scrollLeft+=lane.getBoundingClientRect().left-board.getBoundingClientRect().left;
    lane.querySelector('button')?.focus({preventScroll:true});
    if(board.getBoundingClientRect().top>innerHeight*0.65)board.scrollIntoView({block:'start'});
    return;
  }
  if(a==='pipeAdd'){
    const i=Number(v)||0;
    if(t)return leadEditor(0,0,t.key,t.stages[i]);
    return edit(0,null,{stage:data.stages[i]});
  }
}
async function pipelineMove(card,lane){
  const board=card.closest('.pipeBoard');
  if(!board||!board.contains(lane)||me.role==='Viewer'||card.closest('.lane')===lane)return;
  const id=Number(card.dataset.id);
  if(board.dataset.kind)return moveLead(id,lane.dataset.leadStage,board.dataset.kind);
  const r=data.records.find(d=>d.id===id);
  if(!r)return;
  await api('save',{...r,stage:data.stages[lane.dataset.lane]});
  await refresh();
}
function restorePipeline(){
  const board=root.querySelector('#pipeResults .kanban');
  if(!board)return;
  board.scrollLeft=pipeline.scroll;
  board.onscroll=()=>{if(board.isConnected)pipeline.scroll=board.scrollLeft};
}
let draggedCard;
document.addEventListener('dragstart',e=>{
  const tile=e.target.closest('.tile[draggable=true]');
  if(!tile)return;
  draggedCard=tile.closest('.pipeCard');
  e.dataTransfer.setData('text/plain',tile.dataset.val);
  e.dataTransfer.effectAllowed='move';
});
document.addEventListener('dragover',e=>{
  const lane=e.target.closest('.lane');
  if(!lane||!draggedCard?.closest('.pipeBoard')?.contains(lane))return;
  e.preventDefault();
  lane.classList.add('over');
  const board=lane.closest('.kanban'),bounds=board.getBoundingClientRect();
  if(e.clientX>bounds.right-30)board.scrollLeft+=14;
  if(e.clientX<bounds.left+30)board.scrollLeft-=14;
});
document.addEventListener('dragleave',e=>{
  const lane=e.target.closest('.lane');
  if(lane&&!lane.contains(e.relatedTarget))lane.classList.remove('over');
});
document.addEventListener('dragend',()=>{
  draggedCard=null;
  root.querySelectorAll('.over').forEach(el=>el.classList.remove('over'));
});
document.addEventListener('drop',e=>{
  const lane=e.target.closest('.lane');
  if(!lane||!draggedCard)return;
  e.preventDefault();
  lane.classList.remove('over');
  pipelineMove(draggedCard,lane).catch(error);
});
document.addEventListener('change',e=>{
  const field=e.target;
  if(field.name==='switchPipeline'){
    if(field.value==='create'){field.value=pipeline.key;leadTypeEditor('');return}
    selectPipeline(field.value);paint();return;
  }
  if(['pipeOwner','pipeFilter'].includes(field.name))return filterPipeline();
  if(field.matches('.pipeMove')&&field.value){
    const lane=field.closest('.kanban').children[Number(field.value)];
    field.value='';
    pipelineMove(field.closest('.pipeCard'),lane).catch(error);
  }
});
document.addEventListener('input',e=>{if(e.target.id==='pipeQuery')filterPipeline()});
