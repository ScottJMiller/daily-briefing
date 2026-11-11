const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const read=(key,fallback)=>{try{return JSON.parse(localStorage.getItem(key))??fallback}catch{return fallback}};
const write=(key,value)=>{try{localStorage.setItem(key,JSON.stringify(value))}catch{}};
let players=[],active=null,sequence=false;
const fmt=t=>`${Math.floor(t/60)}:${String(Math.floor(t%60)).padStart(2,'0')}`;
function stop(){sequence=false;for(const a of players){a.pause();a.currentTime=0}active=null;$('#audition-status').textContent='Stopped. Choose a voice to compare.'}
async function start(){
  const response=await fetch('/api/auditions');if(!response.ok)throw Error('The local audition recordings could not be loaded.');
  const data=await response.json();$('#passage').textContent=data.text;
  $('#audition-cost').textContent=data.cost_usd?`FULL-RATE LEDGER ESTIMATE: $${Number(data.cost_usd).toFixed(4)} · GOOGLE FREE ALLOWANCE MAY LOWER THE INVOICE`:'';
  $('#audition-status').textContent=data.status==='complete'?'All six recordings are ready. One voice plays at a time.':'Some recordings are still unavailable. Available voices can be played below.';
  $('#voice-grid').innerHTML=(data.samples||[]).map(s=>{
    const key='chirp-audition:'+s.id,favorite=read(key+':favorite',false);
    return `<article class="voice-card ${favorite?'shortlisted':''}" data-id="${s.id}"><header><div><h2>${esc(s.voice)}</h2><p class="locale">${s.language==='en-US'?'UNITED STATES / en-US':'UNITED KINGDOM / en-GB'}</p></div><button class="favorite" aria-pressed="${favorite}">${favorite?'★ SHORTLISTED':'☆ SHORTLIST'}</button></header>${s.audio_url?`<audio controls preload="metadata" src="${esc(s.audio_url)}" aria-label="${esc(s.voice+' '+s.language)}"></audio><p class="sample-meta">${fmt(s.duration_seconds)} · ${data.characters} CHARACTERS · ${esc(s.id)}</p>`:`<p class="sample-unavailable">${esc(s.error||'Recording unavailable.')}</p>`}<label for="note-${s.id}">LISTENING NOTES</label><textarea id="note-${s.id}" maxlength="4000" placeholder="Pacing, pronunciation, warmth…">${esc(read(key+':note',''))}</textarea></article>`;
  }).join('');
  players=[...document.querySelectorAll('audio')];
  for(const card of document.querySelectorAll('.voice-card')){
    const key='chirp-audition:'+card.dataset.id;
    card.querySelector('.favorite').onclick=()=>{const on=!read(key+':favorite',false);write(key+':favorite',on);card.classList.toggle('shortlisted',on);const b=card.querySelector('.favorite');b.textContent=on?'★ SHORTLISTED':'☆ SHORTLIST';b.setAttribute('aria-pressed',String(on))};
    card.querySelector('textarea').oninput=e=>write(key+':note',e.target.value);
  }
  for(const a of players){
    a.playbackRate=Number($('#audition-speed').value);
    a.addEventListener('play',()=>{
      const prior=active;
      if(prior&&prior!==a&&$('#keep-position').checked&&prior.duration&&a.duration)a.currentTime=prior.currentTime/prior.duration*a.duration;
      for(const other of players)if(other!==a)other.pause();active=a;
      for(const other of players)other.closest('.voice-card').classList.toggle('playing',other===a);
      $('#audition-status').textContent='Playing '+a.getAttribute('aria-label')+(sequence?' · SEQUENTIAL PLAYBACK':'');
    });
    a.addEventListener('pause',()=>a.closest('.voice-card').classList.remove('playing'));
    a.addEventListener('ended',()=>{if(sequence){const next=players[players.indexOf(a)+1];if(next){active=null;next.currentTime=0;next.play().catch(e=>$('#audition-status').textContent=e.message)}else{sequence=false;$('#audition-status').textContent='All six auditions complete.'}}});
    a.addEventListener('error',()=>$('#audition-status').textContent='A sample could not be loaded. Refresh the page to retry playback.');
  }
  $('#play-all').disabled=players.length!==6;
  $('#play-all').onclick=()=>{stop();sequence=true;players[0].play().catch(e=>$('#audition-status').textContent=e.message)};
  $('#stop-all').onclick=stop;
  $('#audition-speed').onchange=()=>{for(const a of players)a.playbackRate=Number($('#audition-speed').value);write('chirp-audition:speed',Number($('#audition-speed').value))};
}
$('#audition-speed').value=String(read('chirp-audition:speed',1));
start().catch(e=>$('#audition-status').textContent=e.message);
