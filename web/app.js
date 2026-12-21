'use strict';
const hosted=location.protocol==='https:';
const root=document.querySelector('#root'), modal=document.querySelector('#modal'), toast=document.querySelector('#toast');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths={
  Inbox:'M3 5h18v14H3z M3 6l9 7 9-7',
  Workflows:'M3 3h7v6H3z M14 15h7v6h-7z M6 9v9h8 M11 15l3 3-3 3',
  Leads:'M3 4h18l-7 8v7l-4 2v-9z',
  Modules:'M4 4h6v6H4z M14 4h6v6h-6z M4 14h6v6H4z M17 14v6 M14 17h6',
  menu:'M3 5h18M3 12h18M3 19h18',
  search:'M17 17l5 5 M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',
  play:'M8 6v12l10-6z M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',
  Overview:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  Companies:'M3 21V3h12v18 M15 9h6v12 M7 7h4 M7 11h4 M7 15h4 M1 21h22',
  Contacts:'M15 21v-3a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v3 M8.5 3a4 4 0 1 0 .01 0 M16 4q6 3 0 7 M17 14q5 1 5 7',
  Pipeline:'M3 5h5v14H3z M10 5h5v10h-5z M17 5h5v6h-5z',
  'Follow-ups':'M21 12a9 9 0 1 1-9-9h1 M8 11l4 4 9-11',
  Billing:'M4 3h16v18l-4-2-4 2-4-2-4 2z M8 8h8 M8 12h8 M8 16h4',
  Documents:'M5 3h9l5 5v13H5z M14 3v6h5 M9 13h6 M9 17h6',
  Account:'M12 3a4 4 0 1 0 .01 0 M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2',
  Settings:'M3 6h4m4 0h10M3 12h10m4 0h4M3 18h4m4 0h10M7 4h4v4H7zM13 10h4v4h-4zM7 16h4v4H7z',
  Reports:'M3 3v18h18 M7 16v-4 M12 16V5 M17 16V9',
  Calendar:'M4 5h16v16H4z M4 10h16 M8 3v4 M16 3v4 M8 14h2 M14 14h2 M8 17h2',
  Reminders:'M4 17h16l-2-4V9a6 6 0 0 0-12 0v4z M10 20h4 M12 1v2',
  Admin:'M12 2l9 4v6q0 6-9 10-9-4-9-10V6z M8 11l3 3 5-5',
  Import:'M4 15v5h16v-5 M12 16V3 M6 9l6-6 6 6',
  Export:'M4 15v5h16v-5 M12 3v12 M6 9l6 6 6-6',
  Activity:'M3 12h5l3-9 4 18 3-9h4',
  Team:'M4 21V3h11v18 M15 10h5v11 M8 7h3 M8 11h3 M8 15h3 M2 21h20',
  plus:'M12 4v16 M4 12h16',exit:'M10 4H4v16h6 M9 12h12 M16 7l5 5-5 5',
  arrow:'M4 12h16 M15 7l5 5-5 5',x:'M6 6l12 12 M18 6 6 18'
};
const icon=k=>`<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[k]||paths.Modules}"/></svg>`;
const logo='<div class="brand"><svg viewBox="0 0 32 32" fill="#aff4cd"><path d="M2 3h11a13 13 0 0 1 0 26H2l8-8h3a5 5 0 0 0 0-10h-3z"/><circle cx="6" cy="16" r="4"/></svg>Daymark</div>';
const btn=(a,t,c='',v='')=>`<button type="button" data-act="${a}" data-val="${esc(v)}" class="${c}">${t}</button>`;
const input=(label,k,v='',attrs='')=>`<label>${esc(label)}<input name="${k}" value="${esc(v)}" ${attrs}></label>`;
const select=(label,k,list,v)=>`<label>${esc(label)}<select name="${k}">${list.map(x=>{let [value,text]=Array.isArray(x)?x:[x,x];return `<option value="${esc(value)}" ${String(v)===String(value)?'selected':''}>${esc(text)}</option>`}).join('')}</select></label>`;
const submit=t=>`<button class="primary">${t}</button>`;
const msg='<div role="alert" class="err"></div>';
let queueOwner='', queuePeriod='all';
let data,me,owner,page='Overview',preview,csv,editing,timer;
async function api(action,body={}){
  const res=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Daymark':'1','X-Config':String(data?.cfg.revision??0),'X-Member':String(data?.me||0)},body:JSON.stringify(body)});
  if(res.status===401&&action!=='login'){modal.close();if(data)auth('login');throw Error('Sign in to continue.')}
  if(res.ok&&['export','downloadDraft','downloadDocument','invoicePDF','invoiceCSV'].includes(action))return res.blob();
  const result=await res.json();
  if(!res.ok)throw Error(result.detail||'Please try again.');
  return result;
}
function notice(t){
  toast.textContent=t;toast.hidden=false;
  clearTimeout(timer);timer=setTimeout(()=>toast.hidden=true,3600);
}
function error(e){
  const node=(modal.open?modal:root).querySelector('.err');
  if(node)node.textContent=e.message;else notice(e.message);
}
const passwordFields=()=>input('New password','password','','type="password" required minlength="10" maxlength="128" autocomplete="new-password" placeholder="10 or more characters"')+
  input('Confirm new password','confirmPassword','','type="password" required minlength="10" maxlength="128" autocomplete="new-password"');
function accountPage(){
  const {email,sessions,hasRecovery}=data.account;
  const other=sessions-1;
  return `<div class="stack account">
    <section class="card"><h2>${esc(me.name)}</h2><p>${esc(email)} · ${esc(me.role)}</p></section>
    <section class="card between wrap"><div class="grow"><h2>Password</h2>
      <p>Changing your password signs you out everywhere and invalidates your recovery code.</p></div>
      ${btn('accountDialog','Change password','','changePassword')}</section>
    <section class="card stack"><div class="between wrap"><h2>Recovery code</h2>
      <span class="badge ${hasRecovery?'':'gray'}">${hasRecovery?'Active':'Not set up'}</span></div>
      <p>Save a single-use code before you forget your password. This pilot cannot send reset emails.</p>
      <div class="flex wrap">${btn('accountDialog',hasRecovery?'Replace code':'Generate recovery code','primary','issueRecovery')}
      ${hasRecovery?btn('accountDialog','Revoke code','warn','revokeRecovery'):''}</div>
    </section>
    <section class="card between wrap"><div class="grow"><h2>Sessions</h2>
      <p>This session and ${other} other active session${other===1?'':'s'}.</p></div>
      ${other?btn('signoutOthers','Sign out other sessions'):''}</section></div>`;
}
function accountDialog(action){
  const info={
    issueRecovery:['Generate recovery code','This replaces any earlier code. Store the new code privately.','Generate code'],
    revokeRecovery:['Revoke recovery code','The saved recovery code will stop working.','Revoke code'],
    changePassword:['Change password','You will need to sign in again and generate a new recovery code.','Change password']
  };
  const [title,description,button]=info[action];
  modal.innerHTML=`<form id="${action}" class="stack">
    <div class="between"><h2>${title}</h2>${btn('close','Cancel','flat')}</div>
    <p>${description}</p>
    <input type="hidden" name="email" autocomplete="username" value="${esc(data.account.email)}">
    ${input('Current password','current','','required type="password" autocomplete="current-password" maxlength="128"')}
    ${action==='changePassword'?passwordFields():''}${msg}${submit(button)}</form>`;
  modal.showModal();
}
async function submitAccount(form,b){
  if(b.password!==b.confirmPassword)throw Error('The new passwords do not match.');
  const action=form.id;
  delete b.confirmPassword;
  const result=await api(action,b);
  if(!form.isConnected)return;
  form.reset();
  if(action==='issueRecovery'){
    data.account.hasRecovery=true;
    paint();
    modal.innerHTML=`<div class="stack"><h2>Save your recovery code</h2>
      <p>You can only see this code now. Keep it private. Anyone with this code and your email can reset your password.</p>
      ${input('Recovery code','generatedCode',result.code,'readonly autocomplete="off"')}
      ${btn('close','I saved my code','primary')}</div>`;
    modal.querySelector('input').select();
  }else if(action==='revokeRecovery'){
    modal.close();data.account.hasRecovery=false;paint();notice('Recovery code revoked');
  }else{
    modal.close();history.replaceState(null,'','#login');auth('login');
    root.querySelector('[name=email]').value=b.email;
    notice('Password updated. Sign in with your new password.');
  }
}
modal.addEventListener('close',()=>{if(!modal.open)modal.replaceChildren()});
const tour=[
  ['Follow-ups','Next actions',[
    ['Mira Patel','Review the website proposal','Overdue'],
    ['James Cole','Send the revised quote','Today'],
    ['Lena Park','Confirm the kickoff date','Tomorrow']]],
  ['Pipeline','Open deals',[
    ['Northline Studio','Discovery','$4,200'],
    ['Oak & Finch','Proposal','$8,500'],
    ['Fieldwork','Proposal','$3,600']]],
  ['Billing','Invoice balances',[
    ['June Studio','Paid in full','$0'],
    ['Alba Design','Partially paid','$850'],
    ['Common Ground','Awaiting payment','$2,000']]]
];
function showPreview(i){
  const [,title,rows]=tour[i];
  const [label,value,copy]=[
    ['Due or overdue','2 tasks','Call Mira first, then send James his quote. Lena’s kickoff can wait until tomorrow.'],
    ['Open pipeline','$16,300','Two proposals account for $12,100. Check in with both clients before the end of the week.'],
    ['Outstanding balance','$2,850','Two clients still have a balance. Record each payment to keep the total up to date.']
  ][i];
  root.querySelector('#tourInfo').innerHTML=`<small>${label}</small><strong>${value}</strong><p>${copy}</p>`;
  root.querySelectorAll('[data-act=previewFeature]').forEach((button,j)=>button.setAttribute('aria-pressed',String(i===j)));
  root.querySelector('#tourRows').innerHTML=`<h2>${title}</h2>${rows.map(([name,task,value],j)=>`
    <div class="tourRow">${avatar(name,j)}<div class="grow"><b>${name}</b><small>${task}</small></div><strong>${value}</strong></div>`).join('')}`;
}
const homeSections=new Map([['home','Home'],['product','Product'],['features','Features'],['faq','FAQ']]);
function markSection(){
  const header=root.querySelector('.homeTop');
  if(!header)return;
  const edge=header.getBoundingClientRect().bottom+26;
  let active='home';
  for(const section of root.querySelectorAll('.home section')){
    if(section.getBoundingClientRect().top<=edge)active=section.id;
  }
  for(const link of header.querySelectorAll('.homeLinks a')){
    if(link.hash==='#'+active)link.setAttribute('aria-current','location');
    else link.removeAttribute('aria-current');
  }
}
window.addEventListener('scroll',markSection,{passive:true});
window.addEventListener('resize',markSection);
function landing(view='home'){
  document.title='Daymark CRM · Sales and follow-ups for small teams';
  const links=Array.from(homeSections,([key,label])=>`<a href="#${key}">${label}</a>`).join('');
  const enter=data?btn('workspace','Open workspace','solid'):btn('login','Sign in '+icon('arrow'),'solid');
  root.innerHTML=`<div class="home" id="home">
    <div class="homeTop homeWidth"><a href="#home" aria-label="Daymark home">${logo}</a><div class="homeLinks">${links}</div><div class="flex">${data?'':btn('join','Join a team')}${enter}</div></div>
    <div class="dawn"><div class="homeWidth pitch">
      <div class="kicker">Sales CRM for small teams</div>
      <h1>Every lead.<br><em>A clear next step.</em></h1>
      <p>Track deals, plan follow-ups and turn proposals into paid invoices in one shared workspace.</p>
      <div class="homeActions">${data?btn('pipelineLink','View pipeline '+icon('arrow'),'solid'):btn('start','Create workspace '+icon('arrow'),'solid')+(hosted?'':btn('demo',icon('play')+'Try the demo','demoBtn'))}</div>
      <small>${data?'You’re signed in.':hosted?'Choose your industry after signing in.':'Try 10 sample deals. No sign-up needed.'}</small>
    </div></div>
    <section class="tour homeWidth" id="product" aria-label="Interactive sample">
      <div class="tourHead"><div><span class="tag">Interactive tour</span><h2>Inside Daymark</h2></div>
        <div class="tourBar">${tour.map(([name],i)=>btn('previewFeature',icon(name)+name,'',i)).join('')}</div>
      </div>
      <div class="tourBody" aria-live="polite"><div id="tourRows"></div><div id="tourInfo"></div></div>
    </section>
    <section class="homeWidth highlights" id="features">${[
      ['Contacts','One customer history','Import a CSV, link people to companies and review past conversations before your next call.'],
      ['Reminders','Follow-ups that stick','Set a next step for each sales stage. Daymark adds it to the deal and reminds the person responsible.'],
      ['Billing','From quote to invoice','Turn an accepted quote into an invoice, record payments and check the remaining balance.']
    ].map(([symbol,title,copy])=>`<article>${icon(symbol)}<h2>${title}</h2><p>${copy}</p></article>`).join('')}</section>
    <section id="faq" class="homeWidth"><h2>Before you start</h2><div>${[
      hosted?['How do I get started?','Create a workspace or join your team with an invitation code.']:['Can I explore without an account?','Yes. Try the demo to explore ten fictional deals. Sign out to leave the demo. Create a workspace to keep your work.'],
      ['How do I bring my team in?','Generate a single-use invitation in Team. A teammate can choose Join a team in a separate browser profile on this computer. Codes expire after 24 hours.'],
      ['Where does my data live?','Your workspace data is stored on the configured database server. Ask your administrator about backups.']
    ].map(([q,a])=>`<details><summary>${q}</summary><p>${a}</p></details>`).join('')}</div></section>
    <div class="homeEnd homeWidth">
      <h2>${data?'Back to your workspace':hosted?'Set up your workspace':'See Daymark in action'}</h2>
      ${data?btn('workspace','Open workspace '+icon('arrow'),'solid'):hosted?btn('start','Create workspace','solid'):btn('demo',icon('play')+'Try the demo','solid')}
    </div>
    <footer class="homeWidth">${logo}<span>Pilot · Fictional data only</span>${enter}</footer>
  </div>`;
  showPreview(0);
  document.getElementById(view).scrollIntoView({behavior:'instant'});
  markSection();
}
function routeHome(){
  modal.close();
  const mode=location.hash.slice(1);
  if(homeSections.has(mode)){
    // Native anchors preserve the tour, expanded answers and browser history.
    if(root.querySelector('.home'))return;
    return landing(mode);
  }
  if(data)return paint();
  if(['login','join','start','recover'].includes(mode))auth(mode);
  else landing();
}
window.addEventListener('hashchange',routeHome);

function auth(mode='login'){
  window.scrollTo(0,0);
  document.title='Daymark · Sign in';
  pipeline.scope='';leadFilter='';leadView='list';reportRange='all';calendarDay='';queueOwner='';queuePeriod='all';
  installation=null;document.body.classList.remove('viewer');mailbox=null;data=null;page='Overview';preview=csv=null;
  const start=mode==='start',login=mode==='login',join=mode==='join',recover=mode==='recover';
  root.innerHTML=`<section class="login">
    <div class="hero">${logo}<h1>Every lead.<br><span>A clear next step.</span></h1><p>Track proposals, assign follow-ups and see which deals need attention today.</p>
    <svg class="art" viewBox="0 0 600 175" fill="none">${Array.from({length:15},(_,i)=>`<path d="M-20 ${120+i*6} Q130 ${-40+i*13} 300 ${105+i*5} T650 ${20+i*7}" stroke="#68cc9b" opacity="${0.7-i*.035}"/>`).join('')}</svg>
    </div>
    <div class="entry"><a class="backHome" href="#home">← Daymark home</a><h1>${start?'Create a workspace':join?'Join a team':recover?'Reset password':'Welcome back'}</h1>
    <form class="stack" id="${mode}">${start?input('Business name','org','','required')+
    select('Currency','currency',['USD','GBP','EUR','CAD','AUD','PKR','AED','INR'])+
    '<small>Choose your industry on the next screen.</small>':''}
    ${join?input('Invitation code','code','','required'):''}
    ${recover?'<p>Enter the single-use code you saved in Account. This pilot does not send reset emails.</p>':''}
    ${login||recover?'':input('Your name','name','','required')}
    ${input('Email','email','','required type="email" autocomplete="username"')}
    ${recover?input('Recovery code','code','','required type="password" autocomplete="off"')+passwordFields():input('Password','password','','required type="password" minlength="10" maxlength="128" placeholder="10 or more characters"')}
    ${msg}${submit(recover?'Reset password':login?'Sign in':start?'Create workspace':'Join workspace')}</form>
    ${login?btn('recover','Forgot password?','flat'):''}
    <div class="links">${login?btn('start','Create workspace','flat'):btn('login','Sign in','flat')}${join?'':btn('join','Join with code','flat')}</div>
    <hr class="divider">${hosted?'':btn('demo','Explore with sample data '+icon('arrow'))}<small style="margin-top:12px;text-align:center">Pilot · Use fictional data and a test password.</small></div>
    </section>`;
}
function industrySetup(){
  document.title='Choose your industry · Daymark';
  const {cfg,industries}=data;
  const choices=Object.keys(industries).filter(k=>k!=='Custom business').sort();
  root.innerHTML=`<section class="login industry">
    <div class="hero">${logo}<h1>Your team.<br><span>Your workflow.</span></h1>
    <p>Share a pipeline with your team. Each workspace keeps its own customers, deals and settings.</p></div>
    <div class="entry">
      <div class="between"><span class="tag">${esc(cfg.name)}</span>${btn('logout','Sign out','flat')}</div>
      <h1>Choose your industry</h1>
      <form class="stack" id="chooseIndustry">
        <p>${cfg.template?'Your existing stages, fields and deals will stay the same.':'Choose a starting pipeline for your team. You can customize stages and fields in Settings.'}</p>
        ${select('Industry','template',[['','Select an industry'],...choices,['Custom business','Other · Enter your own']],cfg.template)}
        <div hidden id="customIndustry">${input('Industry name','industry','','maxlength="40" placeholder="e.g. Marine repair"')}</div>
        <div id="industryPreview" class="card stack" aria-live="polite" hidden></div>
        <div id="chooseModules" hidden></div>
        <label class="done"><input type="checkbox" name="inviteTeam">Go to team invitations after setup</label>
        ${msg}${submit('Open workspace '+icon('arrow'))}
      </form>
    </div></section>`;
  const form=root.querySelector('#chooseIndustry');
  const {template,industry}=form.elements;
  template.required=true;
  function previewIndustry(){
    const custom=template.value==='Custom business';
    industry.required=custom;
    industry.disabled=!custom;
    form.querySelector('#customIndustry').hidden=!custom;
    const choices=form.querySelector('#chooseModules');
    choices.hidden=!template.value;
    choices.innerHTML=!template.value?'':`<h3>Choose modules</h3><small>Change these any time in Modules. Core CRM pages stay available.</small>
      <div class="grid">${data.catalog[template.value].map(name=>`<label class="done"><input type="checkbox" name="selectedModules" value="${esc(name)}" checked>${esc(name)}</label>`).join('')}</div>`;
    const box=form.querySelector('#industryPreview');
    box.hidden=!template.value||!!cfg.template;
    if(box.hidden)return;
    const [field,...middle]=industries[template.value];
    box.innerHTML=`<div class="tag">Your pipeline</div>
      <div class="flex wrap">${['New',...middle].map(s=>'<span class="badge">'+esc(s)+'</span>').join(icon('arrow'))}
      ${icon('arrow')}<span>Won / Lost</span></div>
      <p>Deal field · <b>${esc(field)}</b></p>`;
  }
  template.onchange=previewIndustry;
  previewIndustry();
  window.scrollTo(0,0);
}
const person=id=>data.staff.find(x=>x.id===id)?.name||'Unassigned';
const avatar=(name,i)=>`<div class="avatar a${i%4}">${esc(name.trim().split(/\s+/).slice(0,2).map(x=>x[0]).join('').toUpperCase())}</div>`;
const money=n=>new Intl.NumberFormat('en-US',{style:'currency',currency:data.cfg.currency,maximumFractionDigits:2,minimumFractionDigits:0}).format(n);
const total=rs=>money(rs.reduce((v,r)=>v+r.amount,0));
const active=r=>!['Won','Lost'].includes(r.stage);
const byDue=(a,b)=>Number(!a.due)-Number(!b.due)||a.due.localeCompare(b.due);
const outstanding=r=>active(r)&&r.due&&r.due<=data.today;
const gap=r=>active(r)&&(!r.owner||!r.next||!r.due||r.tasks.some(t=>!t.done&&(!t.next||!t.due)));
function pending(records){
  return records.filter(active).flatMap(r=>r.tasks.flatMap((t,index)=>t.done?[]:[{...r,...t,index}])).sort(byDue);
}
let calendarDay='';
function ownerFilter(){
  const choices=[['','Everyone'],[data.me,'My deals'],[0,'Unassigned'],
    ...data.staff.filter(x=>x.id!==data.me).map(x=>[x.id,x.name])];
  return select('Deal owner','queueOwner',choices,queueOwner);
}
function openDeals(){
  return data.records.filter(r=>active(r)&&(!queueOwner||String(r.owner)===queueOwner));
}
function moveMonth(delta){
  const date=new Date(calendarDay+'T00:00:00Z');
  date.setUTCMonth(date.getUTCMonth()+delta,1);
  if(date.getUTCFullYear()<1||date.getUTCFullYear()>9999)return;
  calendarDay=date.toISOString().slice(0,10);
  paint();
}
function calendar(){
  if(!calendarDay)calendarDay=data.today;
  const month=calendarDay.slice(0,7);
  const first=new Date(month+'-01T00:00:00Z');
  const last=new Date(first);
  last.setUTCMonth(first.getUTCMonth()+1,0);
  const caption=first.toLocaleDateString('en-US',{month:'long',year:'numeric',timeZone:'UTC'});
  const deals=openDeals();
  const tasks=pending(deals);
  const totals=new Map();
  for(const t of tasks)totals.set(t.due,(totals.get(t.due)||0)+1);
  const selected=tasks.filter(t=>t.due===calendarDay);
  const events=[...(queueOwner?[]:data.moduleDates),...leadDates().filter(d=>!queueOwner||String(d.owner)===queueOwner)];
  const byDay=indexDeals(events,'date');
  const scheduled=byDay.get(calendarDay)||[];
  const days=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(d=>`<b>${d}</b>`);
  for(let i=0;i<(first.getUTCDay()+6)%7;i++)days.push('<span></span>');
  for(let n=1;n<=last.getUTCDate();n++){
    const key=month+'-'+String(n).padStart(2,'0');
    const count=totals.get(key)||0, extra=byDay.get(key)?.length||0;
    days.push(`<button class="date-cell" data-act="day" data-val="${key}" aria-label="${day(key)}, ${count} pending, ${extra} other dates"
      aria-pressed="${key===calendarDay}" ${key===data.today?'aria-current="date"':''}>
      ${n}${count+extra?`<span class="badge ${count&&key<data.today?'red':''}">${count+extra}</span>`:''}</button>`);
  }
  const contacts=deals.map(r=>[r.id,r.name+' · '+r.email+(r.title||linkedDeals(r.contactId).length>1?' · '+dealName(r):'')]);
  return `<div class="between wrap filters">
    <div class="flex wrap">${btn('today','Today')}${input('Jump to date','calendarDay',calendarDay,'type="date" min="0001-01-01" max="9999-12-31"')}</div>
    ${ownerFilter()}</div>
    <div class="split calendar"><section class="card">
      <div class="between"><button aria-label="Previous month" data-act="month" data-val="-1" ${month==='0001-01'?'disabled':''}>‹</button>
      <h2 aria-live="polite">${caption}</h2>
      <button aria-label="Next month" data-act="month" data-val="1" ${month==='9999-12'?'disabled':''}>›</button></div>
      <div class="month-grid">${days.join('')}</div>
      <small>Counts include deal and lead follow-ups and module dates. Red indicates overdue follow-ups. Select Everyone to see module dates.</small>
    </section><section class="card agenda">
      <h2 aria-live="polite">${day(calendarDay)} · ${selected.length+scheduled.filter(d=>d.lead).length} pending</h2>
      ${rows(selected)||empty('No deal follow-ups scheduled for this date.')}
    ${scheduled.length?`<hr class="divider"><h3>Lead follow-ups and module dates</h3>${moduleDatesList(scheduled)}`:''}
      <hr class="divider">
      ${contacts.length?`<div class="stack">${select('Schedule for','scheduleContact',contacts,contacts[0][0])}${btn('schedule',icon('plus')+'Schedule follow-up','primary')}</div>`:'<p>No open deals for this owner.</p>'}
      ${totals.get('')?btn('undated',totals.get('')+' undated '+icon('arrow'),'flat'):''}
    </section></div>`;
}
function followUps(){
  const deals=openDeals();
  const leadTasks=data.leads.filter(r=>openLead(r)&&r.next&&(!queueOwner||String(r.owner)===queueOwner));
  const tasks=[...pending(deals),...leadTasks].sort(byDue);
  const periods=[
    ['all','All',()=>true],
    ['late','Overdue',t=>t.due&&t.due<data.today],
    ['today','Today',t=>t.due===data.today],
    ['future','Upcoming',t=>t.due>data.today],
    ['none','Undated',t=>!t.due]
  ];
  const filtered=tasks.filter(periods.find(([id])=>id===queuePeriod)[2]);
  return `<div class="between wrap filters">
    <div class="flex wrap" role="group" aria-label="Due date">
    ${periods.map(([id,label,match])=>`<button data-act="period" data-val="${id}" aria-pressed="${queuePeriod===id}">${label} ${tasks.filter(match).length}</button>`).join('')}
    </div>${ownerFilter()}</div>
    <div class="split"><section class="card"><h2>Open follow-ups</h2>
    ${filtered.map(r=>r.kind?leadTaskRow(r):rows([r])).join('')||empty('No follow-ups match this view.')}</section>
    <section class="card"><h2>Missing details</h2><p>All open deals for this owner missing a date, next step or owner.</p>
    ${rows(deals.filter(gap))||empty('All open deals have a plan.')}</section></div>`;
}
const day=d=>new Date(d+'T12:00:00').toLocaleDateString('en-US',{month:'short',day:'numeric',year:d.slice(0,4)===data.today.slice(0,4)?undefined:'numeric'});
function badge(r){
  if(!active(r))return `<span class="badge gray">${r.stage}</span>`;
  let d=r.due, style=!d?'gray':d<data.today?'red':d===data.today?'yellow':'';
  return `<span class="badge ${style}">${!d?'No date':d===data.today?'Today':(d<data.today?'Late · ':'')+day(d)}</span>`;
}
const empty=t=>`<div class="empty"><p>${t}</p></div>`;
function rows(list){
  return list.map(r=>`<button data-act="edit" data-val="${r.id}" data-index="${r.index??''}" class="row">${avatar(r.name,r.id)}<span class="grow"><b>${esc(r.next||'Set a next step')}</b><small>${esc(r.name)} · ${esc(r.company||r.email)}${r.title?' · '+esc(r.title):''}</small><small>${esc(person(r.owner))}</small></span>${badge(r)}</button>`).join('');
}
function openFinder(){
  modal.innerHTML=`<div class="stack"><div class="between"><h2>Search workspace</h2>${btn('close','Close','flat')}</div>
    <input id="findAll" aria-label="Search workspace" type="search" placeholder="Search contacts, deals, companies or pages…" autocomplete="off">
    <div id="matches"></div></div>`;
  const field=modal.querySelector('#findAll'),list=modal.querySelector('#matches');
  const destinations=[...root.querySelectorAll('nav button')].map(b=>[pageTitle(b.dataset.val),'Go to page','page',b.dataset.val]);
  const entries=[...destinations,...data.leads.map(r=>[r.title,r.name+' · '+r.email+' · '+leadType(r.kind).name,'leadOpen',r.id]),...activeModules().flatMap(m=>m.items.map(r=>[r.name,m.name+' · '+r.status,'moduleItem',m.key+':'+r.id])),...data.records.map(r=>[r.name,[r.title,r.company,r.email,r.stage].filter(Boolean).join(' · '),'edit',r.id]),
    ...data.companies.map(c=>[c.name,'Company','company',c.id])];
  field.oninput=()=>{
    const q=field.value.toLowerCase().trim();
    const results=q?entries.filter(([name,detail])=>(name+' '+detail).toLowerCase().includes(q)):destinations;
    list.innerHTML=results.slice(0,12).map(([name,detail,action,id])=>btn(action,`<span class="grow"><b>${esc(name)}</b><small>${esc(detail)}</small></span>${icon('arrow')}`,'row',id)).join('')||empty('No matches. Try a different name or email.');
  };
  field.oninput();
  field.onkeydown=e=>{
    if(e.key==='Enter')list.querySelector('button')?.click();
    if(e.key==='ArrowDown'){e.preventDefault();list.querySelector('button')?.focus()}
  };
  list.onkeydown=e=>{
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){
      e.preventDefault();
      (e.key==='ArrowDown'?e.target.nextElementSibling:e.target.previousElementSibling||field)?.focus();
    }
  };
  modal.showModal();field.focus();
}
document.addEventListener('keydown',e=>{
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&root.querySelector('.shell')&&!modal.open){
    e.preventDefault();openFinder();
  }
});
function distribution(lanes,open){
  const colors=['#207c78','#ef965d','#7f88c4','#55abc7','#d3686d','#c7ab45','#a574ae','#529462','#5772a2'];
  let start=0;
  const stops=lanes.map((list,i)=>{
    const end=start+100*list.length/(open.length||1),segment=colors[i]+' '+start+'% '+end+'%';
    start=end;return segment;
  });
  return `<div class="ring" style="background:${open.length?'conic-gradient('+stops.join(',')+')':'#eef2f0'}"><div><b>${open.length}</b><small>Open deals</small></div></div>
    ${lanes.map((list,i)=>`<div class="stageLegend"><i style="background:${colors[i]}"></i><span class="grow">${esc(data.stages[i])} · ${list.length}</span><b>${total(list)}</b></div>`).join('')}`;
}
function overview(){
  const rs=data.records, open=rs.filter(active), tasks=pending(open), due=tasks.filter(outstanding), won=rs.filter(r=>r.stage==='Won');
  const stats=[['Open pipeline',total(open),open.length+' active deals','Pipeline'],['Won value',total(won),won.length+' won deals','Pipeline'],['Due or late',due.length,due.filter(r=>r.due<data.today).length+' overdue','Follow-ups'],['Contacts',leadPeople().length,uniquePeople(rs.filter(gap))+' missing details','Contacts']];
  const lanes=data.stages.slice(0,-2).map(s=>open.filter(r=>r.stage===s));
  return ` ${leadDashboard()}${moduleOverview()}<div class="grid stats">${stats.map(([title,value,sub,link],i)=>btn('page',`<span class="between">${title}${icon(link)}</span><strong>${value}</strong><small>${sub}</small>`,'card '+(!i?'first':''),link)).join('')}</div>
    <div class="split"><section class="card"><div class="between"><h2>Follow-up queue</h2>${btn('page','View all '+icon('arrow'),'flat','Follow-ups')}</div>
    ${!rs.length?`<div class="empty"><h3>Start your pipeline</h3><p>Add your first contact${can('import')?' or preview a CSV file':''}.</p>${btn('edit','Add contact','primary')}${can('import')?btn('page','Import CSV','','Import'):''}</div>`:rows(due.slice(0,5))||empty('No follow-ups due today.')}
    ${tasks.some(r=>r.due>data.today)?'<hr class="divider"><p class="tag">Coming up</p>'+rows(tasks.filter(r=>r.due>data.today).slice(0,3)):''}</section>
    <div class="stack" style="align-content:start"><section class="card"><h2>Pipeline by stage</h2>${distribution(lanes,open)}
    ${btn('page','Open pipeline '+icon('arrow'),'flat','Pipeline')}</section>
    <section class="card"><h2>Record health</h2><p>Open deals missing a next step, date or owner</p>
    ${rows(rs.filter(gap).slice(0,3))||empty('No incomplete open deals.')}${rs.filter(gap).length>3?btn('page','Review all','flat','Follow-ups'):''}</section></div></div>`;
}
const uniquePeople=rs=>new Set(rs.map(r=>r.contactId)).size;
const dealName=r=>r.title||'Deal #'+r.id;
const linkedDeals=cid=>data.byContact.get(cid)||[];
function indexDeals(records,key){
  const index=new Map();
  for(const record of records){
    if(!index.has(record[key]))index.set(record[key],[]);
    index.get(record[key]).push(record);
  }
  return index;
}
function people(rs){
  const groups=new Map();
  for(const r of rs)if(!groups.has(r.contactId))groups.set(r.contactId,r);
  return Array.from(groups.values());
}
function contacts(rs){
  const list=people(rs);
  return `<table><thead><tr><th>Contact</th><th>Customer</th><th>Company</th><th>Stage</th><th>Value</th><th>Owner</th><th>Follow-up</th></tr></thead>
    <tbody>${list.map(r=>{
      const deals=linkedDeals(r.contactId),many=deals.length>1;
      if(!deals.length)return `<tr data-act="customer" data-val="${r.contactId}">
        <td>${btn('customer',esc(r.name),'flat',r.contactId)}<small>${esc(r.email)}</small></td>
        <td>${btn('customer','Lead history','flat',r.contactId)}</td><td>${esc(r.company)}</td>
        <td colspan="4">Lead contact · No deals yet</td></tr>`;
      return `<tr data-act="${many?'customer':'edit'}" data-val="${many?r.contactId:r.id}">
        <td>${btn(many?'customer':'edit',esc(r.name),'flat',many?r.contactId:r.id)}<small>${esc(r.email)}</small></td>
        <td>${btn('customer',deals.length+(many?' deals':' deal')+' · History','flat',r.contactId)}</td>
        <td>${esc(r.company)}</td><td>${many?deals.filter(active).length+' open':esc(r.stage)}</td>
        <td>${many?total(deals.filter(active))+' open':money(r.amount)}</td>
        <td>${many?'See deals':esc(person(r.owner))}</td><td>${many?'See deals':badge(r)}</td></tr>`;
    }).join('')}</tbody></table>${list.length?'':empty('No matching contacts.')}`;
}
function companies(query=''){
  const matches=data.companies.filter(c=>[c.name,c.phone,c.website].join(' ').toLowerCase().includes(query));
  const allByCompany=indexDeals(leadPeople(),'companyId');
  return matches.map(c=>{
    const deals=data.byCompany.get(c.id)||[];
    return `<button class="row" data-act="company" data-val="${c.id}">
    ${avatar(c.name,c.id)}<span class="grow"><b>${esc(c.name)}</b>
    <small>${allByCompany.get(c.id)?.length||0} contacts · ${deals.length} deals</small></span>
    <span class="company-value"><b>${total(deals.filter(active))}</b><small>Open pipeline</small></span>${icon('arrow')}</button>`;
  }).join('')||empty('No companies found.');
}
function editCompany(id){
  const c=data.companies.find(c=>c.id===id)||{};
  const contacts=id?leadPeople().filter(r=>r.companyId===id):[];
  modal.innerHTML=`<form class="stack" id="saveCompany" data-id="${id}" data-version="${c.version||0}">
    <div class="between"><h2>${id?'Company details':'Add company'}</h2>${btn('close','Close','flat')}</div>
    ${input('Company name','name',c.name,'required maxlength="254"')}
    <div class="grid">${input('Website','website',c.website,'maxlength="254"')}${input('Phone','phone',c.phone,'maxlength="60"')}</div>
    <label>Company notes<textarea name="notes" rows="3" maxlength="2000">${esc(c.notes)}</textarea></label>
    ${msg}<div class="between wrap"><div>${owner&&id&&!contacts.length?btn('removeCompany','Delete company','warn',id):''}</div>${submit('Save company')}</div>
    </form>${id?`<hr class="divider"><div class="between wrap"><h3>Linked contacts</h3>${btn('companyContact','Add contact','flat',id)}</div>
    ${contacts.map(r=>`<button class="row" data-act="customer" data-val="${r.contactId}"><span class="grow">${esc(r.name)}<small>${esc(r.email)}</small></span>${icon('arrow')}</button>`).join('')||empty('No linked contacts yet.')}`:''}`;
  if(me.role==='Viewer')modal.querySelectorAll('input,textarea').forEach(el=>el.disabled=true);
  modal.showModal();
}
let mailbox;
const mailKey=m=>({contactId:mailbox.cid,id:m.id,version:m.version,recipient:m.recipient});
async function openMail(cid,selected,feedback=''){
  modal.innerHTML='<p>Opening email…</p>';
  modal.showModal();
  const loading=modal.firstElementChild;
  const res=await api('mailList',{contactId:cid});
  if(!loading.isConnected)return;
  mailbox={...res,cid};
  if(selected)return reviewMessage(selected);
  modal.innerHTML=`<div class="stack mail">
    <div class="between"><h2>Customer email</h2>${btn('close','Close','flat')}</div>
    <p>${esc(res.recipient)}</p>
    ${feedback?`<p role="status" class="mail-status">${esc(feedback)}</p>`:''}
    ${res.sender?`<p>${res.local?'Local test server':'Sender'} · ${esc(res.sender)}</p>`:
    '<p>SMTP is off. Save a draft, then download it to open in your email app.</p>'}
    ${btn('compose',icon('plus')+'Compose email','primary')}
    <section><h3>Drafts and submissions</h3>
    ${res.items.map(m=>`<button class="row" data-act="reviewMail" data-val="${m.id}"><span class="grow"><b>${esc(m.subject)}</b>
      <small>${esc(m.updated)} UTC</small></span><span class="badge ${m.status==='Accepted'?'':m.status==='Draft'?'gray':'yellow'}">${m.status}</span></button>`).join('')||empty('No messages yet.')}</section>
    ${msg}${btn('customer','Back to customer','flat',cid)}</div>`;
}
function compose(id){
  const m=mailbox.items.find(x=>x.id===id);
  modal.innerHTML=`<form id="saveDraft" data-id="${id}" class="stack mail">
    <div class="between"><h2>${m?'Edit draft':'Compose email'}</h2>${btn('mail','Cancel','flat',mailbox.cid)}</div>
    <p>To · ${esc(mailbox.recipient)}</p>
    ${m&&m.recipient!==mailbox.recipient?'<p class="mail-status">The contact email changed. Saving will update the recipient.</p>':''}
    ${input('Subject','subject',m?.subject,'required maxlength="200"')}
    <label>Message<textarea name="body" rows="8" maxlength="10000" required>${esc(m?.body)}</textarea></label>
    <small>Saving a draft does not send email. Only you can open your drafts.</small>
    ${msg}${submit('Save draft')}</form>`;
  modal.querySelector('[name=subject]').focus();
}
function reviewMessage(id){
  const m=mailbox.items.find(x=>x.id===id);
  if(!m)throw Error('Message unavailable. Reopen the outbox.');
  const editable=['Draft','Failed'].includes(m.status);
  const changed=m.recipient!==mailbox.recipient;
  const status={
    Accepted:'Accepted by the mail server. Inbox delivery is unconfirmed.',
    Sending:'Submission in progress. Reopen customer email to check the result.',
    Failed:'Submission failed. Check the SMTP settings and recipient before retrying.',
    Unknown:'Submission could not be confirmed. Check the mail server before sending another message.',
    Draft:changed?'Recipient changed. Edit and save again before sending.':mailbox.sender?'Review the message before sending.':'SMTP is off. Download a draft to use your own mail app.'
  };
  modal.innerHTML=`<div class="stack mail"><div class="between"><h2>${m.status==='Draft'?'Review draft':m.status}</h2>
    ${btn('mail','Back','flat',mailbox.cid)}</div>
    ${mailbox.sender&&editable?`<p>From · ${esc(mailbox.sender)}${mailbox.local?' · Local test server':''}</p>`:''}
    <p>To · ${esc(m.recipient)}</p><h3>${esc(m.subject)}</h3><div class="message-body">${esc(m.body)}</div>
    <p class="mail-status">${esc(status[m.status])}</p>${msg}
    ${editable?`<div class="flex wrap">${btn('compose','Edit draft','',id)}
    ${changed?'':btn('downloadDraft','Download .eml','',id)}
    ${btn('discardDraft','Discard','warn',id)}</div>
    ${mailbox.sender&&!changed?btn('sendMail',mailbox.local?'Submit to test server':'Send email','primary',id):''}`:''}</div>`;
}
async function mailAction(action,id){
  const m=mailbox.items.find(x=>x.id===id);
  const key=mailKey(m);
  if(action==='downloadDraft'){
    const url=URL.createObjectURL(await api(action,key));
    const link=document.createElement('a');link.href=url;link.download='daymark-draft.eml';link.click();
    setTimeout(()=>URL.revokeObjectURL(url),2000);return;
  }
  if(action==='discardDraft'){
    if(!confirm('Discard this draft permanently?'))return;
    await api(action,key);return openMail(key.contactId);
  }
  if(!confirm(`Send “${m.subject}” to ${m.recipient} from ${mailbox.sender} now?`))return;
  const node=modal.querySelector('.mail');
  node.inert=true;
  try{
    const result=await api('sendMail',{...key,sender:mailbox.sender,confirm:true});
    if(node.isConnected)await openMail(key.contactId,id);
  }finally{node.inert=false}
}
function timeline(events){
  return events.map(e=>`<div class="event"><small>${esc(e.actor)} · ${esc(e.at)} UTC</small>${esc(e.description)}</div>`).join('');
}
async function customer(cid){
  const deals=linkedDeals(cid),inquiries=data.leads.filter(l=>l.contactId===cid),r=deals[0]||inquiries[0];
  if(!r)throw Error('Contact unavailable. Refresh to try again.');
  modal.innerHTML=`<div class="stack customer"><div class="between">
    <div class="grow"><h2>${esc(r.name)}</h2><p>${esc(r.email)}</p></div>${btn('close','Close','flat')}</div>
    ${r.companyId?`<div>${btn('company',esc(r.company)+' '+icon('arrow'),'flat',r.companyId)}</div>`:''}
    <section><div class="between wrap"><h3>Leads · ${inquiries.length}</h3>
      ${me.role!=='Viewer'?btn('leadForContact',icon('plus')+'New lead','',cid):''}</div>
      ${inquiries.map(l=>btn('leadOpen',`<span class="grow">${esc(l.title)}<small>${esc(leadType(l.kind).name)} · ${esc(l.stage)}</small></span>${icon('arrow')}`,'row',l.id)).join('')}</section>
    <section><div class="between wrap"><h3>Deals · ${total(deals.filter(active))} open</h3>
    ${btn('addDeal',icon('plus')+'Add deal','primary',cid)}</div>
    ${deals.map(d=>`<button class="row" data-act="edit" data-val="${d.id}"><span class="grow"><b>${esc(dealName(d))}</b>
    <small>${esc(d.stage)} · ${esc(person(d.owner))}</small></span>${money(d.amount)}${icon('arrow')}</button>`).join('')}</section>
    ${owner?btn('mail','Customer email','',cid):''}
    ${me.role!=='Viewer'?btn('chatNew','Open shared conversation','',cid):''}
    <details><summary>Documents</summary><div class="stack">
    ${documentRows(data.documents.filter(d=>deals.some(r=>r.id===d.deal)))}
    ${deals.length?btn('newDoc','New document','',r.id):''}</div></details>
    <form id="interaction"  class="stack" data-cid="${cid}"><h3>Log an interaction</h3>
    ${select('Type','kind',['Note','Call','Meeting','Email'],'Note')}
    <label>Details<textarea name="note" rows="2" required maxlength="2000"></textarea></label>
    ${msg}${submit('Log interaction')}</form>
    <section><h3>Customer history</h3><div id="timeline">Loading…</div></section></div>`;
  modal.showModal();
  const box=modal.querySelector('#timeline');
  const result=await api('history',{contactId:cid});
  if(box.isConnected&&box.textContent==='Loading…')box.innerHTML=timeline(result.events);
}
let reportRange='all';
const percentage=(part,whole)=>whole?(100*part/whole).toLocaleString('en-US',{maximumFractionDigits:1})+'%':'—';
const valueOfDeals=list=>list.reduce((sum,r)=>sum+Math.round(r.amount*100),0)/100;
function reports(){
  const records=data.records.filter(r=>!queueOwner||String(r.owner)===queueOwner);
  const open=records.filter(active);
  const allClosed=records.filter(r=>!active(r));
  const allWon=uniquePeople(allClosed.filter(r=>r.stage==='Won'));
  const leads=uniquePeople(records);
  const missing=allClosed.filter(r=>!r.closedOn);
  const months=[];
  const end=new Date(data.today.slice(0,7)+'-01T00:00:00Z');
  for(let i=0;i<(Number(reportRange)||6);i++){
    months.unshift({key:end.toISOString().slice(0,7),label:end.toLocaleDateString('en-US',
      {month:'short',year:'numeric',timeZone:'UTC'})});
    end.setUTCMonth(end.getUTCMonth()-1);
  }
  const closed=allClosed.filter(r=>reportRange==='all'||r.closedOn>=months[0].key+'-01');
  const won=closed.filter(r=>r.stage==='Won');
  const stats=[
    ['Won deal value',total(won),won.length+' won deals'],
    ['Win rate',percentage(won.length,closed.length),won.length+' of '+closed.length+' closed'],
    ['Lost deals',closed.length-won.length,'In selected period'],
    ['Average win',won.length?money(valueOfDeals(won)/won.length):'—','Per won deal']
  ];
  for(const m of months)m.value=valueOfDeals(won.filter(r=>r.closedOn?.startsWith(m.key)));
  const max=Math.max(1,...months.map(m=>m.value));
  const staff=[...data.staff,{id:0,name:'Unassigned'}].filter(u=>!queueOwner||String(u.id)===queueOwner);
  const team=staff.map(u=>{
    const current=open.filter(r=>r.owner===u.id);
    const outcomes=closed.filter(r=>r.owner===u.id);
    const wins=outcomes.filter(r=>r.stage==='Won');
    return `<tr><td>${esc(u.name)}</td><td>${current.length}</td><td>${total(current)}</td>
      <td>${wins.length}</td><td>${outcomes.length-wins.length}</td>
      <td>${percentage(wins.length,outcomes.length)}</td><td>${total(wins)}</td></tr>`;
  });
  const detail=list=>list.map(r=>`<button data-act="edit" data-val="${r.id}" class="row">
    <span class="grow"><b>${esc(r.name)}${r.title?' · '+esc(r.title):''}</b><small>${esc(person(r.owner))} · ${r.closedOn?day(r.closedOn):'Date unknown'}</small></span>
    <span class="badge ${r.stage==='Lost'?'gray':''}">${r.stage}</span>${money(r.amount)}</button>`).join('');
  return `<div class="flex filters wrap">
    ${select('Close date','reportRange',[['all','All time'],['1','This month'],['3','Last 3 months'],['6','Last 6 months'],['12','Last 12 months']],reportRange)}
    ${ownerFilter()}</div>
    <div class="grid stats report-stats">${stats.map(([name,value,note],i)=>`<div class="card ${i?'':'first'}">${name}<strong>${value}</strong><small>${note}</small></div>`).join('')}</div>
    <div class="stack reports">
      ${data.leads.length?leadReport(data.leads.filter(r=>!queueOwner||String(r.owner)===queueOwner)):''}
      <section class="card"><h2>Monthly won deal value</h2>
      <p>${months[0].label} – ${months.at(-1).label} · ${data.cfg.currency} · Current month to date</p>
      <div class="trend">${months.map(m=>`<div class="month-value" data-month="${m.key}"><span>${m.label}</span>
        <div class="bar"><div style="width:${100*m.value/max}%"></div></div><b>${money(m.value)}</b></div>`).join('')}</div></section>
      ${missing.length?`<details class="card"><summary>${missing.length} closed without dates</summary>
      <p>Included only in all-time totals. Open a deal to add its close date.</p>${detail(missing)}</details>`:''}
      <section class="card conversion"><h2>Contact wins · All time</h2>
      <p>${allWon} contacts with a win out of ${leads} contacts.</p>
      <strong>${percentage(allWon,leads)}</strong>
      <div class="bar"><div style="width:${100*allWon/(leads||1)}%"></div></div></section>
      <section class="card"><h2>Team performance</h2><p>Current ownership and open pipeline. Won and lost results use the selected close dates.</p>
      <div class="scroll"><table><thead><tr><th>Owner</th><th>Open</th><th>Pipeline</th><th>Won</th><th>Lost</th><th>Win rate</th><th>Won value</th></tr></thead><tbody>${team.join('')}</tbody></table></div></section>
      <section class="card"><h2>Closed deals</h2><p>Win rate is the share of closed deals won. Values reflect estimated sales. Invoice payments are tracked separately.</p>
      ${detail(closed.sort((a,b)=>b.closedOn.localeCompare(a.closedOn)))||empty('No deals closed in this selection.')}</section>
    </div>`;
}
function stageRow(original=''){
  const count=data.records.filter(r=>r.stage===original).length;
  return `<div class="config-row" data-original="${esc(original)}">
    ${input('Stage name','stageLabel',original,'required maxlength="40"')}
    <div class="flex">${btn('moveUp','↑ Move up','flat')}${count?`<small>${count} in use</small>`:btn('discardRow','Remove','flat')}</div></div>`;
}
function fieldRow(f={}){
  const used=f.key&&data.records.some(r=>r[f.key]);
  const types=[['text','Text'],['date','Date'],['number','Number']];
  return `<div class="config-row" data-key="${esc(f.key)}" data-type="${esc(f.type)}">
    ${input('Field label','fieldLabel',f.label,'required maxlength="40"')}
    ${f.key?`<span class="badge gray">${esc(f.type)}</span>`:select('Type','fieldType',types,'text')}
    ${used?'<small>In use</small>':btn('discardRow','Remove','flat')}</div>`;
}
function settings(){
  const c=data.cfg;
  return `<section class="card between wrap leadStrip"><div><h2>Lead management</h2><p>Set up enquiry forms, pipelines, scoring and conversion.</p></div>${btn('leadSettings','Lead settings')}</section><form id="settings"  class="stack">
    <section class="card stack"><h2>Business details</h2><div class="grid">
    ${input('Business name','name',c.name,'required maxlength="120"')}
    ${select('Currency','currency',data.records.length||data.leads.length||data.modules.some(m=>m.items.length)?[c.currency]:['USD','GBP','EUR','CAD','AUD','PKR','AED','INR'],c.currency)}
    </div>
    ${input('Industry','industry',c.industry,'required maxlength="40" list="industryNames"')}
    <datalist id="industryNames">${Object.keys(data.industries).sort().map(k=>`<option value="${esc(k)}"></option>`).join('')}</datalist>
    <small>Changing industry keeps your settings and adds new suggestions under Modules. Currency is locked while leads, deals or module records exist.</small>
    ${!data.records.length&&!data.automation.rules.length?btn('usePreset','Load industry stages and field'):''}</section>
    <div class="grid settings-grid">
    <section class="card stack"><h2>Pipeline stages</h2><p>Rename or reorder up to eight middle stages. Move deals out of a stage before removing it.</p>
    <div><span class="badge">New</span></div>
    <div id="stagesList">${c.middle.map(stageRow).join('')}</div>
    ${btn('newStage',icon('plus')+'Add stage')}
    <div class="flex"><span class="badge">Won</span><span class="badge gray">Lost</span></div></section>
    <section class="card stack"><h2>Contact fields</h2><p>The template field maps to Detail in CSV files. Add up to ten more fields.</p>
    ${input('Template field label','field',c.field,'required maxlength="40"')}
    <div id="fieldsList">${c.fields.map(fieldRow).join('')}</div>
    ${btn('newField',icon('plus')+'Add field')}
    <small>Field types are fixed after saving. Clear saved values before removing a field.</small></section></div>
    ${msg}<div class="flex wrap">${submit('Save settings')}${btn('resetSettings','Discard changes')}</div>
  </form>`;
}
function settingsAction(el){
  const action=el.dataset.act;
  if(action==='usePreset'){
    const form=el.form;
    const name=form.elements.industry.value.trim().toLowerCase();
    const key=Object.keys(data.industries).find(k=>k.toLowerCase()===name)||'Custom business';
    const [field,...middle]=data.industries[key];
    form.elements.field.value=field;
    const list=form.querySelector('#stagesList');
    list.innerHTML=middle.map(()=>stageRow()).join('');
    list.querySelectorAll('input').forEach((input,i)=>input.value=middle[i]);
    notice('Review the '+key+' defaults below, then save settings.');
    return;
  }
  if(action==='resetSettings'){paint();return}
  if(action==='discardRow'){el.closest('.config-row').remove();return}
  if(action==='moveUp'){
    const row=el.closest('.config-row');
    row.previousElementSibling?.before(row);row.querySelector('input').focus();return;
  }
  const stage=action==='newStage';
  const list=document.querySelector(stage?'#stagesList':'#fieldsList');
  if(list.children.length>=(stage?8:10)){notice(stage?'Stage limit reached':'Field limit reached');return}
  list.insertAdjacentHTML('beforeend',stage?stageRow():fieldRow());
  list.lastElementChild.querySelector('input').focus();
}
async function saveSettings(form,b){
  const middle=Array.from(form.querySelectorAll('#stagesList .config-row'),row=>({
    original:row.dataset.original,label:row.querySelector('input').value
  }));
  const fields=Array.from(form.querySelectorAll('#fieldsList .config-row'),row=>({
    key:row.dataset.key,label:row.querySelector('input').value,
    type:row.dataset.type||row.querySelector('select').value
  }));
  await api('settings',{revision:data.cfg.revision,name:b.name,industry:b.industry,currency:b.currency,field:b.field,middle,fields});
  await refresh();notice('Workspace settings saved');
}
function customInput(f,r){
  const attrs={text:'maxlength="254"',number:'type="number" step="any"',date:'type="date" max="9999-12-31"'};
  return input(f.label,f.key,r[f.key],attrs[f.type]);
}
const docNumber=d=>'#'+String(d.id).padStart(5,'0');
const docById=id=>data.documents.find(d=>d.id===Number(id));
const docDate=d=>d.valid&&d.valid<data.today&&['Draft','Shared'].includes(d.status);
const statusOf=d=>docDate(d)?'Expired':d.status;
const docAmount=cents=>new Intl.NumberFormat('en-US',{style:'currency',currency:data.cfg.currency}).format(cents/100);
function documentRows(list){
  return list.map(d=>`<button class="row" data-act="document" data-val="${d.id}">
    <span class="grow"><b>${esc(d.title)}</b><small>${docNumber(d)} · ${d.kind} · ${esc(d.customer)}</small>
    <small>${esc(d.company)}${d.valid?' · Valid until '+day(d.valid):''}</small></span>
    <b>${d.kind==='File'?Math.ceil(d.size/1000)+' KB':docAmount(d.total)}</b>
    <span class="badge ${docDate(d)||d.status==='Declined'?'red':d.status==='Accepted'?'':'gray'}">${statusOf(d)}</span></button>`).join('')||empty('No matching documents.');
}
const invoiceNumber=d=>'INV-'+String(d.id).padStart(5,'0');
const findInvoice=id=>data.invoices.find(d=>d.id===Number(id));
const invoiceFrom=source=>data.invoices.find(d=>d.source===source&&!d.void);
function invoiceRows(rows){
  return rows.map(d=>`<button class="row" data-act="invoice" data-val="${d.id}">
    <span class="grow"><b>${invoiceNumber(d)} · ${esc(d.title)}</b><small>${esc(d.customer)} · Due ${day(d.due)}</small></span>
    <span>${docAmount(d.total)}<small>${docAmount(d.balance)} due</small></span>
    <span class="badge ${d.status==='Overdue'?'red':d.status==='Paid'?'':d.status==='Partial'?'yellow':'gray'}">${d.status}</span>
    </button>`).join('')||empty('No invoices in this view.');
}
function billingPage(){
  const rows=data.invoices.filter(d=>!d.void);
  const totalOf=(list,key)=>docAmount(list.reduce((s,d)=>s+d[key],0));
  const overdue=rows.filter(d=>d.status==='Overdue');
  const metrics=[['Invoiced',totalOf(rows,'total')],['Payments recorded',totalOf(rows,'paid')],
    ['Outstanding',totalOf(rows,'balance')],['Overdue',totalOf(overdue,'balance')]];
  const months=new Map();
  function add(date,key,value){
    const month=date.slice(0,7);
    if(!months.has(month))months.set(month,{billed:0,collected:0});
    months.get(month)[key]+=value;
  }
  for(const d of rows){
    add(d.created,'billed',d.total);
    for(const p of d.payments)if(!p.reversed)add(p.date,'collected',p.cents);
  }
  return `<div class="grid stats report-stats">${metrics.map(([k,v],i)=>`<div class="card ${i?'':'first'}">${k}<strong>${v}</strong></div>`).join('')}</div>
    <div class="stack library"><section class="card stack library">
    <div class="between wrap"><h2>Invoices</h2><div class="flex wrap">${btn('invoiceCSV','Export CSV')}
      ${data.records.length?btn('newInvoice',icon('plus')+'New invoice','primary'):btn('edit','Add contact','primary')}</div></div>
    <div class="grid">${input('Search invoices','billQuery','','type="search" placeholder="Number, customer or title"')}
    ${select('Status','billStatus',['All','Unpaid','Partial','Paid','Overdue','Void'],'All')}</div>
    <div id="invoiceRows">${invoiceRows(data.invoices)}</div></section>
    <section class="card"><h2>Monthly totals · ${data.cfg.currency}</h2>
    <p>By invoice issue date and payment date. Voids and reversed entries are excluded.</p>
    <div class="scroll"><table><thead><tr><th>Month</th><th>Invoiced</th><th>Collected</th></tr></thead>
    <tbody>${[...months.keys()].sort().reverse().map(m=>`<tr><td>${m}</td><td>${docAmount(months.get(m).billed)}</td><td>${docAmount(months.get(m).collected)}</td></tr>`).join('')}</tbody></table></div></section></div>`;
}
function filterInvoices(){
  const q=root.querySelector('[name=billQuery]').value.toLowerCase().trim();
  const status=root.querySelector('[name=billStatus]').value;
  root.querySelector('#invoiceRows').innerHTML=invoiceRows(data.invoices.filter(d=>
    (status==='All'||d.status===status)&&[invoiceNumber(d),d.customer,d.company,d.title].join(' ').toLowerCase().includes(q)));
}
function newInvoice(source){
  const d=docById(source);
  const choices=data.records.map(r=>[r.id,r.name+' · '+dealName(r)+' (#'+r.id+')']);
  const deadline=new Date(data.today+'T00:00:00Z');
  deadline.setUTCDate(deadline.getUTCDate()+30);
  modal.innerHTML=`<form id="issueInvoice" class="stack library" data-source="${source}" data-token="${crypto.randomUUID()}">
    <div class="between"><h2>New invoice</h2>${btn('close','Cancel','flat')}</div>
    ${d?`<section><h3>${esc(d.title)} · ${docNumber(d)}</h3><p>${esc(d.customer)} · ${esc(d.email)}</p>
      <p>Copy the accepted items, customer details, scope and terms.</p><h3>${docAmount(d.total)}</h3></section>`:
      select('Customer and deal','deal',choices)+input('Invoice title','title','','required maxlength="120"')}
    <div class="grid">${input('Issue date','issued',data.today,`required type="date" max="${data.today}"`)}
    ${input('Due date','due',deadline.toISOString().slice(0,10),'required type="date" max="9999-12-31"')}</div>
    ${d?'':`<section><h3>Line items · ${data.cfg.currency}</h3><div id="docLines">${docLine()}</div>
      <div class="between">${btn('addLine','Add line','flat')}<strong id="docTotal"></strong></div></section>
      <label>Terms<textarea name="terms" maxlength="3000" rows="3"></textarea></label>`}
    <small>Issued invoices are locked. No email or payment is sent.</small>${msg}${submit('Issue invoice')}</form>`;
  if(!d)updateDocTotal();
  modal.showModal();modal.scrollTop=0;
}
function showInvoice(id){
  const d=findInvoice(id);
  modal.innerHTML=`<div class="stack library">
    <div class="between"><h2>${invoiceNumber(d)} · ${d.status}</h2>${btn('close','Close','flat')}</div>
    <div><h3>${esc(d.title)}</h3><p>${esc(d.customer)} · ${esc(d.email)}</p>
    <small>Issued ${day(d.created)} · Due ${day(d.due)}${d.source?' · Document #'+d.source:''}</small></div>
    <section>${d.items.map(x=>`<div class="row"><span class="grow">${esc(x.description)}<small>${x.qty} × ${docAmount(x.cents)}</small></span>${docAmount(x.qty*x.cents)}</div>`).join('')}
    <p>Total ${docAmount(d.total)} · Paid ${docAmount(d.paid)}</p><h2>Balance due ${docAmount(d.balance)}</h2></section>
    ${d.void?`<p>Voided ${d.void} by ${esc(d.voidBy)} · ${esc(d.reason)}</p>`:''}
    <div class="flex wrap">${btn('invoicePDF','Download PDF','',id)}${!d.void&&!d.paid?btn('voidInvoice','Void invoice','warn',id):''}</div>
    ${d.payments.length?`<section><h3>Payment history</h3>${d.payments.map((p,i)=>`<div class="row"><div class="grow"><b>${docAmount(p.cents)} · ${p.method}</b>
      <small>${p.date} · ${esc(p.actor)} · ${esc(p.reference)}</small>
      ${p.reversed?`<small>Reversed ${p.reversed} by ${esc(p.reversedBy)} · ${esc(p.reason)}</small>`:''}</div>
      ${p.reversed?'':btn('reversePayment','Reverse','flat',id+'|'+i)}</div>`).join('')}</section>`:''}
    ${d.balance?`<form class="stack" id="recordPayment" data-id="${id}"><h3>Record a payment</h3>
      <div class="grid">${input('Amount','amount',(d.balance/100).toFixed(2),`type="number" min="0.01" max="${d.balance/100}" step="0.01" required`)}
      ${input('Date received','date',data.today,`type="date" required min="${d.created}" max="${data.today}"`)}
      ${select('Method','method',['Bank transfer','Cash','Check','Other'])}${input('Reference','reference','','maxlength="100"')}</div>
      <small>Record payments already received. Do not enter card or bank details.</small>
      ${msg}${submit('Record payment')}</form>`:msg}</div>`;
  modal.showModal();modal.scrollTop=0;
}
async function saveBill(form,b){
  let payload;
  if(form.id==='issueInvoice'){
    const source=Number(form.dataset.source);
    payload={issued:b.issued,due:b.due,requestId:form.dataset.token};
    if(source)payload.source=source;
    else Object.assign(payload,{deal:Number(b.deal),title:b.title,items:readLines(),terms:b.terms});
  }else{
    const d=findInvoice(form.dataset.id);
    payload={id:d.id,version:d.version,cents:Math.round(Number(b.amount)*100),date:b.date,method:b.method,reference:b.reference};
  }
  const result=await api(form.id,payload);
  modal.close();await refresh();showInvoice(result.id);
}
async function billAction(action,value){
  const [id,index]=value.split('|'),d=findInvoice(id);
  const key=d?{id:d.id,version:d.version}:{};
  if(action==='invoiceCSV'||action==='invoicePDF'){
    const url=URL.createObjectURL(await api(action,key));
    const link=document.createElement('a');link.href=url;link.download=d?invoiceNumber(d)+'.pdf':'daymark-invoices.csv';
    link.click();setTimeout(()=>URL.revokeObjectURL(url),2000);return;
  }
  const reason=prompt(action==='reversePayment'?'Why reverse this entry? This does not refund money.':'Why void this invoice? This cannot be undone.');
  if(!reason?.trim())return;
  await api(action,{...key,reason,index:Number(index)});
  modal.close();await refresh();showInvoice(d.id);
}
function documentsPage(){
  if(!data.records.length)return `<section class="card empty"><h2>Start with a deal</h2><p>Add a contact and deal before creating a document.</p>${btn('edit','Add contact','primary')}</section>`;
  return `<section class="card stack library"><div class="between wrap"><h2>Deal documents</h2>
    <div class="flex wrap">${btn('uploadDoc','Upload file')}${btn('newDoc',icon('plus')+'New document','primary')}</div></div>
    <div class="grid">${input('Search documents','docSearch','','type="search" placeholder="Title, customer or number"')}
    ${select('Status','docStatus',['All','Draft','Shared','Accepted','Declined','Withdrawn','Expired','Filed'],'All')}</div>
    <div id="documentsList">${documentRows(data.documents)}</div></section>`;
}
function filterDocuments(){
  const q=root.querySelector('[name=docSearch]').value.trim().toLowerCase();
  const status=root.querySelector('[name=docStatus]').value;
  root.querySelector('#documentsList').innerHTML=documentRows(data.documents.filter(d=>
    (status==='All'||statusOf(d)===status)&&[d.title,d.customer,d.company,docNumber(d),d.kind].join(' ').toLowerCase().includes(q)));
}
function docLine(item={}){
  return `<div class="doc-line">
    ${input('Description','description',item.description,'required maxlength="200"')}
    ${input('Quantity','qty',item.qty??1,'type="number" min="1" max="99999" required step="1"')}
    ${input('Unit price','price',item.cents==null?'':(item.cents/100).toFixed(2),'type="number" min="0" max="9999999.99" step="0.01" required')}
    ${btn('removeLine','Remove','flat')}</div>`;
}
function readLines(){
  return Array.from(modal.querySelectorAll('.doc-line'),row=>({
    description:row.querySelector('[name=description]').value,
    qty:Number(row.querySelector('[name=qty]').value),
    cents:Math.round(Number(row.querySelector('[name=price]').value)*100)
  }));
}
function updateDocTotal(){
  modal.querySelector('#docTotal').textContent=docAmount(readLines().reduce((sum,x)=>sum+x.qty*x.cents,0));
}
function editDocument(id,dealId,upload=false){
  const d=docById(id);
  const choices=data.records.map(r=>[r.id,r.name+' · '+dealName(r)+' (#'+r.id+')']);
  modal.innerHTML=`<form class="stack library" id="${upload?'uploadDocument':'saveDocument'}" data-id="${id}">
    <div class="between"><h2>${upload?'Upload file':d?'Edit draft':'New document'}</h2>${btn('close','Cancel','flat')}</div>
    ${d?`<p>${esc(d.customer)} · ${docNumber(d)} · ${esc(dealName(data.records.find(r=>r.id===d.deal)))}</p>`:select('Customer and deal','deal',choices,dealId)}
    ${upload?`<label>PDF or UTF-8 text · up to 3 MB<input type="file" name="attachment" accept=".txt,.pdf" required></label><p>Files are visible to this workspace. Upload trusted files only.</p>`:`
    <div class="grid">${select('Document type','kind',['Proposal','Quotation'],d?.kind)}
    ${input('Valid until','valid',d?.valid,`type="date" min="${data.today}" max="9999-12-31"`)}</div>
    ${input('Document title','title',d?.title,'required maxlength="120"')}
    <label>Scope<textarea name="scope" maxlength="5000" rows="3">${esc(d?.scope)}</textarea></label>
    <section><h3>Line items · ${data.cfg.currency}</h3><div id="docLines">${(d?.items||[{}]).map(docLine).join('')}</div>
    <div class="between wrap">${btn('addLine','Add line','flat')}<strong id="docTotal"></strong></div></section>
    <label>Terms<textarea name="terms" maxlength="3000" rows="3">${esc(d?.terms)}</textarea></label>`}
    ${msg}${submit(upload?'Upload file':'Save draft')}</form>`;
  if(!upload)updateDocTotal();
  modal.showModal();
  modal.scrollTop=0;
}
function viewDocument(id){
  const d=docById(id);
  const r=data.records.find(x=>x.id===d.deal);
  const next=d.status==='Draft'?['Shared']:d.status==='Shared'?['Accepted','Declined','Withdrawn']:[];
  modal.innerHTML=`<div class="stack library"><div class="between"><h2>${d.kind} ${docNumber(d)}</h2>${btn('close','Close','flat')}</div>
    <div><h2>${esc(d.title)}</h2><p>${esc(d.customer)} · ${esc(d.email)} · ${esc(dealName(r))}</p>
    <small>${statusOf(d)} · ${d.created} · ${esc(d.author)}${d.valid?' · Valid until '+d.valid:''}</small></div>
    ${d.kind==='File'?'<p>Only open attachments you trust. Files are not scanned for malware.</p>':`
    <div class="event">${esc(d.scope)}</div>
    <section>${d.items.map(item=>`<div class="row"><span class="grow">${esc(item.description)}<small>${item.qty} × ${docAmount(item.cents)}</small></span>${docAmount(item.cents*item.qty)}</div>`).join('')}
    <h3>Total · ${docAmount(d.total)}</h3></section><div class="event">${esc(d.terms)}</div>`}
    ${msg}<div class="flex wrap">${btn('downloadDoc',d.kind==='File'?'Download file':'Download PDF','primary',id)}
    ${owner&&d.status==='Accepted'?(invoiceFrom(id)?btn('invoice','View invoice','',invoiceFrom(id).id):btn('newInvoice','Create invoice','',id)):''}
    ${d.status==='Draft'?btn('editDoc','Edit draft','',id):''}
    ${owner&&['Draft','Filed'].includes(d.status)?btn('deleteDoc','Delete','warn',id):''}</div>
    ${next.length?`<small>Record the outcome manually. This does not email the customer or change the deal stage. Shared documents are locked.</small>
    <div class="flex wrap">${next.filter(s=>!docDate(d)||['Declined','Withdrawn'].includes(s)).map(s=>btn('docTransition','Mark '+s.toLowerCase(),'',id+'|'+s)).join('')}</div>`:''}</div>`;
  modal.showModal();modal.scrollTop=0;
}
async function saveDocument(form,b){
  const d=docById(form.dataset.id);
  const payload={deal:d?.deal||Number(b.deal),id:d?.id,version:d?.version};
  if(form.id==='uploadDocument'){
    if(!b.attachment.size||b.attachment.size>3000000)throw Error('Choose a file between 1 byte and 3 MB.');
    payload.filename=b.attachment.name;
    payload.content=await new Promise((resolve,reject)=>{
      const reader=new FileReader();
      reader.onload=()=>resolve(reader.result.split(',')[1]);
      reader.onerror=()=>reject(Error('Could not read file.'));
      reader.readAsDataURL(b.attachment);
    });
  }else Object.assign(payload,{kind:b.kind,title:b.title,valid:b.valid,scope:b.scope,terms:b.terms,items:readLines()});
  const result=await api(form.id,payload);
  modal.close();await refresh();viewDocument(result.id);
}
async function documentAction(a,v){
  const [id,status]=v.split('|');
  const d=docById(id);
  const key={id:d.id,version:d.version};
  if(a==='downloadDoc'){
    const url=URL.createObjectURL(await api('downloadDocument',key));
    const link=document.createElement('a');link.href=url;
    link.download=d.kind==='File'?d.title:'Daymark-'+String(d.id).padStart(5,'0')+'.pdf';
    link.click();setTimeout(()=>URL.revokeObjectURL(url),2000);return;
  }
  if(a==='deleteDoc'){
    if(!confirm('Permanently delete this document?'))return;
    await api('deleteDocument',key);modal.close();await refresh();return;
  }
  if(!confirm('Record this document as '+status.toLowerCase()+'? You cannot undo this status change.'))return;
  await api('documentStatus',{...key,status});modal.close();await refresh();viewDocument(d.id);
}
let installation;
const can=grant=>me.grants.includes(grant);
function teamPage(){
  return `<section class="card stack"><h2>${esc(data.cfg.name)}</h2>
    <p>Members edit workspace records. Managers can also invite members and viewers, import and export. Viewers have read-only access. Suspended accounts cannot sign in.</p>
    ${data.staff.map(u=>`<div class="row wrap">${avatar(u.name,u.id)}<span class="grow">${esc(u.name)}<small>${u.role==='Member'?u.grants.join(' · '):''}</small></span><span class="badge">${u.role}</span>
      ${owner&&u.role!=='Owner'?btn('access','Edit access','',u.id):''}</div>`).join('')}
    ${can('invite')?`<div class="flex wrap">${select('Invite as','inviteRole',['Member','Viewer',...(owner?['Manager']:[])],'Member')}${btn('invite','Generate invitation code','primary')}</div><div id="code"></div>`:''}</section>`;
}
function editAccess(id){
  const u=data.staff.find(x=>x.id===id);
  modal.innerHTML=`<form id="changeAccess" class="stack" data-id="${id}">
    <div class="between"><h2>${esc(u.name)}</h2>${btn('close','Cancel','flat')}</div>
    ${select('Role','role',['Member','Manager','Viewer','Suspended'],u.role)}
    <section class="stack" ${u.role==='Member'?'':'hidden'}><h3>Extra member permissions</h3>
    ${['invite','import','export'].map(g=>`<label class="done"><input type="checkbox" name="grants" value="${g}" ${u.role==='Member'&&u.grants.includes(g)?'checked':''}> ${g==='invite'?'Invite members and viewers':g==='import'?'Import CSV':'Export CSV'}</label>`).join('')}</section>
    <p>Saving signs this person out and cancels their unused invitations. Existing deal assignments stay in place.</p>${msg}${submit('Save access')}</form>`;
  modal.querySelector('select').onchange=e=>modal.querySelector('section').hidden=e.target.value!=='Member';
  modal.showModal();
}
function reminderRows(){
  const {items,muted,today}=data.inbox;
  return `<div class="between wrap"><h2>My reminders · ${items.length+data.inbox.alerts.length+data.inbox.chats.length}</h2>${muted?btn('restoreReminders','Undo all snoozes'):''}</div>
    ${chatNotices()}${flowAlerts()}${items.map(t=>`<div class="row wrap"><div class="grow"><b>${esc(t.step||'Follow up')}</b>
      <small>${esc(t.name)} · ${esc(t.title||'Deal #'+t.deal)}${t.unassigned?' · Unassigned':''}</small>
      <small>${t.due<today?'Overdue · ':t.due===today?'Today · ':''}${day(t.due)}</small></div>
      ${btn('openReminder','Open','',t.key)}${btn('muteReminder','Snooze until tomorrow','flat',t.key)}</div>`).join('')||(data.inbox.chats.length||data.inbox.alerts.length?'':empty('No reminders due in your notice period.'))}`;
}
function remindersPage(){
  const {lead,rules}=data.automation;
  return `<div class="stack"><section class="card" id="myInbox">${reminderRows()}</section>${moduleReminders()}
    ${dueLeads().length?`<section class="card"><h2>Lead follow-ups · ${dueLeads().length}</h2>${moduleDatesList(dueLeads())}</section>`:''}
    ${owner?`<form id="automation" class="card stack"><h2>Workspace follow-ups</h2>
    ${input('Days of advance notice','lead',lead,'type="number" min="0" max="30" required')}
    <h3>Automatic tasks</h3><p>Enter a task to add it when a deal is created in or moves into a stage. Leave blank to disable. Imports and existing deals are unchanged. No emails are sent.</p>
    ${data.stages.slice(0,-2).map((s,i)=>{
      const rule=rules.find(r=>r.stage===s);
      return `<div class="grid">${input(s+' · Next step','step'+i,rule?.step,'maxlength="254"')}${input('Days after entry','days'+i,rule?.days??0,'type="number" min="0" max="365" required')}</div>`;
    }).join('')}${msg}<div>${submit('Save automation')}</div></form>`:''}</div>`;
}
function updateInbox(inbox){
  data.inbox=inbox;
  const count=document.querySelector('#reminderCount'),box=document.querySelector('#myInbox');
  const total=inbox.items.length+inbox.alerts.length+inbox.chats.length+dateNotices().length+dueLeads().length;
  if(count)count.textContent=total||'';
  const bell=root.querySelector('.bell');
  if(bell){bell.querySelector('i')?.remove();if(total)bell.insertAdjacentHTML('beforeend','<i></i>')}
  if(box)box.innerHTML=reminderRows();
}
setInterval(async()=>{
  if(!data||data.onboarding||document.hidden)return;
  const current=data,old=data.inbox;
  try{
    const inbox=await api('reminders');
    if(data!==current||old!==data.inbox)return;
    const keys=new Set(old.items.map(t=>t.key));
    if(inbox.chats.some(a=>!old.chats.some(x=>x.thread===a.thread&&x.mentions===a.mentions&&x.due===a.due))||inbox.items.some(t=>!keys.has(t.key))||inbox.alerts.some(a=>!old.alerts.some(x=>x.key===a.key)))notice('New follow-ups in Reminders');
    updateInbox(inbox);
  }catch{/* Keep the current view while offline. */}
},60000);
function workspaceRows(query=''){
  return installation.spaces.filter(s=>[s.name,s.id,s.industry,s.suspended?'suspended':'active']
    .join(' ').toLowerCase().includes(query.trim().toLowerCase())).map(s=>`
    <div class="row wrap">
      <div class="grow"><b>${esc(s.name)}</b> <small>#${s.id} · ${esc(s.industry||'Setup pending')}</small>
        <small>${s.people} accounts · ${s.deals} deals</small></div>
      <span class="badge ${s.suspended?'red':''}">${s.suspended?'Suspended':'Active'}</span>
      ${s.protected?'<small>Administrator</small>':btn('manageWorkspace',s.suspended?'Reactivate':'Suspend',s.suspended?'':'warn',s.id)}
    </div>`).join('')||empty('No matching workspaces.');
}
function manageWorkspace(id){
  const space=installation.spaces.find(s=>s.id===id);
  const action=space.suspended?'Reactivate':'Suspend';
  modal.innerHTML=`<form id="workspaceAccess" class="stack" data-id="${id}">
    <div class="between"><h2>${action} workspace</h2>${btn('close','Cancel','flat')}</div>
    <b class="grow">${esc(space.name)} · #${id}</b>
    <p>${space.suspended?'Members can sign in again. Previous invitations remain invalid.':'All members will be signed out and pending invitations revoked. Records will be kept.'}</p>
    ${input('Your administrator password','current','','type="password" required autocomplete="current-password" maxlength="128"')}
    ${msg}${submit(action+' workspace')}</form>`;
  modal.showModal();
}
function adminPage(){
  const {totals,spaces,backups,events,postgres}=installation;
  const paused=spaces.filter(s=>s.suspended).length;
  return `<div class="stack">
    <div class="stats">${[['Active workspaces',totals.org-paused],['Suspended',paused],['Accounts',totals.member],['Deals',totals.deal]]
      .map(([label,n],i)=>`<section class="card ${i?'':'first'}">${label}<strong>${n}</strong></section>`).join('')}</div>
    <section class="card stack"><div class="between wrap"><h2>Workspaces</h2><small>${totals.session} active sessions · ${postgres?'PostgreSQL':'SQLite'}</small></div>
      <input id="workspaceSearch" type="search" aria-label="Search workspaces" placeholder="Search by name, ID, industry or status">
      <div id="workspaceRows">${workspaceRows()}</div>
    </section>
    <section class="card stack"><h2>Recent access changes</h2>
      <div>${events.map(e=>`<div class="row"><span class="grow"><b>${esc(e.action)} · ${esc(e.name)} #${e.target}</b>
        <small>${esc(e.actor)} · ${esc(e.at)}</small></span></div>`).join('')||empty('No access changes yet.')}</div>
    </section>
    ${postgres?'<section class="card"><h2>PostgreSQL backups</h2><p>Manage backups and recovery on the database host.</p></section>':`
    <section class="card stack"><div class="between wrap"><h2>Local backups</h2>${btn('backupNow','Back up now','primary')}</div>
    <p>Seven daily snapshots are kept on this device. Manual copies stay until removed. Use operations.py on the host to restore to a new database. Keep an additional copy off this device.</p>
    ${backups.map(b=>`<div class="row"><span class="grow">${esc(b.name)}<small>${esc(b.at.replace('T',' '))} · ${Math.ceil(b.bytes/1024)} KB</small></span></div>`).join('')||empty('No snapshots yet.')}</section>`}</div>`;
}
function section(){
  const rs=data.records;
  if(moduleByKey(page))return modulePage(moduleByKey(page));
  switch(page){
    case 'Inbox':return chatPage();
    case 'Workflows':return flowsPage();
    case 'Leads':return leadPage();
    case 'Modules':return modulesPage();
    case 'Overview':return overview();
    case 'Companies':return `<section class="card"><input type="search" id="companySearch" aria-label="Search companies" placeholder="Search by company, website or phone"><div id="companyList">${companies()}</div></section>`;
    case 'Contacts':return `<section class="card"><input type="search" id="search" aria-label="Search contacts" placeholder="Search contacts and custom fields"><br><br><div class="scroll" id="table">${contacts([...rs,...data.leads])}</div></section>`;
    case 'Pipeline':return board();
    case 'Reports':return reports();
    case 'Calendar':return calendar();
    case 'Follow-ups':return followUps();
    case 'Team':return teamPage();
    case 'Reminders':return remindersPage();
    case 'Admin':return adminPage();
    case 'Activity':return `<section class="card"><h2>Recent changes</h2>${data.logs.map(l=>`<div class="row"><span class="grow">${esc(l.action)}<small>${esc(l.actor)}</small></span><small>${esc(l.at)} UTC</small></div>`).join('')||empty('No changes recorded yet.')}</section>`;
    case 'Billing':return owner?billingPage():'';
    case 'Documents':return documentsPage();
    case 'Account':return accountPage();
    case 'Settings':return owner?settings():'';
    case 'Import':return `<section id="importPanel" class="card stack"><h2>Preview a CSV file</h2><p>Use UTF-8 CSV. You can match your own headers to Name and Email. Optional columns include Company, Deal title, Stage, Amount, Next step, Due (YYYY-MM-DD), Detail, Notes and Close date for won or lost deals. Detail maps to <b>${esc(data.cfg.field)}</b>.</p><p>Stages · ${esc(data.stages.join(' / '))}. New contacts are assigned to you. Existing emails are skipped.</p><label>Choose a file · up to 500 rows and 500 KB<input type="file" id="upload" accept=".csv"></label><div id="mapping" class="stack"></div>${msg}<div id="review" aria-live="polite"></div></section>`;
  }
}
function paint(){
  if(data.onboarding)return industrySetup();
  const currentModule=moduleByKey(page);
  const enabled=activeModules();
  const reminders=data.inbox.items.length+data.inbox.alerts.length+data.inbox.chats.length+dateNotices().length+dueLeads().length;
  document.title=pageTitle(page)+' · Daymark';
  const nav=['Overview','Inbox',...(data.leadTypes.length?['Leads',...(owner?['Workflows']:[])]:[]),...enabled.map(m=>m.key),...(owner?['Modules']:[]),'Contacts','Companies','Pipeline','Follow-ups','Reminders','Calendar','Reports','Documents',...(owner?['Billing']:[]),...(can('import')?['Import']:[]),...(data.account.operator?['Admin']:[]),'Team','Activity',...(owner?['Settings']:[]),'Account'];
  const hints={Inbox:'Shared messages, calls and follow-ups.',Workflows:'Automate lead assignment, follow-ups and team alerts.',Leads:'Track enquiries from first contact to conversion.',Modules:'Choose what your team can see and manage.',Billing:'Owner view · Manual payment records in '+data.cfg.currency,Documents:'Proposals, quotations and files linked to your deals.',Account:'Manage your own sign-in and recovery options.',Settings:'Changes apply to everyone in this workspace.',Reports:'Sales outcomes by close date and current owner.',Calendar:'Review module dates and schedule follow-ups.','Overview':day(data.today)+' · '+data.cfg.name,'Contacts':'Open a contact’s history to review deals and record interactions.',Companies:'Manage companies and their linked contacts.','Pipeline':me.role==='Viewer'?'Browse deals and lead pipelines.':'Drag cards or use Move to change stages.','Follow-ups':'Open a record to update the next action.','Import':'Review each row before saving.','Activity':'Last 40 workspace events','Team':'Workspace roles and invitations.',Admin:'Super admin · Manage workspace access and review activity.',Reminders:'Open deals assigned to you'+(owner?' and unassigned deals':'')+'. Snoozing leaves due dates unchanged.'};
  root.innerHTML=`<div class="shell"><aside><div class="flex">${btn('allPages',icon('menu')+'<span class="sr">All pages</span>','allPages')}${logo}</div><div class="org"><b>${esc(data.cfg.name)}</b><small>${esc(data.cfg.industry||data.cfg.template)}</small></div><nav>${nav.map(p=>({Overview:'Workspace',Reports:'Business',Team:'People & access'}[p]?'<div class="navLabel">'+({Overview:'Workspace',Reports:'Business',Team:'People & access'}[p])+'</div>':'')+btn('page',icon(p)+esc(pageTitle(p))+(p==='Reminders'?'<span id="reminderCount">'+(reminders||'')+'</span>':''),p===page?'active':'',p)).join('')}</nav><div class="bottom"><div class="flex">${avatar(me.name,0)}<div class="grow">${esc(me.name)}<small>${me.role} · Local pilot</small></div></div>${btn('logout',icon('exit')+'Sign out','exit')}</div></aside>
    <div class="content"><div class="tools">
      ${btn('finder',icon('search')+'Search workspace <kbd>Ctrl K</kbd>','finder')}
      <div class="flex">${btn('page',icon('Reminders')+'<span class="sr">Reminders</span>'+(reminders?'<i></i>':''),'bell','Reminders')}
      ${btn('page',avatar(me.name,0)+'<span class="sr">My account</span>','profile','Account')}</div>
    </div><header class="between"><div><h1>${esc(pageTitle(page))}</h1><p>${esc(currentModule?data.cfg.industry||data.cfg.template:hints[page])}</p></div>
    <div class="flex">${can('export')&&page==='Contacts'?btn('export',icon('Export')+'Export CSV'):''} ${page==='Inbox'?(me.role==='Viewer'?'':btn('chatNew',icon('plus')+'New conversation','primary')):page==='Workflows'?btn('flowEdit',icon('plus')+'New workflow','primary'):page==='Pipeline'?pipelineActions():page==='Leads'?(me.role==='Viewer'?'':btn('leadOpen',icon('plus')+'New lead','primary',0)):currentModule?(currentModule.editable?btn('moduleItem',icon('plus')+'Add record','primary',page):''):page==='Modules'?btn('configureModule',icon('plus')+'New module','primary'):page==='Companies'?btn('company',icon('plus')+'Add company','primary',0):['Settings','Account','Documents','Billing','Admin'].includes(page)?'':btn('edit',icon('plus')+'Add contact','primary')}</div></header>${section()}</div></div>`;
  if(page==='Inbox')chatPosition();
  if(page==='Pipeline')restorePipeline();
  const menu=root.querySelector('nav'),selected=menu.querySelector('.active');
  selected?.setAttribute('aria-current','page');
  if(selected&&menu.scrollHeight>menu.clientHeight)menu.scrollTop=selected.offsetTop-menu.offsetTop-menu.clientHeight/2;
  if(selected&&menu.scrollWidth>menu.clientWidth){
    menu.scrollLeft=selected.offsetLeft-menu.offsetLeft-(menu.clientWidth-selected.offsetWidth)/2;
  }
}
async function refresh(){
  const entering=!data;
  data=await api('state');
  if(entering&&location.hash&&!homeSections.has(location.hash.slice(1)))history.replaceState(null,'',location.pathname);
  if(data.onboarding)return industrySetup();
  data.moduleDates=collectModuleDates();
  data.byContact=indexDeals(data.records,'contactId');
  data.byCompany=indexDeals(data.records,'companyId');
  me=data.staff.find(x=>x.id===data.me);owner=me.role==='Owner';
  document.body.classList.toggle('viewer',me.role==='Viewer');
  if(['Workflows','Leads'].includes(page)&&!data.leadTypes.length)page='Overview';
  if(page.startsWith('mod_')&&!moduleByKey(page)?.enabled)page='Overview';
  if((!owner&&['Settings','Billing','Modules','Workflows'].includes(page))||(page==='Import'&&!can('import'))||(page==='Admin'&&!data.account.operator))page='Overview';
  if(entering){chatId=0;chatFilter='All';chatQuery=chatChannel=''}
  if(page==='Inbox'){
    const snapshot=data, chat=await api('chatList',{thread:chatId});
    if(snapshot!==data||page!=='Inbox')return;
    data.chat=chat;chatId=chat.selected;
  }
  if(page==='Admin')installation=await api('adminOverview');
  paint();
}
function taskRow(task={},saved=false){
  return `<div class="task">
    ${input('Next step','next',task.next,'maxlength="254"')}
    ${input('Follow-up date','due',task.due,'type="date" max="9999-12-31"')}
    <div class="flex"><label class="done"><input type="checkbox" name="done" ${task.done?'checked':''}> Done</label>
    ${owner||!saved?btn('discardTask','Remove','flat'):''}</div>
  </div>`;
}
function readTasks(form){
  return Array.from(form.querySelectorAll('.task'),row=>({
    next:row.querySelector('[name=next]').value.trim(),
    due:row.querySelector('[name=due]').value,
    done:row.querySelector('[name=done]').checked
  })).filter(t=>t.next||t.due||t.done);
}
function edit(id,index,draft={}){
  const r=data.records.find(x=>x.id===id)||{owner:data.me,stage:'New',...draft};
  editing=r;
  modal.innerHTML=`<form class="stack" id="record">
    <div class="between"><h2>${id?'Edit contact and deal':r.contactId?'Add deal':page==='Pipeline'?'New deal':'Add contact'}</h2>${btn('close','Close '+icon('x'),'flat')}</div>
    ${!id&&!r.contactId&&page==='Pipeline'?select('Contact','dealContact',[[0,'New contact'],...leadPeople().map(c=>[c.contactId,c.name+' · '+c.email])],r.contactId):''}
    <div class="grid" id="dealPerson">
    ${!id&&r.contactId?`<div class="grow"><b>${esc(r.name)}</b><small>${esc(r.email)}</small></div>`:`
    ${input('Contact name','name',r.name,'required')}${input('Email','email',r.email,'type="email" required')}
    ${input('Company','company',r.company,'list="companyNames" maxlength="254"')}
    <datalist id="companyNames">${data.companies.map(c=>`<option value="${esc(c.name)}"></option>`).join('')}</datalist>
    ${data.cfg.fields.map(f=>customInput(f,r)).join('')}`}
    </div>
    ${id&&linkedDeals(r.contactId).length>1?'<small>Contact details above apply to all linked deals.</small>':''}
    <div class="grid">
    ${input('Deal title','title',r.title,'maxlength="254" '+(!id&&r.contactId?'required':''))}
    ${input(data.cfg.field,'detail',r.detail)}
    ${select('Stage','stage',data.stages,r.stage)}${input('Value ('+data.cfg.currency+')','amount',r.amount,'type="number" min="0" step="0.01"')}
    ${select('Owner','owner',[[0,'Unassigned'],...data.staff.filter(x=>x.id===r.owner||!['Viewer','Suspended'].includes(x.role)).map(x=>[x.id,x.name])],r.owner)}
    <div id="closeDate" ${active(r)?'hidden':''}>${input('Close date','closedOn',r.closedOn||'',`type="date" max="${data.today}"`)}</div>
    </div>
    <section><div class="between"><h3>Follow-ups</h3>${btn('addTask',icon('plus')+'Add follow-up','flat')}</div>
    <small>Assigned to the deal owner. Save to apply changes.</small>
    <div id="tasks">${r.tasks?.length?r.tasks.map(t=>taskRow(t,true)).join(''):taskRow()}</div></section>
    <label>Notes<textarea name="notes" rows="3" maxlength="2000">${esc(r.notes)}</textarea></label>
    ${msg}<div class="between wrap"><div>${owner&&id?btn('remove',linkedDeals(r.contactId).length>1||data.leads.some(l=>l.contactId===r.contactId)?'Delete deal':'Delete contact','warn'):''}</div>${submit(page==='Pipeline'||(!id&&r.contactId)?'Save deal':'Save contact')}</div></form>`;
  const contact=modal.querySelector('[name=dealContact]');
  if(contact)contact.onchange=()=>{
    const box=modal.querySelector('#dealPerson');
    editing.contactId=Number(contact.value)||undefined;
    box.hidden=!!editing.contactId;
    for(const el of box.querySelectorAll('input,select'))el.disabled=box.hidden;
    modal.querySelector('[name=title]').required=box.hidden;
  };
  if(me.role==='Viewer')modal.querySelectorAll('input,textarea,select').forEach(el=>el.disabled=true);
  modal.showModal();
  if(index!==undefined&&index!==null)modal.querySelectorAll('.task')[Number(index)]?.querySelector('input').focus();
}
let importRevision=0;
function invalidatePreview(){
  importRevision++;
  preview=null;
  const review=document.querySelector('#review');
  review.replaceChildren();review.classList.remove('issues');
  document.querySelector('#importPanel .err').textContent='';
}
async function upload(file){
  invalidatePreview();
  csv=null;
  const panel=document.querySelector('#mapping');
  panel.replaceChildren();
  if(!file)return;
  const revision=importRevision;
  if(file.size>500000)throw Error('Use a file up to 500 KB.');
  let text;
  try{text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())}
  catch{throw Error('Save the file as UTF-8 CSV and try again.')}
  if(revision!==importRevision||!panel.isConnected)return;
  const {labels,suggested,fields}=await api('columns',{csv:text});
  if(revision!==importRevision||!panel.isConnected)return;
  csv=text;
  const options=[['','Ignore column'],...fields];
  panel.innerHTML=`<div class="between wrap"><h3>Match columns</h3>${btn('cancelImport','Cancel import','flat')}</div>
    <p>Match Name and Email once each. Ignore any columns you do not need.</p>
    <div class="mapping-grid">${labels.map((label,i)=>select((i+1)+'. '+(label||'Untitled'),'column',options,suggested[i])).join('')}</div>
    <div>${btn('preview','Preview rows')}</div>`;
  const mapped=suggested.filter(Boolean);
  if(mapped.includes('name')&&mapped.includes('email')&&new Set(mapped).size===mapped.length)await reviewRows();
}
async function reviewRows(){
  invalidatePreview();
  const revision=importRevision;
  const box=document.querySelector('#review');
  const mapping=Array.from(document.querySelectorAll('#mapping select'),el=>el.value);
  box.textContent='Checking rows…';
  let result;
  try{result=await api('preview',{csv,mapping})}
  catch(err){
    if(revision!==importRevision||!box.isConnected)return;
    box.replaceChildren();throw err;
  }
  if(revision!==importRevision||!box.isConnected)return;
  preview={mapping,signature:result.signature};
  const count=result.rows.filter(x=>x.record).length;
  box.innerHTML=`<div class="between wrap"><h2>${count} ready · ${result.rows.length-count} skipped</h2>${count?btn('commit','Import '+count+(count===1?' record':' records'),'primary'):''}</div>
    <p>${result.ignored.length?'Ignored columns · '+esc(result.ignored.join(', ')):'No columns ignored.'}</p><br>
    ${count<result.rows.length?'<label class="done skipped"><input type="checkbox" id="skippedOnly"> Show skipped rows only</label>':''}
    <div class="scroll"><table><thead><tr><th>Line</th><th>Result</th><th>Name</th><th>Email</th><th>Company</th><th>Stage</th><th>Value</th><th>Next step</th><th>Due</th><th>Detail</th><th>Notes</th><th>Close date</th><th>Deal title</th>${data.cfg.fields.map(f=>'<th>'+esc(f.label)+'</th>').join('')}</tr></thead><tbody>
    ${result.rows.map(x=>`<tr class="${x.error?'issue':'ready'}"><td>${x.line}</td><td><span class="badge ${x.error?'red':''}">${esc(x.error||'Ready')}</span></td><td>${esc(x.name)}</td><td>${esc(x.email)}</td>${['company','stage','amount','next','due','detail','notes','closedOn','title',...data.cfg.fields.map(f=>f.key)].map(k=>'<td>'+esc((x.record||x.source)[k])+'</td>').join('')}</tr>`).join('')}
    </tbody></table></div>`;
}
async function act(a,v,index){
  if(a.startsWith('chat'))return chatAction(a,v);
  if(a==='flowOpen'){await refresh();return leadEditor(Number(v))}
  if(a.startsWith('flow'))return flowAction(a,v);
  if(['pipeAdd','pipeConfigure','pipeClear','pipeJump'].includes(a))return pipelineAction(a,v);
  if(a.startsWith('lead')||a==='addLeadField')return leadAction(a,v);
  if(['moduleItem','configureModule','moduleUp','moduleDown','addModuleField','deleteModuleItem','moduleFilter'].includes(a))return moduleAction(a,v);
  if(a==='access')return editAccess(Number(v));
  if(a==='manageWorkspace')return manageWorkspace(Number(v));
  if(a==='backupNow'){
    const result=await api(a);
    if(page==='Admin'){installation=result;paint();notice('Verified local backup saved')}
    return;
  }
  if(a==='openReminder'){
    const t=data.inbox.items.find(x=>x.key===v);
    const task=data.records.find(x=>x.id===t.deal)?.tasks[t.index];
    if(!task||task.done||task.next!==t.step||task.due!==t.due)throw Error('Deal changed. Reopen Reminders to refresh.');
    return edit(t.deal,t.index);
  }
  if(['muteReminder','restoreReminders'].includes(a)){
    const current=data,result=await api(a,{item:v});
    if(data===current)updateInbox(result);
    return;
  }
  if(a==='invoice')return showInvoice(Number(v));
  if(a==='newInvoice')return newInvoice(Number(v));
  if(['invoiceCSV','invoicePDF','reversePayment','voidInvoice'].includes(a))return billAction(a,v);
  if(a==='newDoc'||a==='uploadDoc')return editDocument(0,Number(v),a==='uploadDoc');
  if(a==='editDoc')return editDocument(Number(v));
  if(a==='document')return viewDocument(Number(v));
  if(['downloadDoc','deleteDoc','docTransition'].includes(a))return documentAction(a,v);
  if(a==='addLine'){
    const list=modal.querySelector('#docLines');
    if(list.children.length>=50)throw Error('Use up to 50 lines.');
    list.insertAdjacentHTML('beforeend',docLine());
    list.lastElementChild.querySelector('input').focus();return;
  }
  if(a==='accountDialog')return accountDialog(v);
  if(a==='signoutOthers'){
    await api(a);await refresh();notice('Other sessions signed out');return;
  }
  if(a==='allPages'){
    modal.innerHTML=`<div class="between"><h2>All pages</h2>${btn('close','Close','flat')}</div><div id="matches" class="pageGrid">${[...root.querySelectorAll('nav button')].map(b=>btn('page',icon(b.dataset.val)+esc(pageTitle(b.dataset.val)),b.dataset.val===page?'primary':'',b.dataset.val)).join('')}</div>`;
    modal.showModal();return;
  }
  if(a==='finder')return openFinder();
  if(a==='previewFeature')return showPreview(Number(v));
  if(a==='workspace'||a==='pipelineLink'){
    if(a==='pipelineLink')selectPipeline('');
    page=a==='pipelineLink'?'Pipeline':'Overview';
    window.scrollTo(0,0);
    history.replaceState(null,'',location.pathname);
    return refresh();
  }
  if(['login','start','join','recover'].includes(a)){history.pushState(null,'','#'+a);return routeHome()}
  if(a==='demo'){await api(a);history.replaceState(null,'',location.pathname);return refresh()}
  if(a==='logout'){await api(a);history.replaceState(null,'',location.pathname);auth();return landing()}
  if(a==='month')return moveMonth(Number(v));
  if(a==='day'||a==='today'){
    calendarDay=a==='day'?v:data.today;paint();
    document.querySelector('.date-cell[aria-pressed=true]').focus({preventScroll:true});
    return;
  }
  if(a==='undated'){queuePeriod='none';page='Follow-ups';return refresh()}
  if(a==='schedule'){
    const id=Number(document.querySelector('[name=scheduleContact]').value);
    const record=data.records.find(r=>r.id===id);
    if(record.tasks.length>=100)throw Error('Use up to 100 follow-ups per deal.');
    edit(id);
    const list=modal.querySelector('#tasks');
    if(record.tasks.length)list.insertAdjacentHTML('beforeend',taskRow());
    list.lastElementChild.querySelector('[name=due]').value=calendarDay;
    list.lastElementChild.querySelector('[name=next]').focus();
    return;
  }
  if(a==='period'){queuePeriod=v;paint();return}
  if(a==='addTask'){
    const list=modal.querySelector('#tasks');
    if(list.children.length>=100)throw Error('Use up to 100 follow-ups per deal.');
    list.insertAdjacentHTML('beforeend',taskRow());
    list.lastElementChild.querySelector('input').focus();return;
  }
  if(a==='page'){window.scrollTo(0,0);reportRange='all';queueOwner='';queuePeriod='all';page=v;csv=preview=null;return refresh()}
  if(a==='company')return editCompany(Number(v));
  if(a==='companyContact')return edit(0,null,{company:data.companies.find(c=>c.id===Number(v)).name});
  if(a==='mail')return openMail(Number(v));
  if(a==='compose')return compose(Number(v));
  if(a==='reviewMail')return reviewMessage(Number(v));
  if(['sendMail','discardDraft','downloadDraft'].includes(a))return mailAction(a,Number(v));
  if(a==='customer')return customer(Number(v));
  if(a==='addDeal'){
    const r=leadPeople().find(x=>x.contactId===Number(v));
    return edit(0,null,{name:r.name,email:r.email,contactId:r.contactId});
  }
  if(a==='removeCompany'&&confirm('Delete this unlinked company?')){
    await api('removeCompany',data.companies.find(c=>c.id===Number(v)));
    modal.close();await refresh();notice('Company deleted');return;
  }
  if(a==='edit')return edit(Number(v),index);
  if(a==='close')return modal.close();
  if(a==='remove'&&confirm(linkedDeals(editing.contactId).length>1||data.leads.some(l=>l.contactId===editing.contactId)?'Permanently delete this deal only?':'Permanently delete the last deal, contact and customer history?')){
    await api('remove',{...editing,keepContact:linkedDeals(editing.contactId).length>1});modal.close();await refresh();notice('Deleted');
  }
  if(a==='invite'){
    let box=document.querySelector('#code'), r=await api('invite',{role:document.querySelector('[name=inviteRole]').value});
    box.innerHTML='<br><p>Single use · expires in 24 hours. Join on this device in a separate browser profile.</p><input aria-label="Invitation code" readonly value="'+esc(r.code)+'">';
  }
  if(a==='export'){
    const url=URL.createObjectURL(await api(a));
    const link=document.createElement('a');link.href=url;link.download='daymark.csv';link.click();
    setTimeout(()=>URL.revokeObjectURL(url),2000);
  }
  if(a==='cancelImport'){
    invalidatePreview();csv=null;paint();notice('Import canceled. No contacts saved.');return;
  }
  if(a==='preview')return reviewRows();
  if(a==='commit'&&preview){
    const panel=document.querySelector('#importPanel');
    root.inert=true;
    try{
      const result=await api('import',{csv,...preview});
      csv=preview=null;page='Contacts';await refresh();
      notice(result.count+(result.count===1?' contact imported':' contacts imported'));
    }catch(err){
      if(panel.isConnected)invalidatePreview();
      throw err;
    }finally{root.inert=false}
  }
}
document.addEventListener('click',async e=>{
  const el=e.target.closest('[data-act]');if(!el||el.disabled)return;
  if(el.dataset.act==='flowRemove'){el.closest('.flowCondition').remove();flowVisibility();return}
  if(el.dataset.act==='flowAdd'){flowAction('flowAdd');return}
  if(el.dataset.act==='removeLeadField'){el.closest('.leadField').remove();leadConditions();return}
  if(el.dataset.act==='removeModuleField'){el.closest('.moduleField').remove();return}
  if(el.dataset.act==='removeLine'){
    const row=el.closest('.doc-line');
    if(row.parentElement.children.length===1){row.querySelector('input').focus();return}
    row.remove();updateDocTotal();return;
  }
  if(el.closest('#settings'))return settingsAction(el);
  if(el.dataset.act==='discardTask'){el.closest('.task').remove();return}
  if(page==='Overview'&&el.dataset.val==='Pipeline'&&el.closest('.card'))selectPipeline('');
  if(el.closest('#matches'))modal.close();
  el.disabled=true;
  try{await act(el.dataset.act,el.dataset.val,el.dataset.index)}catch(err){error(err)}finally{el.disabled=false}
});
document.addEventListener('submit',async e=>{
  e.preventDefault();
  const form=e.target, b=Object.fromEntries(new FormData(form));
  const button=form.querySelector('button.primary');button.disabled=true;
  try{
    if(form.id.startsWith('chat'))return await chatSubmit(form,b);
    if(form.id==='saveFlow')return await saveFlow(form,b);
    if(['saveLead','saveLeadType','convertLead','leadNote'].includes(form.id)){
      await submitLead(form,b);
    }else if(form.id==='chooseIndustry'){
      await api(form.id,{template:b.template,industry:b.industry,selectedModules:new FormData(form).getAll('selectedModules')});
      page=b.inviteTeam?'Team':'Overview';
      await refresh();
    }else if(['saveModule','saveModuleItem'].includes(form.id)){
      await submitModule(form,b);
    }else if(form.id==='workspaceAccess'){
      const org=Number(form.dataset.id);
      const space=installation.spaces.find(s=>s.id===org);
      const updated=await api('workspaceAccess',{org,suspended:!space.suspended,current:b.current});
      modal.close();
      if(page==='Admin'){installation=updated;paint();notice('Workspace access updated')}
    }else if(form.id==='automation'){
      const rules=data.stages.slice(0,-2).map((stage,i)=>({stage,step:b['step'+i].trim(),days:Number(b['days'+i])})).filter(r=>r.step);
      await api('automation',{revision:data.automation.revision,lead:Number(b.lead),rules});
      await refresh();notice('Automation saved');
    }else if(form.id==='changeAccess'){
      const target=data.staff.find(x=>x.id===Number(form.dataset.id));
      await api('changeAccess',{member:target.id,previous:target.role,previousGrants:target.grants,role:b.role,grants:new FormData(form).getAll('grants')});
      modal.close();await refresh();notice('Access updated');
    }else if(['changePassword','issueRecovery','revokeRecovery','recover'].includes(form.id))await submitAccount(form,b);
    else if(['issueInvoice','recordPayment'].includes(form.id))await saveBill(form,b);
    else if(['saveDocument','uploadDocument'].includes(form.id))await saveDocument(form,b);
    else if(form.id==='settings')await saveSettings(form,b);
    else if(form.id==='saveCompany'){
      await api('saveCompany',{...b,id:Number(form.dataset.id),version:Number(form.dataset.version)});
      modal.close();await refresh();notice('Company saved');
    }else if(form.id==='saveDraft'){
      const m=mailbox.items.find(x=>x.id===Number(form.dataset.id));
      const cid=mailbox.cid;
      const saved=await api('saveDraft',{...b,contactId:cid,id:m?.id,version:m?.version,recipient:mailbox.recipient});
      if(form.isConnected)await openMail(cid,saved.id);
    }else if(form.id==='interaction'){
      const result=await api('interaction',{...b,contactId:Number(form.dataset.cid)});
      if(form.isConnected){
        form.reset();form.querySelector('.err').textContent='';
        modal.querySelector('#timeline').innerHTML=timeline(result.events);
      }
    }else if(form.id==='record'){
      delete b.next;delete b.due;delete b.done;
      await api('save',{id:editing.id,version:editing.version,contactId:editing.contactId,...b,owner:Number(b.owner),tasks:readTasks(form)});
      modal.close();await refresh();notice(page==='Pipeline'?'Deal saved':!editing.id&&editing.contactId?'Deal added':'Contact saved');
    }else{await api(form.id,b);await refresh()}
  }catch(err){error(err)}finally{button.disabled=false}
});
document.addEventListener('input',e=>{
  if(e.target.closest('#docLines'))updateDocTotal();
  if(e.target.name==='billQuery')filterInvoices();
  if(e.target.name==='docSearch')filterDocuments();
  if(e.target.id==='leadQuery')filterLeads();
  if(e.target.id==='moduleSearch')filterModule();
  if(e.target.id==='workspaceSearch')document.querySelector('#workspaceRows').innerHTML=workspaceRows(e.target.value);
  if(e.target.id==='companySearch')document.querySelector('#companyList').innerHTML=companies(e.target.value.trim().toLowerCase());
  if(e.target.id==='search'){
    const q=e.target.value.trim().toLowerCase();
    document.querySelector('#table').innerHTML=contacts([...data.records,...data.leads].filter(r=>[r.name,r.company,r.email,r.title,r.detail,...data.cfg.fields.map(f=>r[f.key])].join(' ').toLowerCase().includes(q)));
  }
});
document.addEventListener('change',e=>{
  if(e.target.form?.id==='saveFlow')return flowChange(e.target);
  if(['leadOwner','leadStatus','leadPipeline'].includes(e.target.name))filterLeads();
  if(e.target.name==='billStatus')filterInvoices();
  if(e.target.name==='docStatus')filterDocuments();
  if(e.target.name==='reportRange'){reportRange=e.target.value;paint();return}
  if(e.target.name==='stage'&&e.target.form?.id==='record'){
    const field=modal.querySelector('#closeDate');
    field.hidden=active({stage:e.target.value});
    field.querySelector('input').disabled=field.hidden;
    if(!field.hidden&&active(editing)&&!field.querySelector('input').value)
      field.querySelector('input').value=data.today;
  }
  if(e.target.name==='calendarDay'&&e.target.value&&e.target.validity.valid){
    calendarDay=e.target.value;
    // Preserve the native date control and its keyboard focus while typing.
    const view=document.createElement('template');
    view.innerHTML=calendar();
    document.querySelector('.calendar').replaceWith(view.content.querySelector('.calendar'));
    return;
  }
  if(e.target.id==='skippedOnly')document.querySelector('#review').classList.toggle('issues',e.target.checked);
  if(e.target.name==='column')invalidatePreview();
  if(e.target.id==='upload'){
    const input=e.target,file=input.files[0];
    upload(file).catch(err=>{
      if(input.isConnected&&input.files[0]===file){input.value='';error(err)}
    });
  }
  if(e.target.name==='queueOwner'){queueOwner=e.target.value;paint()}
});
refresh().then(()=>{if(homeSections.has(location.hash.slice(1)))routeHome()}).catch(e=>{routeHome();if(e.message!=='Sign in to continue.')error(e)});
