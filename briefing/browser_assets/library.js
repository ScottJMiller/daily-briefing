'use strict';
const $=id=>document.getElementById(id);
const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
const stamp=value=>value?new Date(value).toLocaleString(): 'Not recorded';
const link=(text,href)=>{const a=node('a',text);try{const u=new URL(href,location.href);if(!['https:','http:','file:'].includes(u.protocol))return node('span',text);a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';}catch{return node('span',text);}return a;};
function notice(text){$('notice').textContent=text;$('notice').hidden=false;}
function view(name){for(const key of ['library','runs','sql'])$('view-'+key).hidden=key!==name;for(const b of document.querySelectorAll('nav button')){if(b.dataset.view===name)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');}}
for(const b of document.querySelectorAll('nav button'))b.onclick=()=>{location.hash=b.dataset.view;view(b.dataset.view);};
window.addEventListener('hashchange',()=>view(['library','runs','sql'].includes(location.hash.slice(1))?location.hash.slice(1):'library'));
view(['library','runs','sql'].includes(location.hash.slice(1))?location.hash.slice(1):'library');
$('refresh').onclick=()=>location.reload();
function theme(){const dark=document.documentElement.dataset.theme==='dark';$('theme').textContent=dark?'Light mode':'Dark mode';}
$('theme').onclick=()=>{document.documentElement.dataset.theme=document.documentElement.dataset.theme==='dark'?'light':'dark';try{localStorage.setItem('source-library-theme',document.documentElement.dataset.theme);}catch{}theme();};theme();

// The engine source is embedded in a local script; no fetch(), CDN or server.
const workerCode=`${window.SQL_ENGINE || ''}
let database;
self.onmessage=async event=>{
 const {id,op,bytes,sql,params}=event.data;
 try{
  if(op==='init'){
   const SQL=await initSqlJs();database=new SQL.Database(bytes);database.run('PRAGMA query_only=ON');
   self.postMessage({id,ready:true});return;
  }
  const clean=sql.trim().replace(/;+\\s*$/,'');
  if(!/^(SELECT|WITH)\\b/i.test(clean))throw Error('Use one SELECT or WITH query. The snapshot is read-only.');
  const statement=database.prepare('SELECT * FROM ('+clean+') LIMIT 1001');
  try{
   if(params)statement.bind(params);
   const columns=statement.getColumnNames(),values=[];
   while(values.length<=1000 && statement.step())values.push(statement.get());
   const truncated=values.length>1000;if(truncated)values.pop();
   self.postMessage({id,columns,values,truncated});
  }finally{statement.free();}
 }catch(error){self.postMessage({id,error:error.message});}
};`;
let worker,ready,nextId=0,pending=new Map();
function request(op,sql,params,bytes){return new Promise((resolve,reject)=>{
 const id=++nextId;const timer=setTimeout(()=>resetWorker('Query exceeded 10 seconds. Try a narrower query.'),10000);
 pending.set(id,{resolve,reject,timer});worker.postMessage({id,op,sql,params,bytes},bytes?[bytes.buffer]:[]);
});}
function resetWorker(reason){if(worker)worker.terminate();worker=null;for(const p of pending.values()){clearTimeout(p.timer);p.reject(Error(reason));}pending.clear();ready=null;}
function database(){
 if(ready)return ready;
 ready=(async()=>{
  if(!window.LIBRARY_SNAPSHOT)throw Error('No library snapshot yet. Run .venv/bin/briefing browser export, then refresh this page.');
  const url=URL.createObjectURL(new Blob([workerCode],{type:'text/javascript'}));worker=new Worker(url);URL.revokeObjectURL(url);
  worker.onmessage=event=>{const p=pending.get(event.data.id);if(!p)return;clearTimeout(p.timer);pending.delete(event.data.id);event.data.error?p.reject(Error(event.data.error)):p.resolve(event.data);};
  worker.onerror=event=>resetWorker(event.message||'SQLite worker could not start.');
  const bytes=Uint8Array.from(atob(window.LIBRARY_SNAPSHOT.database),c=>c.charCodeAt(0));
  await request('init',null,null,bytes);
 })();return ready;
}
async function query(sql,params=[]){await database();const r=await request('query',sql,params);return {...r,rows:r.values.map(row=>Object.fromEntries(r.columns.map((c,i)=>[c,row[i]])))};}

let page=0,total=0,searchSerial=0;const pageSize=30;
function filters(){
 const clauses=[],params=[];
 for(const word of $('search').value.trim().split(/\s+/).filter(Boolean)){
  clauses.push("(s.title LIKE ? ESCAPE '\\' OR s.body LIKE ? ESCAPE '\\')");
  const pattern='%'+word.replace(/[\\%_]/g,'\\$&')+'%';params.push(pattern,pattern);
 }
 if($('collection').value){clauses.push($('collection').value==='bbg'?"s.provider='ByteByteGo'":"COALESCE(s.provider,'')<>'ByteByteGo'");}
 if($('scope').value){clauses.push('s.scope=?');params.push($('scope').value);}
 if($('newsletter').value){clauses.push('EXISTS (SELECT 1 FROM appearances a WHERE a.document_id=s.document_id AND a.newsletter=?)');params.push($('newsletter').value);}
 return {where:clauses.length?' WHERE '+clauses.join(' AND '):'',params};
}
async function search(){
 const serial=++searchSerial;const {where,params}=filters();
 try{
  const count=await query('SELECT count(*) AS total FROM sources s'+where,params);
  const result=await query('SELECT s.id,s.document_id,s.title,s.provider,s.scope,s.published_date,s.captured_at,substr(s.body,1,180) AS excerpt FROM sources s'+where+' ORDER BY s.published_date DESC,s.captured_at DESC,s.title LIMIT ? OFFSET ?',[...params,pageSize,page*pageSize]);
  if(serial!==searchSerial)return;total=count.rows[0].total;$('result-count').textContent=total.toLocaleString()+' sources · latest versions';$('source-list').replaceChildren();
  for(const source of result.rows){const b=node('button',undefined,'source-card');b.dataset.id=source.id;b.append(node('strong',source.title),node('small',[source.provider,source.published_date,source.scope].filter(Boolean).join(' · ')),node('div',source.excerpt,'excerpt'));b.onclick=()=>openSource(source.id);$('source-list').append(b);}
  if(!result.rows.length)$('source-list').append(node('p','No matching sources. Try fewer search words.'));
  $('previous').disabled=page===0;$('next').disabled=(page+1)*pageSize>=total;$('page-number').textContent=total?`${page+1} / ${Math.ceil(total/pageSize)}`:'0 / 0';
 }catch(error){notice(error.message);}
}
let debounce;for(const id of ['search','collection','scope','newsletter'])$(id).addEventListener(id==='search'?'input':'change',()=>{clearTimeout(debounce);debounce=setTimeout(()=>{page=0;search();},id==='search'?250:0);});
$('previous').onclick=()=>{page--;search();};$('next').onclick=()=>{page++;search();};
function details(title){const d=node('details'),s=node('summary',title);d.append(s);return d;}
async function openSource(id){
 try{
  const result=await query('SELECT * FROM versions WHERE id=? OR document_id=? ORDER BY captured_at DESC LIMIT 1',[id,id]);if(!result.rows.length)return;
  const s=result.rows[0],m=JSON.parse(s.metadata_json),reader=$('reader');location.hash='library';view('library');reader.replaceChildren();
  reader.append(node('p',[s.provider,s.kind].filter(Boolean).join(' · '),'eyebrow'),node('h2',s.title));
  const meta=node('div',undefined,'metadata');meta.append(node('p',`Published: ${s.published_date||'unknown'} · Captured: ${stamp(s.captured_at)}`),node('p',`Scope: ${s.scope||'unknown'} · ${Number(s.word_count||0).toLocaleString()} words · Status: ${s.status||'not recorded'}`));
  if(m.authors?.length)meta.append(node('p','Author: '+(Array.isArray(m.authors)?m.authors.join(', '):m.authors)));
  meta.append(node('p','Document: '+s.document_id),node('p','Version: '+s.id));reader.append(meta);
  const links=node('div',undefined,'file-links');
  for(const u of m.urls||[]) {const url=typeof u==='string'?u:u.url;if(url)links.append(link('Original source',url));}
  for(const l of m.local_links||[])links.append(link(l.label,l.href));reader.append(links);
  if(m.access_reason)reader.append(node('p',m.access_reason,'muted'));
  // Exact text, never inserted as HTML or rendered as executable Markdown.
  reader.append(node('div',s.body,'source-body'));
  if(m.assets?.length){const d=details('Captured diagrams & images ('+m.assets.length+')');for(const asset of m.assets){if(!asset.href)continue;const figure=node('figure'),img=node('img');img.src=asset.href;img.alt=asset.label||'Captured source image';img.loading='lazy';figure.append(img,node('figcaption',asset.label||''));d.append(figure);}reader.append(d);}
  if(m.references?.length){const d=details('References ('+m.references.length+')'),ul=node('ul');for(const ref of m.references){const li=node('li');li.append(link(ref.label||ref.url,ref.url));ul.append(li);}d.append(ul);reader.append(d);}
  const appearances=await query('SELECT date,newsletter,metadata_json FROM appearances WHERE document_id=? ORDER BY date DESC',[s.document_id]);
  const provenance=details('Newsletter appearances ('+appearances.rows.length+')');
  for(const a of appearances.rows){const p=node('p',`${a.date||'Undated'} · ${a.newsletter||'Archive import'}`),raw=JSON.parse(a.metadata_json);if(raw.email_key)p.append(node('span',' · '+raw.email_key));provenance.append(p);}reader.append(provenance);
  const versions=await query('SELECT id,captured_at,scope,word_count FROM versions WHERE document_id=? ORDER BY captured_at DESC',[s.document_id]);
  const history=details('Capture versions ('+versions.rows.length+')');for(const v of versions.rows){const b=node('button',`${stamp(v.captured_at)} · ${v.scope} · ${v.word_count} words`, 'id-link');b.dataset.versionId=v.id;b.onclick=()=>openSource(v.id);const p=node('p');p.append(b);history.append(p);}reader.append(history);
  const relations=await query('SELECT relation,target FROM relations WHERE source_id=?',[s.document_id]);
  if(relations.rows.length){const d=details('Relationships ('+relations.rows.length+')');for(const r of relations.rows){const p=node('p',r.relation+' → ');if(/^https?:/.test(r.target))p.append(link(r.target,r.target));else{const b=node('button',r.target,'id-link');b.onclick=()=>openSource(r.target);p.append(b);}d.append(p);}reader.append(d);}
  const notes=await query('SELECT created_at,text FROM notes WHERE document_id=? ORDER BY created_at',[s.document_id]);
  if(notes.rows.length){const d=details('Personal notes');for(const n of notes.rows)d.append(node('p',stamp(n.created_at)),node('div',n.text,'source-body'));reader.append(d);}
  for(const b of document.querySelectorAll('.source-card'))b.setAttribute('aria-current',String(b.dataset.id===s.id));reader.scrollTop=0;
 }catch(error){notice(error.message);}
}

const audioElements=new Set();
function audioControls(audio,name){
 const panel=node('div',undefined,'audio-controls');panel.setAttribute('role','group');panel.setAttribute('aria-label','Audio controls for '+name);
 const row=node('div',undefined,'audio-buttons'),play=node('button','▶'),mute=node('button','◖))');
 play.type=mute.type='button';
 const clock=node('span',undefined,'audio-clock');
 const seek=node('input');seek.type='range';seek.min=0;seek.max=Number.isFinite(audio.duration)?audio.duration:0;seek.step=0.1;seek.value=0;seek.className='audio-seek';seek.setAttribute('aria-label','Seek in '+name);
 const volume=node('input');volume.type='range';volume.min=0;volume.max=1;volume.step=0.01;volume.value=audio.volume;volume.className='audio-volume';volume.setAttribute('aria-label','Volume for '+name);
 const status=node('span',undefined,'audio-control-status');status.setAttribute('role','status');
 const time=seconds=>{seconds=Math.max(0,Math.floor(seconds||0));const hours=Math.floor(seconds/3600),minutes=Math.floor(seconds%3600/60),rest=String(seconds%60).padStart(2,'0');return hours?`${hours}:${String(minutes).padStart(2,'0')}:${rest}`:`${minutes}:${rest}`;};
 const fill=range=>range.style.setProperty('--fill',(Number(range.max)?100*Number(range.value)/Number(range.max):0)+'%');
 function sync(){
  const playing=!audio.paused&&!audio.ended;play.textContent=playing?'❚❚':'▶';play.setAttribute('aria-label',(playing?'Pause ':'Play ')+name);
  seek.max=Number.isFinite(audio.duration)?audio.duration:0;seek.value=audio.currentTime;fill(seek);
  clock.textContent=time(audio.currentTime)+' / '+time(audio.duration);seek.setAttribute('aria-valuetext',clock.textContent);
  const silent=audio.muted||audio.volume===0;mute.textContent=silent?'◖×':'◖))';mute.setAttribute('aria-label',(silent?'Unmute ':'Mute ')+name);mute.setAttribute('aria-pressed',String(silent));
  volume.value=audio.muted?0:audio.volume;fill(volume);
 }
 play.onclick=()=>{if(!audio.paused)audio.pause();else audio.play().catch(error=>{status.textContent='Playback failed: '+error.message;});};
 seek.oninput=()=>{audio.currentTime=Number(seek.value);fill(seek);sync();};
 volume.oninput=()=>{audio.volume=Number(volume.value);audio.muted=false;sync();};
 mute.onclick=()=>{if(audio.volume===0){audio.volume=1;audio.muted=false;}else audio.muted=!audio.muted;sync();};
 for(const event of ['play','pause','ended','timeupdate','durationchange','volumechange'])audio.addEventListener(event,sync);
 row.append(play,clock,node('span','VOL','audio-volume-label'),mute,volume);panel.append(row,seek,status);
 audio.controls=false;audio.hidden=true;sync();return panel;
}
function audioSection(pack,open=false){
 const section=details('NotebookLM Audio Overview');section.classList.add('audio-overview');
 const body=node('div');section.append(body);let started=false;
 async function load(){
  if(started)return;started=true;
  const message=node('p','Checking local audio files…','muted');body.append(message);
  const date=pack.date.replaceAll('-','').slice(2),found=new Set();let count=0;
  async function add(name,href){
   if(found.has(name))return true;found.add(name);
   let url;try{url=new URL(href);if(url.protocol!=='file:')return false;}catch{return false;}
   const audio=document.createElement('audio');audio.controls=true;audio.preload='metadata';audio.setAttribute('aria-label',name);
   // Media metadata can be read from a local file even though fetch(file://) is restricted.
   const exists=await new Promise(resolve=>{const timer=setTimeout(()=>resolve(false),8000);audio.onloadedmetadata=()=>{clearTimeout(timer);resolve(true);};audio.onerror=()=>{clearTimeout(timer);resolve(false);};audio.src=url.href;});
   if(!exists){audio.removeAttribute('src');audio.load();return false;}
   count++;const track=node('div',undefined,'audio-track');track.append(node('p',name),audio,audioControls(audio,name));
   const speed=node('select');speed.setAttribute('aria-label','Playback speed for '+name);
   for(const rate of [0.75,1,1.25,1.5,1.75,2]){const option=node('option',rate+'×');option.value=rate;option.selected=rate===1;speed.append(option);}
   speed.onchange=()=>{audio.playbackRate=Number(speed.value);};const controls=node('div',undefined,'file-links');controls.append(speed,link('Open audio file',url.href));track.append(controls);body.insertBefore(track,message);
   audioElements.add(audio);audio.addEventListener('play',()=>{for(const other of audioElements)if(other!==audio)other.pause();});
   audio.addEventListener('error',()=>{message.textContent='An audio file could not be played. Check that it finished copying, then refresh.';});
   return true;
  }
  for(const file of pack.audio||[])await add(file.name,file.href);
  if(pack.directory_href){
   await add('briefing_'+date+'.m4a',new URL('briefing_'+date+'.m4a',pack.directory_href).href);
   for(let part=1;part<=99;part++){
    const name='briefing-'+String(part).padStart(2,'0')+'_'+date+'.m4a';
    if(!await add(name,new URL(name,pack.directory_href).href))break;
   }
  }
  message.textContent=count?count+' audio file'+(count===1?'':'s')+' · added by you · use Refresh after copying new files.':
   'No audio files found. Add briefing_'+date+'.m4a or briefing-01_'+date+'.m4a, briefing-02_'+date+'.m4a, etc., then refresh.';
 }
 section.addEventListener('toggle',()=>{if(section.open)load();});
 if(open){section.open=true;load();}
 return section;
}

function renderStatus(){
 const s=window.RUN_STATUS;if(!s){$('status-badge').textContent='Unavailable';$('status-detail').textContent='Export the browser snapshot to load run status.';return;}
 const stale=s.status==='running'&&Date.now()-Date.parse(s.progress?.updated_at||s.updated_at)>15*60*1000;
 const status=stale?'unconfirmed':s.status==='failed'?'error':s.status;$('status-badge').textContent=status;$('status-badge').dataset.status=status;$('status-detail').textContent=stale?'Last saved as running; no progress update for 15 minutes. Check the timer or re-export status.':s.detail;$('snapshot-time').textContent='Status saved '+stamp(s.updated_at);
 const processing=$('processing');processing.replaceChildren();const card=node('div',undefined,'card');card.append(node('h3',status[0].toUpperCase()+status.slice(1)),node('p',s.detail));
 const p=s.progress;if(p){card.append(node('p',`Latest activity: ${p.date} · ${p.phase}`));if(p.total!==undefined)card.append(node('p',`${p.completed||0} / ${p.total} linked sources · ${p.selected_messages||0} messages`));card.append(node('p','Activity saved '+stamp(p.updated_at),'muted'));}
 const a=s.automation||{};if(a.next_check)card.append(node('p','Next mail check: '+stamp(a.next_check)));if(a.reason)card.append(node('p',a.reason));
 for(const check of a.checks||[])card.append(node('p',`${check.slot}: ${(check.present_expected||[]).join(', ')||'no expected senders'} · ${check.pending_messages} pending messages · ${check.ready?'ready':'not ready'}`));
 card.append(node('p','Scheduled checks: 10:30, 11:30, 12:30 · '+s.timezone,'muted'));if(s.latest_check?.report_href)card.append(link('Latest scheduled-check report',s.latest_check.report_href));processing.append(card);
 for(const [i,pack] of (s.packs||[]).entries()){const c=node('div',undefined,'card');c.append(node('h3',pack.date+' · revision '+pack.revision),node('p',`${pack.documents??'?'} documents · ${pack.events??0} events`));const files=node('div',undefined,'file-links');for(const f of pack.files)files.append(link(f.label,f.href));c.append(files);if(pack.directory_href||pack.audio?.length)c.append(audioSection(pack,i===0));if(pack.error)c.append(node('p',pack.error,'errors'));if(pack.warnings?.length){const d=details('Warnings ('+pack.warnings.length+')');d.append(node('pre',JSON.stringify(pack.warnings,null,2),'errors'));c.append(d);}$('packs').append(c);}
 if(!s.packs?.length)$('packs').append(node('p','No source packs have been published.'));
 for(const run of s.runs||[]){const c=node('div',undefined,'card');c.append(node('h3',run.date+' · '+run.status),node('p',stamp(run.started_at)),node('p',`${run.selected_messages} messages · ${run.captured_sources??'—'} captured sources`),node('p',run.run_id,'muted'));if(run.report)c.append(link('Full run report',run.report));if(run.errors?.length){const d=details('Issues ('+run.errors.length+')');d.append(node('pre',JSON.stringify(run.errors,null,2),'errors'));c.append(d);}$('runs').append(c);}
}

const examples={
 overview:"SELECT provider, scope, COUNT(*) AS documents\nFROM sources\nGROUP BY provider, scope\nORDER BY documents DESC;",
 text:"SELECT document_id, title, provider, scope,\n       substr(body, 1, 250) AS opening\nFROM sources\nWHERE body LIKE '%replication%'\nORDER BY published_date DESC;",
 newsletter:"SELECT s.document_id, s.title, a.newsletter, a.date\nFROM sources s\nJOIN appearances a ON a.document_id = s.document_id\nWHERE a.newsletter IS NOT NULL\nORDER BY a.date DESC\nLIMIT 100;",
 versions:"SELECT d.id AS document_id, d.title, COUNT(*) AS captures\nFROM documents d JOIN versions v ON v.document_id = d.id\nGROUP BY d.id\nHAVING COUNT(*) > 1\nORDER BY captures DESC;",
 relations:"SELECT d.title, r.source_id AS document_id, r.relation, r.target\nFROM relations r JOIN documents d ON d.id = r.source_id\nWHERE r.relation IN ('cites', 'cites_source')\nLIMIT 100;",
 schema:"SELECT type, name, sql\nFROM sqlite_master\nWHERE type IN ('table', 'view')\nORDER BY name;"
};
let lastResult;
$('examples').onchange=()=>{$('query').value=examples[$('examples').value];};$('examples').onchange();
async function execute(){
 $('execute').disabled=true;$('cancel').disabled=false;$('csv').disabled=true;$('sql-message').textContent='Running…';const started=performance.now();
 try{
  const result=await query($('query').value);lastResult=result;const table=node('table'),head=node('thead'),tr=node('tr');for(const c of result.columns)tr.append(node('th',c));head.append(tr);table.append(head);const body=node('tbody');
  for(const row of result.values){const tr=node('tr');row.forEach((value,i)=>{const td=node('td');const col=result.columns[i];if(typeof value==='string'&&/^(id|document_id|version_id|latest_version_id)$/.test(col)&&/^[a-f0-9-]{36}$/.test(value)){const b=node('button',value,'id-link');b.onclick=()=>openSource(value);td.append(b);}else td.textContent=value===null?'NULL':String(value);tr.append(td);});body.append(tr);}table.append(body);$('sql-results').replaceChildren(table);
  $('sql-message').textContent=`${result.values.length} rows · ${Math.round(performance.now()-started)} ms${result.truncated?' · Results limited to 1,000 rows. Refine the query to see more.':''}`;$('csv').disabled=!result.values.length;
 }catch(error){$('sql-message').textContent=error.message;$('sql-results').replaceChildren();lastResult=null;}
 finally{$('execute').disabled=false;$('cancel').disabled=true;}
}
$('execute').onclick=execute;$('cancel').onclick=()=>resetWorker('Query cancelled.');$('query').onkeydown=event=>{if((event.ctrlKey||event.metaKey)&&event.key==='Enter'){event.preventDefault();if(!$('execute').disabled)execute();}};
$('csv').onclick=()=>{if(!lastResult)return;const cell=value=>'"'+String(value??'').replace(/"/g,'""')+'"';const csv=[lastResult.columns,...lastResult.values].map(row=>row.map(cell).join(',')).join('\r\n');const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));const a=node('a');a.href=url;a.download='source-library-query.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};

(async()=>{
 renderStatus();
 try{
  await database();const snapshot=window.LIBRARY_SNAPSHOT;
  $('library-time').textContent='Library saved '+stamp(snapshot.updated_at);$('library-counts').textContent=`${snapshot.counts.documents.toLocaleString()} documents · ${snapshot.counts.versions.toLocaleString()} captures · ${snapshot.counts.appearances.toLocaleString()} appearances`;
  for(const field of ['scope','newsletter']){const sql=field==='scope'?'SELECT DISTINCT scope AS value FROM sources WHERE scope IS NOT NULL ORDER BY scope':'SELECT DISTINCT newsletter AS value FROM appearances WHERE newsletter IS NOT NULL ORDER BY newsletter';const r=await query(sql);for(const row of r.rows){const o=node('option',row.value);o.value=row.value;$(field).append(o);}}
  await search();
 }catch(error){$('result-count').textContent='Snapshot unavailable';notice(error.message);}
})();
