'use strict';
const chatChannels=['Email','WhatsApp','Facebook','Instagram','SMS','Call'];
let chatId=0,chatFilter='All',chatQuery='',chatChannel='';
const chatCurrent=()=>data.chat.items.find(t=>t.id===data.chat.selected);
const chatIdentity=t=>({thread:t.id,version:t.version});
const chatPeople=()=>[[0,'No linked contact'],...leadPeople().map(p=>[p.contactId,p.name+' · '+p.email])];
const chatDue=t=>t.plan.length&&t.plan[0].due<=data.today;
const chatCanSend=t=>owner&&t.status!=='Closed'&&(t.channel==='Email'?data.chat.sender:data.chat.ready.includes(t.channel));
function chatMatches(t){
  return (!chatChannel||t.channel===chatChannel)&&
    (chatFilter==='All'||chatFilter===t.status||chatFilter==='Mine'&&t.assigned===me.id||
      chatFilter==='Mentions'&&t.mentions||chatFilter==='Due'&&chatDue(t))&&
    [t.name,t.address,t.preview].some(s=>s?.toLowerCase().includes(chatQuery.toLowerCase().trim()));
}
function chatRows(){
  return data.chat.items.filter(chatMatches).map(t=>btn('chatPick',`
    ${avatar(t.name||t.address,t.id)}<div class="grow"><b>${esc(t.name||t.address)}</b>
    <small>${t.channel} · ${t.status}${t.mentions?' · @'+t.mentions:''}${chatDue(t)?' · Due':''}</small>
    <p>${esc(t.preview||'New conversation')}</p></div>`,'row chatRow '+(t.id===chatId?'selected':''),t.id)).join('')||empty('No matching conversations');
}
function chatPage(){
  const c=data.chat,t=chatCurrent(),editor=me.role!=='Viewer';
  const mentions=c.items.filter(x=>x.mentions).length,due=c.items.filter(chatDue).length;
  return `<div class="stack chatPage">
    <div class="between wrap"><div class="flex wrap">
    ${[['All','All '+c.items.length],['Mine','Mine'],['Mentions','Mentions '+mentions],['Due','Due '+due],['Open','Open'],['Waiting','Waiting'],['Closed','Closed']].map(([k,v])=>btn('chatFilter',v,k===chatFilter?'primary':'flat',k)).join('')}</div>
    <div class="flex wrap">${btn('chatRefresh','Refresh')}${owner?btn('chatChannels','Channels')+btn('chatTemplates','Templates'):''}</div></div>
    ${!t?`<section class="card stack chatEmpty"><h2>One inbox for your team</h2>
    <p>Link enquiries to contacts, record calls and mention teammates. Private email drafts stay in Customer email.</p>
    <div class="flex wrap">${editor?btn('chatNew','Start a conversation','primary'):''}${owner?btn('chatChannels','Set up channels'):''}</div></section>`:
    `<div class="chatLayout card"><section class="chatSide stack">
      ${input('Search inbox','chatSearch',chatQuery,'placeholder="Name, address or latest message"')}
      ${select('Channel','inboxChannel',[['','All channels'],...chatChannels],chatChannel)}
      <div id="chatRows">${chatRows()}</div></section>
    <section class="chatMain stack"><div class="between wrap"><div class="grow"><small>${t.channel} · ${t.status} · ${esc(person(t.assigned))}</small>
      <h2>${esc(t.name||t.address)}</h2>${t.name?'<small>'+esc(t.address)+'</small>':''}</div>
      ${t.contact?btn('customer','Contact','flat',t.contact):''}${editor?btn('chatManage','Manage'):''}</div>
      <div class="flex wrap">${editor&&data.leadTypes.length?btn('chatLead','New lead','flat'):''}
      ${editor&&t.status!=='Closed'?btn('chatSequence','Follow-ups · '+t.plan.length,'flat'):''}
      ${editor&&t.mentions?btn('chatSeen','Clear mentions','flat'):''}</div>
      <div class="chatStream">${c.messages.map(m=>`<article class="chatBubble ${m.kind==='Internal note'?'chatPrivate':m.kind==='Outgoing'?'chatOut':''}">
        <small>${esc(m.actor)} · ${m.kind} · ${m.status}</small><div>${esc(m.body)}</div><small>${esc(m.at.slice(0,16))} UTC</small></article>`).join('')||empty('No messages yet. Add a note or log a conversation below.')}</div>
      ${t.plan.length?`<div class="chatNext"><b>Next follow-up · ${day(t.plan[0].due)}</b><p>${esc(t.plan[0].body)}</p>
        ${editor?btn('chatUseStep','Review step','flat'):''}</div>`:''}
      ${editor?`<form id="chatCompose" class="stack"><div class="grid">
        ${select('Action','chatKind',['Internal note','Incoming','Outgoing','Call',...(chatCanSend(t)?['Send']:[])].map(k=>[k,({Incoming:'Log incoming',Outgoing:'Log outgoing',Call:'Log call',Send:'Send via '+t.channel})[k]||k]))}
        ${select('Mention teammate','chatMention',[[0,'No mention'],...leadStaff()])}</div>
        ${select('Insert reply','chatReply',[['','Select a template'],...c.templates.map(x=>[x.id,x.name])])}
        ${input('Subject','chatSubject','','maxlength="200"')}
        <label>Message<textarea name="chatBody" rows="3" maxlength="1600" required placeholder="Write a team note…"></textarea></label>
        <small id="chatInfo"></small>${msg}<div>${submit('Add note')}</div></form>`:''}
    </section></div>`}</div>`;
}
function chatMode(){
  const f=root.querySelector('#chatCompose');
  if(!f)return;
  const e=f.elements,k=e.chatKind.value,send=k==='Send',note=k==='Internal note';
  e.chatMention.closest('label').hidden=!note;
  e.chatSubject.closest('label').hidden=!(send&&chatCurrent().channel==='Email');
  e.chatSubject.required=send&&chatCurrent().channel==='Email';
  e.chatReply.closest('label').hidden=!data.chat.templates.length;
  e.chatBody.placeholder=note?'Write a team note…':send?'Type a reply…':'Record the conversation…';
  f.querySelector('button.primary').textContent=send?'Review and send':note?'Add note':'Save log';
  f.querySelector('#chatInfo').textContent=send?'Shared with your team. Confirm the address and permission to reply.':
    k==='Incoming'?'Logging a reply reopens the conversation and cancels pending steps.':
    'Visible to the team only. Nothing will be sent.'+(f.dataset.step?' Saving an outgoing log or call completes this step.':'');
}
function chatPosition(){
  chatMode();
  const stream=root.querySelector('.chatStream');
  if(stream)stream.scrollTop=stream.scrollHeight;
}
function chatDialog(title,content,id=''){
  modal.innerHTML=`<div class="stack"><div class="between"><h2>${title}</h2>${btn('close','Close','flat')}</div>
    ${id?`<form id="${id}" class="stack">${content}${msg}${submit('Save')}</form>`:content+msg}</div>`;
  modal.showModal();
}
function chatAddress(form){
  const p=leadPeople().find(p=>p.contactId===Number(form.elements.contact.value)),ch=form.elements.channel.value;
  const leads=data.leads.filter(l=>l.contactId===p?.contactId);
  form.elements.address.value=ch==='Email'?p?.email||'':['SMS','Call','WhatsApp'].includes(ch)?
    leads.map(l=>ch==='WhatsApp'?l.whatsapp||l.phone:l.phone).find(Boolean)||'':'';
}
function chatSetup(){
  const base=location.origin+'/hooks/'+data.cfg.id+'/';
  chatDialog('Business channels',`<p>Connect dedicated business accounts only. Imported messages are shared with the entire workspace.</p>
    ${chatChannels.slice(0,-1).map(k=>`<div class="between wrap"><b>${k}</b><small>${data.chat.ready.includes(k)?'Configured':'Setup required'}${k==='Email'?' · SMTP '+(data.chat.sender?'configured':'off'):''}</small></div>`).join('')}
    ${data.chat.ready.includes('Email')?btn('chatSync','Import recent mailbox messages'):''}
    ${input('Meta callback','metaCallback',base+'meta','readonly')}${input('Twilio SMS callback','smsCallback',base+'sms','readonly')}
    <small>Use a public HTTPS host for webhooks. Set DAYMARK_CHANNELS_${data.cfg.id} on the server. See INBOX.md for credentials and verification. Call history is logged manually.</small>`);
}
function chatSequence(t){
  chatDialog('Follow-up sequence',`<p>Schedule up to three review dates, in days from today. Replies cancel remaining steps. Sending requires confirmation.</p>
    ${[0,1,2].map(i=>{
      const step=t.plan[i], days=step?Math.max(0,Math.round((Date.parse(step.due)-Date.parse(data.today))/86400000)):[1,3,7][i];
      return `<div class="stack">${input('Step '+(i+1)+' · days','days'+i,days,'type="number" min="0" max="365"')}
        <label>Suggested reply<textarea name="step${i}" rows="2" maxlength="1600">${esc(step?.body)}</textarea></label></div>`;
    }).join('')}<small>Clear all suggested replies and save to cancel the sequence.</small>`,'chatPlan');
}
async function chatAction(a,v){
  const t=data?.chat&&chatCurrent();
  if(a==='chatJump'){
    chatId=Number(v);page='Inbox';chatFilter='All';chatChannel=chatQuery='';
    return refresh();
  }
  if(a==='chatNew'){
    chatDialog('New conversation',select('Contact','contact',chatPeople(),v||0)+select('Channel','channel',chatChannels)+
      input('Email, phone with country code or social ID','address','','required maxlength="254"')+'<small>One conversation per channel and address. Opening it sends nothing.</small>','chatStart');
    return chatAddress(modal.querySelector('form'));
  }
  if(a==='chatChannels')return chatSetup();
  if(a==='chatSync'){
    if(!confirm('Share the latest 25 inbox messages with everyone in this workspace?'))return;
    const result=await api(a);modal.close();await refresh();notice(result.count+' new messages imported');return;
  }
  if(a==='chatManage')return chatDialog('Manage conversation',select('Linked contact','contact',chatPeople(),t.contact||0)+
    select('Assigned to','assigned',[[0,'Unassigned'],...leadStaff()],t.assigned||0)+
    select('Status','status',['Open','Waiting','Closed'],t.status)+'<small>Closing cancels pending follow-ups.</small>','chatUpdate');
  if(a==='chatTemplates')return chatDialog('Shared replies',data.chat.templates.map(x=>`<div class="row"><div class="grow"><b>${esc(x.name)}</b><p>${esc(x.body)}</p></div>${btn('chatRemove','Remove','flat warn',x.id)}</div>`).join('')+
    input('New template name','name','','required maxlength="80"')+'<label>Reply<textarea required name="body" maxlength="1600" rows="4" placeholder="Hello {{name}}, …"></textarea></label>','chatTemplate');
  if(a==='chatSequence')return chatSequence(t);
  if(a==='chatUseStep'){
    const f=root.querySelector('#chatCompose');
    f.elements.chatKind.value=chatCanSend(t)?'Send':t.channel==='Call'?'Call':'Outgoing';
    f.elements.chatBody.value=t.plan[0].body;f.dataset.step='1';chatMode();f.elements.chatBody.focus();return;
  }
  if(a==='chatLead'){
    leadEditor(0,t.contact||0);
    const f=modal.querySelector('#saveLead');
    if(!t.contact&&t.channel==='Email')f.elements.email.value=t.address;
    if(['SMS','WhatsApp','Call'].includes(t.channel))f.elements[t.channel==='WhatsApp'?'whatsapp':'phone'].value=t.address;
    if([...f.elements.source.options].some(o=>o.value===t.channel))f.elements.source.value=t.channel;
    f.elements.title.value=t.channel+' enquiry';
    f.dataset.chatThread=t.id;return;
  }
  if(a==='chatRemove'){
    if(!confirm('Delete this shared template?'))return;
    await api('chatDeleteTemplate',{id:Number(v)});modal.close();
  }
  if(a==='chatSeen')await api('chatSeen',chatIdentity(t));
  if(a==='chatPick')chatId=Number(v);
  if(a==='chatFilter'){chatFilter=v;return chatApplyFilter()}
  await refresh();
  if(a==='chatPick')root.querySelector('.chatMain')?.scrollIntoView({block:'nearest'});
}
async function chatApplyFilter(){
  const first=data.chat.items.find(chatMatches);
  if(first){chatId=first.id;await refresh()}
  else paint();
}
async function chatSubmit(f,b){
  const t=data?.chat&&chatCurrent(),key=t?chatIdentity(t):{};
  let action=f.id,payload={...b,...key},message='Saved';
  if(action==='chatCompose'){
    const send=b.chatKind==='Send';
    payload={...key,body:b.chatBody,kind:b.chatKind,mention:b.chatKind==='Internal note'?Number(b.chatMention):0,complete:!!f.dataset.step};
    action=send?'chatSend':'chatLog';
    if(send){
      if(!confirm('Send via '+t.channel+(t.channel==='Email'?' from '+data.chat.sender+' · '+b.chatSubject:'')+' to '+t.address+' now?\n\n'+b.chatBody))return;
      Object.assign(payload,{channel:t.channel,recipient:t.address,confirm:true,sender:data.chat.sender,subject:b.chatSubject});
    }
  }
  if(action==='chatStart'||action==='chatUpdate')payload.contact=Number(b.contact);
  if(action==='chatUpdate')payload.assigned=Number(b.assigned);
  if(action==='chatPlan')payload.steps=[0,1,2].map(i=>({body:b['step'+i],days:Number(b['days'+i])})).filter(s=>s.body.trim());
  const result=await api(action,payload);
  if(action==='chatStart'){
    page='Inbox';chatId=result.thread;chatFilter='All';chatQuery=chatChannel='';
  }
  if(result.status)message=result.status==='Accepted'?'Accepted by provider. Delivery unconfirmed.':'Submission · '+result.status;
  modal.close();await refresh();notice(message);
}
document.addEventListener('change',e=>{
  const el=e.target;
  if(el.form?.id==='chatStart'&&['contact','channel'].includes(el.name))chatAddress(el.form);
  if(el.name==='chatKind'){delete el.form.dataset.step;chatMode()}
  if(el.name==='chatReply'){
    const template=data.chat.templates.find(x=>x.id===Number(el.value));
    if(template)el.form.elements.chatBody.value=template.body.replaceAll('{{name}}',()=>chatCurrent().name||'there');
  }
  if(el.name==='inboxChannel'){chatChannel=el.value;chatApplyFilter().catch(error)}
});
document.addEventListener('input',e=>{
  if(e.target.name==='chatSearch'){chatQuery=e.target.value;root.querySelector('#chatRows').innerHTML=chatRows()}
});
function chatNotices(){
  return data.inbox.chats.map(t=>`<div class="row wrap"><div class="grow"><b>${esc(t.name)} · ${t.channel}</b>
    <small>${[t.mentions?'@ mentions · '+t.mentions:'',t.due?'Follow-up due '+day(t.due):''].filter(Boolean).join(' · ')}</small></div>
    ${btn('chatJump','Open inbox','',t.thread)}</div>`).join('');
}
