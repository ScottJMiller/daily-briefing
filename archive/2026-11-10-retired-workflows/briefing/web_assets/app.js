const $=s=>document.querySelector(s);
const escape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const audio=$('#audio');
const labels={news:'NEWS & DEVELOPMENTS',analysis:'ANALYSIS & RESEARCH',how_to:'HOW-TO & ENGINEERING',tools:'TOOLS & RESOURCES'};
let bootstrap,edition,view='today',documentTab='briefing',follow=true,chunkIndex=-1,articles=[],page=0,currentRecord;
let viewVersion=0,lastPositionSave=0,toastTimer,searchTimer,pendingAction,libraryKind='articles';
const positionKey=()=>edition?`briefing:position:${edition.id}:${edition.audio_hash}`:null;
const saved=(key,fallback)=>{try{return JSON.parse(localStorage.getItem(key))??fallback}catch{return fallback}};
const store=(key,value)=>{try{localStorage.setItem(key,JSON.stringify(value))}catch{}};
const fmt=s=>Number.isFinite(s)?`${String(Math.floor(s/60)).padStart(2,'0')}:${String(Math.floor(s%60)).padStart(2,'0')}`:'—:—';
const when=s=>s?new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'}).format(new Date(s)):'Time not supplied';
const money=n=>`$${Number(n||0).toFixed(2)}`;
function toast(message){$('#toast').textContent=message;$('#toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('#toast').hidden=true,5000)}
async function api(path,body){
  const options=body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Briefing-Token':bootstrap.token},body:JSON.stringify(body)};
  const response=await fetch(path,options);let data;
  try{data=await response.json()}catch{throw Error('The local service returned an unexpected response.')}
  if(!response.ok)throw Error(data.error||`Local request failed (${response.status}).`);
  return data;
}
function guard(fn){return (...args)=>{try{return Promise.resolve(fn(...args)).catch(e=>toast(e.message))}catch(e){toast(e.message)}}}
function drawSidebar(data){
  const u=data.usage;$('#budget-total').innerHTML=`${money(u.settled)}<small>/ ${money(u.limit)}</small>`;
  $('#budget-fill').style.width=`${Math.min(100,(Number(u.settled)+Number(u.reserved))/Number(u.limit)*100)}%`;
  const google=u.google_chirp3_hd;
  $('#budget-note').textContent=google?`${u.month} · ${money(u.reserved)} reserved. Budget at list price; estimated invoice so far ${money(u.estimated_invoice_settled_usd)}. Chirp: ${google.recorded_characters.toLocaleString()} / ${google.monthly_free_characters.toLocaleString()} free characters. Project usage only.`:`${u.month||'This month'} · ${money(u.reserved)} reserved. Google counted at list price.`;
  $('#library-counts').innerHTML=`<dt>ARTICLES</dt><dd>${data.counts.articles.toLocaleString()} FILES</dd><dt>RELATED TOPICS</dt><dd>${data.counts.topics.toLocaleString()} THREADS</dd><dt>EVENTS</dt><dd>${data.counts.events.toLocaleString()} RECORDS</dd>`;
  drawAutomation(data.automation);
}
function drawAutomation(data){
  const status=data?.status||'unknown',node=$('#automation-status');
  node.className=`automation-status is-${status}`;
  node.textContent=({running:'● RUNNING',queued:'◷ QUEUED',idle:'○ IDLE',unknown:'○ STATUS UNAVAILABLE'})[status]||'○ STATUS UNAVAILABLE';
  node.title='Daily briefings, event checks and other processing. Refreshes every 15 seconds.';
}
function savePosition(){if(edition&&audio.currentTime>0)store(positionKey(),audio.currentTime)}
function setFollow(on){follow=on;$('#follow').textContent=on?'● FOLLOWING AUDIO':'↳ RESUME FOLLOW';$('#follow').setAttribute('aria-pressed',String(on));if(on)sync(true)}
function sync(force=false){
  if(!edition)return;
  $('#elapsed').textContent=fmt(audio.currentTime);$('#duration').textContent=fmt(audio.duration||edition.duration);
  const duration=Number.isFinite(audio.duration)?audio.duration:edition.duration||0;
  $('#seek').value=duration?audio.currentTime/duration*100:0;
  const timing=edition.timing;if(!timing?.chunks.length)return;
  const time=audio.currentTime*(duration?timing.duration/duration:1);
  let index=timing.chunks.findIndex(c=>time>=c.start&&time<c.end);
  if(index<0)index=time>=timing.duration?timing.chunks.length-1:0;
  const nodes=$$('#transcript-content p');
  if(index!==chunkIndex||force){const voice=timing.chunks[index]?.voice;if(voice)$('#voice-label').textContent=`CHIRP 3: HD / ${voice.split('-').at(-1).toUpperCase()} · ${voice.slice(0,5)}`;nodes.forEach((n,i)=>n.classList.toggle('active',i===index));chunkIndex=index;$('#sync-label').textContent=`APPROX. SYNC · PASSAGE ${String(index+1).padStart(2,'0')} / ${timing.chunks.length}`}
  if(follow&&nodes[index]){
    const c=timing.chunks[index],fraction=Math.max(0,Math.min(1,(time-c.start)/(c.end-c.start)));
    const box=$('#transcript'),node=nodes[index];
    const top=node.getBoundingClientRect().top-box.getBoundingClientRect().top+box.scrollTop;
    const lineHeight=parseFloat(getComputedStyle(box).lineHeight);
    const lines=Math.max(1,Math.round(node.offsetHeight/lineHeight));
    box.scrollTop=Math.max(0,top+Math.floor(fraction*lines)*lineHeight-2*lineHeight);
  }
  if(Date.now()-lastPositionSave>5000){savePosition();lastPositionSave=Date.now()}
}
function $$(selector){return [...document.querySelectorAll(selector)]}
async function selectEdition(id){
  savePosition();audio.pause();
  const data=await api(`/api/editions/${id}`);edition=data;chunkIndex=-1;
  $('#edition-select').value=id;
  $('#edition-label').textContent=`EDITION ${String(data.revision).padStart(2,'0')} · ${data.date}`;
  $('#edition-title').textContent=new Intl.DateTimeFormat('en-US',{timeZone:'UTC',weekday:'long',month:'long',day:'numeric'}).format(new Date(data.date+'T12:00:00Z'));
  $('#edition-status').textContent=data.audio_url?'● AUDIO READY':'○ TEXT READY';
  const voice=data.voice||bootstrap.audio.voice;
  $('#voice-label').textContent=`${voice.includes('-Chirp3-HD-')?'CHIRP 3: HD':(data.model||'OPENAI').toUpperCase()} / ${voice.split('-').at(-1).toUpperCase()}`;
  $('#play').disabled=!data.audio_url;$('#seek').disabled=!data.audio_url;
  $('#back').disabled=!data.audio_url;$('#forward').disabled=!data.audio_url;
  $('#transcript-content').replaceChildren();
  if(data.timing?.chunks.length){
    for(const chunk of data.timing.chunks){const p=document.createElement('p');p.textContent=chunk.text;p.dataset.chunk=chunk.index;$('#transcript-content').append(p)}
  }else{const p=document.createElement('p');p.textContent=data.narration||'No narration text is available.';$('#transcript-content').append(p)}
  const notice=$('#audio-notice');notice.hidden=!!data.audio_url&&!data.timing_error;
  notice.replaceChildren();
  if(!data.audio_url){notice.append(document.createTextNode('This edition has text ready. Generate its narration when you want to listen. '));const b=document.createElement('button');b.textContent='[ GENERATE AUDIO → ]';b.dataset.job='audio';notice.append(b)}
  else if(data.timing_error)notice.textContent=data.timing_error+' Playback remains available.';
  if(data.audio_url){audio.src=data.audio_url;audio.load()}else{audio.removeAttribute('src');audio.load()}
  $('#playback-status').textContent=data.audio_url?'READY / PRESS PLAY':'TEXT ONLY';
  $('#elapsed').textContent='00:00';$('#duration').textContent=fmt(data.duration);$('#seek').value=0;
  setFollow(true);if(view==='today')renderToday();
}
audio.addEventListener('loadedmetadata',()=>{const p=saved(positionKey(),0);if(p>0&&p<audio.duration-2)audio.currentTime=p;sync(true)});
audio.addEventListener('timeupdate',()=>sync());
audio.addEventListener('seeking',()=>sync(true));
audio.addEventListener('play',()=>{$('#play').textContent='Ⅱ';$('#play').setAttribute('aria-label','Pause briefing');$('#playback-status').textContent='PLAYING / LOCAL AUDIO'});
audio.addEventListener('pause',()=>{$('#play').textContent='▶';$('#play').setAttribute('aria-label','Play briefing');if(edition?.audio_url)$('#playback-status').textContent='PAUSED';savePosition()});
audio.addEventListener('ended',()=>{$('#playback-status').textContent='TRANSMISSION COMPLETE';store(positionKey(),0)});
audio.addEventListener('error',()=>{if(edition?.audio_url)toast('This audio could not be loaded. Check Activity or regenerate it explicitly.')});
$('#play').onclick=guard(async()=>{if(audio.paused)await audio.play();else audio.pause()});
$('#back').onclick=()=>{audio.currentTime=Math.max(0,audio.currentTime-15);sync(true)};
$('#forward').onclick=()=>{audio.currentTime=Math.min(audio.duration||0,audio.currentTime+15);sync(true)};
$('#seek').oninput=()=>{audio.currentTime=Number($('#seek').value)/100*(audio.duration||edition.duration||0);sync(true)};
$('#speed').value=String(saved('briefing:speed',1));audio.playbackRate=Number($('#speed').value);
$('#speed').onchange=()=>{audio.playbackRate=Number($('#speed').value);store('briefing:speed',audio.playbackRate)};
$('#volume').value=String(saved('briefing:volume',1));audio.volume=Number($('#volume').value);
$('#volume').oninput=()=>{audio.volume=Number($('#volume').value);store('briefing:volume',audio.volume)};
$('#follow').onclick=()=>setFollow(!follow);
for(const event of ['wheel','touchstart'])$('#transcript').addEventListener(event,()=>setFollow(false),{passive:true});
$('#transcript').addEventListener('keydown',e=>{if(['ArrowUp','ArrowDown','PageUp','PageDown','Home','End'].includes(e.key))setFollow(false)});
$('#transcript').addEventListener('pointerdown',e=>{if(e.clientX>$('#transcript').getBoundingClientRect().right-18)setFollow(false)});
$('#transcript').addEventListener('dblclick',e=>{const p=e.target.closest('[data-chunk]');if(p&&edition?.timing&&edition.audio_url){const c=edition.timing.chunks[Number(p.dataset.chunk)];audio.currentTime=c.start*(audio.duration/edition.timing.duration);setFollow(true)}});
window.addEventListener('resize',()=>sync(true));window.addEventListener('pagehide',savePosition);
$('#edition-select').onchange=guard(()=>selectEdition($('#edition-select').value));
function renderToday(){
  if(!edition){$('#view-content').innerHTML='<div class="empty-state"><b>╶ ─ ╴</b>No editions have been published yet. Use Activity to start reading new mail.</div>';return}
  $('#view-content').innerHTML=`<div class="content-tabs today-tabs">${[['briefing','BRIEFING'],['index','READING INDEX'],['medium','MEDIUM']].map(([key,label])=>`<button data-doc="${key}" class="${documentTab===key?'active':''}" aria-pressed="${documentTab===key}">${label}</button>`).join('')}<button class="text-key" data-open-briefing>[ POP OUT BRIEFING ↗ ]</button>${edition.notebook_url?`<a class="text-key" href="${edition.notebook_url}" download="narration_for-notebook.txt">[ NOTEBOOK TEXT ↓ ]</a>`:''}<button class="text-key" data-job="audio">[ GENERATE / REUSE AUDIO ]</button></div>${edition.parts.length>1?`<div class="actions">${edition.parts.map(p=>`<button data-part="${p.number}">[ PART ${p.number} ]</button>`).join('')}</div>`:''}${documentTab==='medium'?renderMedium():`<article class="reading-text edition-reading">${documentTab==='briefing'?edition.html:edition.index_html}</article>`}`;
}
function renderMedium(){
  const items=edition.medium||[];
  if(!items.length)return '<div class="empty-state"><b>╶ ─ ╴</b>No Medium articles in this edition’s emails.</div>';
  const grouped=new Set(items.map(i=>i.email_date)).size>1||items[0].email_date!==edition.date;
  let date='';
  return `<section class="reading-text edition-reading medium-reading" aria-label="Medium articles"><p class="medium-summary">${items.length} articles · ${items.filter(i=>i.included).length} in this briefing</p>${items.map(item=>{
    const heading=grouped&&item.email_date!==date?`<h2 class="medium-date">${escape(new Intl.DateTimeFormat('en-US',{timeZone:'UTC',month:'long',day:'numeric',year:'numeric'}).format(new Date(item.email_date+'T12:00:00Z')))} digest</h2>`:'';
    date=item.email_date;
    const byline=[item.author,item.publication?`${item.author?'in ':''}${item.publication}`:''].filter(Boolean).join(' ');
    return `${heading}<article class="medium-card" data-medium-id="${escape(item.post_id)}"><h3><a href="${escape(item.url)}" target="_blank" rel="noopener noreferrer">${escape(item.title)} ↗</a></h3>${byline||item.category?`<p class="medium-byline">${escape(byline)}${item.category?`${byline?' · ':''}${escape(item.category)}`:''}</p>`:''}${item.blurb?`<p class="medium-blurb">${escape(item.blurb)}</p>`:''}${item.included?'<span class="badge medium-included">IN THIS BRIEFING</span>':''}</article>`;
  }).join('')}</section>`;
}
function openBriefing(){
  if(!edition)return;
  $('#briefing-dialog-label').textContent=`BRIEFING · ${edition.date} · REV ${edition.revision}`;
  $('#briefing-content').innerHTML=`<article class="reading-text edition-reading">${edition.html}</article>`;
  $('#briefing-dialog').scrollTop=0;
  $('#briefing-dialog').showModal();
}
$('#close-briefing').onclick=()=>$('#briefing-dialog').close();
function libraryCards(){
  const root=$('#article-list');if(!root)return;
  const slice=articles.slice(page*20,page*20+20);
  root.innerHTML=slice.length?slice.map(a=>`<article class="article-card"><div class="card-meta"><span>${escape(a.genre||labels[a.category]||'UNCLASSIFIED')}</span><span>${escape(a.scope.replaceAll('_',' ').toUpperCase())}</span>${a.queue_state==='saved'?'<span class="badge">SAVED</span>':''}</div><h3><button data-record="${a.id}">${escape(a.title)}</button></h3><p>${escape(a.takeaway)}</p><div class="actions"><button data-record="${a.id}">[ READ FILE → ]</button><button data-save="${a.id}" data-action="${a.queue_state==='saved'?'inbox':'saved'}">[ ${a.queue_state==='saved'?'UNSAVE':'SAVE +'} ]</button></div></article>`).join(''):'<div class="empty-state"><b>╶ ─ ╴</b>No matching files. Try another search or save an article from the library.</div>';
  $('#list-count').textContent=`${articles.length} FILES`;
  $('#pagination').innerHTML=articles.length>20?`<button id="previous-page" ${page===0?'disabled':''}>← PREVIOUS</button><span>${page+1} / ${Math.ceil(articles.length/20)}</span><button id="next-page" ${(page+1)*20>=articles.length?'disabled':''}>NEXT →</button>`:'';
  if($('#previous-page'))$('#previous-page').onclick=()=>{page--;libraryCards()};
  if($('#next-page'))$('#next-page').onclick=()=>{page++;libraryCards()};
}
async function loadLibrary(){
  const version=++viewVersion;const params=new URLSearchParams();
  params.set('kind',libraryKind);
  if(view==='saved')params.set('saved','1');
  if($('#library-query')?.value)params.set('q',$('#library-query').value);
  if($('#library-category')?.value)params.set('category',$('#library-category').value);
  const data=await api('/api/library?'+params);
  if(version!==viewVersion||!['library','saved'].includes(view))return;
  articles=data.articles;page=0;libraryCards();
}
async function renderLibrary(){
  $('#view-content').innerHTML=`<div class="view-header"><h2>${view==='saved'?'Saved reading':'Reading library'}</h2><span id="list-count" class="eyebrow">LOADING…</span></div><div class="content-tabs"><button data-library-kind="articles" class="${libraryKind==='articles'?'active':''}">ARTICLES</button><button data-library-kind="topics" class="${libraryKind==='topics'?'active':''}">RELATED TOPICS</button></div><div class="filters"><input id="library-query" type="search" placeholder="Search titles, methods, findings…" aria-label="Search article library"><select id="library-category" aria-label="Filter category"><option value="">ALL CATEGORIES</option>${Object.entries(labels).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></div><div id="article-list"></div><div id="pagination" class="pagination"></div>`;
  $('#library-query').oninput=()=>{clearTimeout(searchTimer);searchTimer=setTimeout(guard(loadLibrary),200)};
  $('#library-category').onchange=guard(loadLibrary);await loadLibrary();
}
async function openRecord(id){
  const data=await api('/api/records/'+id);currentRecord=id;
  $('#record-content').innerHTML=`<div class="reading-text">${data.html}</div><div class="actions"><button data-save="${id}" data-action="${data.record.queue_state==='saved'?'inbox':'saved'}">[ ${data.record.queue_state==='saved'?'UNSAVE':'SAVE +'} ]</button><button data-save="${id}" data-action="dismissed">[ DISMISS ]</button></div><h3>Personal notes</h3>${data.notes.length?data.notes.map(n=>`<div class="personal-note">${escape(n.body_markdown)}</div>`).join(''):'<p class="side-note">No notes attached to this file.</p>'}<form id="note-form"><label for="note-text">ADD A NOTE</label><textarea id="note-text" required maxlength="8000" placeholder="What do you want to remember?"></textarea><button type="submit">[ SAVE NOTE + ]</button></form><form id="dive-form"><label for="dive-question">A QUESTION FOR DEEPER READING</label><textarea id="dive-question" required maxlength="8000" placeholder="What would you like to investigate?"></textarea><div class="actions"><button type="submit">[ QUEUE QUESTION ]</button><button type="button" id="run-dive">[ RESEARCH NOW → ]</button></div><p class="side-note">Research now follows supporting sources and uses the shared cloud allowance.</p></form>`;
  $('#note-form').onsubmit=guard(async e=>{e.preventDefault();await api('/api/records/'+id,{action:'note',text:$('#note-text').value});toast('Note saved.');await openRecord(id)});
  $('#dive-form').onsubmit=guard(async e=>{e.preventDefault();await api('/api/records/'+id,{action:'dive',text:$('#dive-question').value});toast('Research question queued.')});
  $('#run-dive').onclick=guard(()=>{const question=$('#dive-question').value.trim();if(!question)throw Error('Enter a research question first.');confirmJob('dive',{record:id,question})});
  if(!$('#record-dialog').open)$('#record-dialog').showModal();
}
$('#close-record').onclick=()=>$('#record-dialog').close();
async function renderEvents(mode='upcoming'){
  const version=++viewVersion;
  const data=await api('/api/events?mode='+mode);if(view!=='events'||version!==viewVersion)return;
  const safeLink=url=>/^https?:\/\//i.test(url||'')?escape(url):null;
  $('#view-content').innerHTML=`<div class="view-header"><h2>Events & learning</h2><button data-job="events">[ CHECK MAIL ]</button></div><div class="content-tabs">${['upcoming','recordings','all'].map(m=>`<button data-event-mode="${m}" class="${m===mode?'active':''}">${m.toUpperCase()}</button>`).join('')}</div>${data.events.length?data.events.map(e=>`<article class="event-card"><div class="card-meta"><span>${escape(e.event_kind.toUpperCase())}</span><span>${escape(e.schedule_status.replaceAll('_',' ').toUpperCase())}</span><span>${escape(e.attendance_mode.replaceAll('_',' ').toUpperCase())}</span></div><h3>${escape(e.title)}</h3><p class="schedule">${e.starts_at?escape(when(e.starts_at)):'No confirmed live time'}</p><p>${escape(e.description)}</p><p class="side-note">Original: ${escape(e.original_schedule_text||'Not supplied')}<br>Recording: ${escape(e.recording_availability.replaceAll('_',' '))}${e.issues.length?'<br>'+escape(e.issues.join(' · ')):''}</p><div class="actions">${e.starts_at&&['confirmed','email_only'].includes(e.schedule_status)&&e.attendance_mode!=='on_demand'?`<a href="/api/events/${e.id}/calendar">[ DOWNLOAD CALENDAR ]</a>`:''}${safeLink(e.registration_url)?`<a target="_blank" rel="noopener noreferrer" href="${safeLink(e.registration_url)}">[ EVENT PAGE ↗ ]</a>`:''}${safeLink(e.recording_url)?`<a target="_blank" rel="noopener noreferrer" href="${safeLink(e.recording_url)}">[ RECORDING ↗ ]</a>`:''}</div></article>`).join(''):'<div class="empty-state"><b>╶ ─ ╴</b>No matching events. Try the other views for recordings or unconfirmed schedules.</div>'}`;
}
async function renderActivity(){
  const version=++viewVersion,data=await api('/api/activity');if(view!=='activity'||version!==viewVersion)return;
  drawAutomation(data.automation);
  const activity=data.automation?.status;
  const message=activity==='running'?'● Processing is active. Reading and playback remain available.':activity==='queued'?'◷ A browser task is queued.':activity==='unknown'?'○ Processing status is unavailable.':'○ No active processing.';
  const daily=data.briefing;
  const outcome=({assembly_failed:'ASSEMBLY FAILED — no briefing was published.',ready:'BRIEFING PUBLISHED',partial:daily.unfinished_reading?'BRIEFING PUBLISHED — unfinished email reading':'BRIEFING PUBLISHED — partial processing',not_created:'NO BRIEFING PUBLISHED YET'})[daily.state];
  const canRebuild=daily.retry_run_id&&(!daily.edition_id||daily.state==='partial');
  const names={daily:'SCHEDULED BRIEFING',events:'EVENT CHECK',briefing:'BRIEFING RUN',rebuild:'BRIEFING REBUILD',retry_mail:'EMAIL READING RETRY',audio:'AUDIO GENERATION',retry_audio:'AUDIO RETRY',run:'MAIL PROCESSING',dive:'RESEARCH'};
  $('#view-content').innerHTML=`<div class="view-header"><h2>Processing activity</h2><button id="refresh-activity">[ REFRESH ↻ ]</button></div>
    <div class="notice">${message}${daily.state==='assembly_failed'?`<br>${escape(daily.date)}: briefing assembly failed; no edition was published.`:''}</div>
    <section class="activity-stage activity-briefing"><h3>TODAY’S BRIEFING · ${escape(daily.date)}</h3><p class="${daily.state==='assembly_failed'?'warning':''}">${outcome}</p>
    ${canRebuild?`<button data-job="rebuild" data-run="${escape(daily.retry_run_id)}" data-date="${escape(daily.date)}">[ ${daily.edition_id?'REBUILD FROM SAVED READING':'RETRY BRIEFING ASSEMBLY'} → ]</button>`:''}
    ${daily.selected_messages!=null?`<p>${daily.completed_messages} / ${daily.selected_messages} emails are currently complete for this run’s selection. Saved reading work is retained.</p>`:''}
    ${daily.state==='assembly_failed'?'<p>The failure occurred while assembling the saved reading into a briefing. Audio can be generated after a briefing is published.</p>':''}
    ${canRebuild?'<p class="side-note">Reuses this run’s exact saved email selection, including older arrivals. Does not check mail or fetch articles again. Retry unfinished reading first to include that content in a new revision.</p>':''}</section>
    <section class="activity-stage activity-mail"><h3>EMAIL READING</h3><p>${data.pending.length} emails have unfinished reading tasks. This count does not include briefing assembly or audio.</p><div class="actions"><button data-job="run">[ READ NEW MAIL → ]</button>${daily.unfinished_reading&&daily.retry_run_id?`<button data-job="retry_mail" data-run="${escape(daily.retry_run_id)}" data-date="${escape(daily.date)}">[ RETRY UNFINISHED EMAIL READING ]</button>`:''}</div><p class="side-note">Reading retry uses only this run’s unfinished saved emails. It does not scan the mailbox, assemble a briefing or generate audio. Rebuild afterward to include the recovered reading.</p></section>
    <section class="activity-stage activity-audio"><h3>AUDIO FOR SELECTED EDITION</h3><p>${edition?`${escape(edition.date)} · REV ${String(edition.revision).padStart(2,'0')} · ${edition.audio_url?'Recording available':'No completed recording'}`:'Select a published edition first.'}</p>
    <div class="actions"><button data-job="audio" ${edition?'':'disabled'}>[ GENERATE / RESUME AUDIO ]</button><button data-job="retry_audio" ${edition?'':'disabled'}>[ RETRY FAILED AUDIO CHUNKS ]</button></div><p class="side-note">Uses the selected edition’s narration and the voice mode in Settings. Successful audio is reused; retry permits new attempts for failed chunks. These actions do not assemble a briefing.</p></section>
    ${data.log.length?`<pre class="log-view">${escape(data.log.join('\n'))}</pre>`:''}<h3>RECENT RUNS & CHECKS</h3>
    ${data.reports.map(r=>`<article class="activity-card"><h3>${escape(names[r.kind]||r.kind?.toUpperCase()||'BRIEFING')} <span class="badge">${escape((r.status||'unknown').toUpperCase())}</span></h3><p>${escape(when(r.time))}${r.date?' · '+escape(r.date):''}${r.selected!=null?' · '+r.completed+' / '+r.selected+' emails read':''}</p>${(r.errors?.length||r.audio_error)?`<details><summary>Inspect retained issues</summary><pre>${escape((r.errors||[]).map(e=>typeof e==='string'?e:JSON.stringify(e)).join('\n'))}${r.audio_error?'\nAudio: '+escape(r.audio_error):''}</pre></details>`:''}</article>`).join('')}`;
  $('#refresh-activity').onclick=guard(renderActivity);
}
async function renderSettings(){
  const version=++viewVersion,data=await api('/api/settings');if(view!=='settings'||version!==viewVersion)return;
  $('#view-content').innerHTML=`<div class="view-header"><h2>Settings</h2><span class="eyebrow">THIS COMPUTER ONLY</span></div><form id="settings-form" class="settings-form"><label for="narration-mode">NARRATION VOICES</label><select id="narration-mode"><option value="topic_cycle" ${data.audio.narration_mode==='topic_cycle'?'selected':''}>Alternate by topic · en-US</option><option value="single" ${data.audio.narration_mode!=='topic_cycle'?'selected':''}>Single voice</option></select><p>Topic rotation cycles Algenib → Laomedeia → Umbriel. A topic keeps its voice across audio chunks. The single-voice selector below applies in Single voice mode.</p><label for="voice-name">CHIRP 3: HD VOICE</label><select id="voice-name" required>${['en-US','en-GB'].map(language=>`<optgroup label="${language==='en-US'?'American English · en-US':'British English · en-GB'}">${data.voice_choices.filter(choice=>choice.language===language).map(choice=>`<option value="${escape(choice.id)}" ${choice.id===data.audio.voice?'selected':''}>${escape(choice.name)} · ${language}</option>`).join('')}</optgroup>`).join('')}</select><p>Choose Algenib, Laomedeia or Umbriel in American or British English. Save to use this voice and locale for future audio; existing recordings keep their original voice.</p><label for="monthly-budget">SHARED MONTHLY LIMIT / USD</label><input id="monthly-budget" type="number" min="0.01" max="12" step="0.01" value="${escape(data.settings.monthly_budget_usd)}" required><p>Approved ceiling: $12. The budget counts Google audio at list price. Your verified Chirp 3: HD allowance is 1,000,000 characters per month; the invoice estimate applies it to recorded project usage.</p><label class="check-label"><input id="automatic-audio" type="checkbox" ${data.settings.generate_audio?'checked':''}> Generate audio with new briefings</label><label>DAILY SCHEDULE</label><p>${escape(data.settings.processing_start)} · ${escape(data.settings.timezone)}. Existing systemd timers manage the schedule. Time changes require updating the timer through the CLI.</p><button type="submit" class="filled">[ SAVE SETTINGS → ]</button><div class="preferences"><p class="eyebrow">BROWSER DISPLAY PREFERENCES</p><label class="check-label"><input id="effects" type="checkbox" ${saved('briefing:effects',true)?'checked':''}> <span>Subtle phosphor / scanline finish <span class="preference-mode">(dark mode only)</span></span></label><label class="check-label"><input id="alternate-light-fonts" type="checkbox" ${saved('briefing:alternate-light-fonts',false)?'checked':''}> <span>Fraunces headings / Epilogue Light 300 body <span class="preference-mode">(light mode only)</span></span></label><p>Leave unchecked for Yeseva One headings / Josefin Sans Light 300 body.</p><label class="check-label"><input id="large-text" type="checkbox" ${saved('briefing:large-text',false)?'checked':''}> Larger reading text</label></div></form>`;
  $('#settings-form').onsubmit=guard(async e=>{e.preventDefault();await api('/api/settings',{voice:$('#voice-name').value,narration_mode:$('#narration-mode').value,monthly_budget_usd:$('#monthly-budget').value,generate_audio:$('#automatic-audio').checked});toast('Settings saved. New jobs use these preferences.');await refreshBootstrap()});
  const voiceMode=()=>{$('#voice-name').disabled=$('#narration-mode').value==='topic_cycle'};$('#narration-mode').onchange=voiceMode;voiceMode();
  $('#effects').onchange=()=>{store('briefing:effects',$('#effects').checked);applyPreferences()};
  $('#alternate-light-fonts').onchange=()=>window.BriefingAppearance.setAlternateLightFonts($('#alternate-light-fonts').checked);
  const lab=document.createElement('p');const link=document.createElement('a');link.href='/auditions';link.textContent='[ AUDITION US / GB VOICES → ]';lab.append(link);$('#voice-name').after(lab);
  $('#large-text').onchange=()=>{store('briefing:large-text',$('#large-text').checked);applyPreferences();sync(true)};
}
for(const event of ['briefing-theme-change','briefing-font-change'])window.addEventListener(event,()=>{requestAnimationFrame(()=>document.fonts.ready.then(()=>sync(true)))});
function applyPreferences(){document.body.classList.toggle('no-effects',!saved('briefing:effects',true));document.body.classList.toggle('large-text',saved('briefing:large-text',false))}
async function navigate(next){
  view=next;++viewVersion;
  $$('[data-view]').forEach(b=>{b.classList.toggle('selected',b.dataset.view===view);if(b.closest('nav'))b.setAttribute('aria-current',b.dataset.view===view?'page':'false')});
  if(view==='today')renderToday();else if(['library','saved'].includes(view))await renderLibrary();else if(view==='events')await renderEvents();else if(view==='activity')await renderActivity();else if(view==='settings')await renderSettings();
}
function confirmJob(kind,extra={}){
  if(['audio','retry_audio'].includes(kind)&&!edition){toast('Choose an edition first.');return}
  pendingAction={kind,...extra,...(['audio','retry_audio'].includes(kind)?{edition:edition.id}:{})};
  const selected=edition?`${edition.date} · revision ${edition.revision}`:'';
  $('#confirm-title').textContent=({run:'Read new mail?',rebuild:`Retry briefing assembly for ${extra.date}?`,retry_mail:`Retry unfinished reading for ${extra.date}?`,audio:`Generate audio for ${selected}?`,retry_audio:`Retry failed audio for ${selected}?`,events:'Check mail for events?',dive:'Research this question?'})[kind];
  $('#confirm-message').textContent=kind==='rebuild'?'Rebuild from this run’s saved email selection without checking mail or retrieving articles again. Accepted model results are reused; known failed responses may receive another bounded round of attempts. Automatic audio runs after publication if enabled. New model and speech calls use the shared monthly allowance.':kind==='audio'?`Uses the voice mode in Settings: ${bootstrap.audio.narration_mode==='topic_cycle'?'Algenib → Laomedeia → Umbriel by topic (en-US)':bootstrap.audio.voice}. Existing audio with matching narration and settings is reused. New synthesis uses your shared monthly allowance.`:kind==='retry_audio'?'Keeps successful chunks and permits another bounded cycle for known audio rejections. This does not re-record completed audio. Ambiguous charges remain blocked. New generation uses your monthly allowance.':'This starts a background task using the existing processing rules and shared monthly allowance. You can keep reading and listening while it works.';
  $('#confirm-dialog').returnValue='cancel';
  if(kind==='retry_mail')$('#confirm-message').textContent='Retry only unfinished emails in this run’s saved selection, reusing completed reading. This does not scan the mailbox, assemble a briefing or generate audio. New reading/model requests use the shared monthly allowance. Rebuild from saved reading afterward to publish the recovered material.';
  $('#confirm-dialog').showModal();
}
$('#confirm-dialog').addEventListener('close',guard(async()=>{if($('#confirm-dialog').returnValue!=='confirm')return;await api('/api/jobs',pendingAction);toast('Task queued. Progress is available in Activity.');await navigate('activity')}));
document.addEventListener('click',guard(async e=>{
  const nav=e.target.closest('[data-view]');if(nav){await navigate(nav.dataset.view);return}
  const record=e.target.closest('[data-record]');if(record){await openRecord(record.dataset.record);return}
  const link=e.target.closest('a[href^="#article/"]');if(link){e.preventDefault();await openRecord(link.getAttribute('href').split('/')[1]);return}
  const save=e.target.closest('[data-save]');if(save){await api('/api/records/'+save.dataset.save,{action:save.dataset.action});toast(save.dataset.action==='saved'?'Saved to your reading queue.':save.dataset.action==='dismissed'?'Article dismissed.':'Removed from saved queue.');if($('#record-dialog').open)await openRecord(save.dataset.save);if(['library','saved'].includes(view))await loadLibrary();return}
  if(e.target.closest('[data-open-briefing]')){openBriefing();return}
  const tab=e.target.closest('[data-doc]');if(tab){documentTab=tab.dataset.doc;renderToday();$('#view-content').scrollTop=0;$(`[data-doc="${documentTab}"]`).focus();return}
  const job=e.target.closest('[data-job]');if(job){confirmJob(job.dataset.job,job.dataset.run?{run:job.dataset.run,date:job.dataset.date}:{});return}
  const mode=e.target.closest('[data-event-mode]');if(mode){await renderEvents(mode.dataset.eventMode);return}
  const kind=e.target.closest('[data-library-kind]');if(kind){libraryKind=kind.dataset.libraryKind;await renderLibrary();return}
  const part=e.target.closest('[data-part]');if(part){const c=edition.timing?.chunks.find(c=>c.part===Number(part.dataset.part));if(c){audio.currentTime=c.start*(audio.duration/edition.timing.duration);setFollow(true)}}
}));
document.addEventListener('keydown',guard(async e=>{if(e.code==='Space'&&!e.repeat&&!e.target.closest('input,textarea,select,button,dialog,a')&&edition?.audio_url){e.preventDefault();if(audio.paused)await audio.play();else audio.pause()}}));
async function refreshBootstrap(){
  let data;try{data=await api('/api/bootstrap')}catch(error){drawAutomation();throw error}
  const prior=edition?.id;bootstrap=data;drawSidebar(data);
  $('#edition-select').replaceChildren();
  for(const e of data.editions){const option=document.createElement('option');option.value=e.id;option.textContent=`${e.date} · REV ${String(e.revision).padStart(2,'0')}`;$('#edition-select').append(option)}
  if(prior)$('#edition-select').value=prior;
  return data;
}
function clock(){const now=new Date();$('#clock').textContent=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',weekday:'short',month:'short',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}).format(now).toUpperCase()+' / NY'}
async function start(){
  applyPreferences();clock();setInterval(clock,30000);
  const data=await refreshBootstrap();
  if(data.editions.length)await selectEdition(data.editions[0].id);else{$('#edition-title').textContent='Your reading room is ready';$('#edition-status').textContent='NO EDITIONS YET';renderToday()}
  setInterval(guard(async()=>{const previous=bootstrap.editions[0]?.id;const next=await refreshBootstrap();
    if(!edition&&next.editions.length)await selectEdition(next.editions[0].id);
    else if(next.editions[0]?.id&&next.editions[0]?.id!==previous)toast('A new edition is ready. Select it from the edition menu.');
    const updated=next.editions.find(e=>e.id===edition?.id);
    if(updated&&updated.audio_version!==edition.audio_version){if(audio.paused)await selectEdition(edition.id);else toast('A new recording is ready for this edition. Pause to load it.');}
    if(view==='activity')await renderActivity()}),15000);
}
start().catch(error=>{$('#edition-title').textContent='Local library unavailable';$('#connection-state').textContent='○ CONNECTION NEEDS ATTENTION';toast(error.message)});
