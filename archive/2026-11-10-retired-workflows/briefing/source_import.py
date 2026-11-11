"""Explicit local evidence import; never downloads or summarizes a document."""
import json
import shutil
import subprocess
from pathlib import Path
import uuid

from briefing_access.fetch import Reader
from briefing_access.storage import ROOT,private_dir,relative,sha256,utcnow,write_json,write_private
from briefing_access.urls import clean_url
from briefing_access.outcomes import annotate


def import_source(state,identifier,path,scope='excerpt'):
    if scope not in {'excerpt','full_text'}:raise ValueError('Choose excerpt or full_text.')
    _,article=state.resolve(identifier,('articles',))
    path=Path(path).expanduser()
    if path.suffix.lower() not in {'.txt','.md','.pdf'}:raise ValueError('Supply a UTF-8 TXT/Markdown file or a PDF.')
    if path.stat().st_size>16*1024*1024:raise ValueError('Local source exceeds the 16 MiB import limit.')
    raw=path.read_bytes()
    if len(raw)>16*1024*1024:raise ValueError('Local source exceeds the import limit.')
    aliases=list(dict.fromkeys(article['urls']['original']+[u for k,u in article['urls'].items() if k!='original' and k in {'direct','resolved','canonical'} and u]))
    if not aliases:raise ValueError('This article has no saved source link to associate with supplied evidence.')
    digest=sha256(raw);directory=private_dir(state.directory/'source-imports'/article['id']/digest)
    original=write_private(directory/('source'+path.suffix.lower()),raw)
    if path.suffix.lower()=='.pdf':
        program=shutil.which('pdftotext')
        if not program:raise ValueError('PDF import requires pdftotext (Poppler); alternatively supply extracted UTF-8 text.')
        extracted=directory/'pdf-text.txt'
        def limits():
            import resource
            resource.setrlimit(resource.RLIMIT_FSIZE,(1024*1024,1024*1024))
            resource.setrlimit(resource.RLIMIT_AS,(512*1024*1024,512*1024*1024))
            resource.setrlimit(resource.RLIMIT_CPU,(20,20))
        try:
            with extracted.open('wb') as output_file:
                extracted.chmod(0o600)
                output=subprocess.run([program,'-f','1','-l','200','-enc','UTF-8',str(original),'-'],stdout=output_file,stderr=subprocess.DEVNULL,timeout=20,preexec_fn=limits)
        except subprocess.TimeoutExpired as exc:raise ValueError('PDF extraction exceeded its 20-second limit.') from exc
        if output.returncode:raise ValueError('The PDF could not be extracted; supply authorized text instead (no OCR or password guessing is attempted).')
        text=extracted.read_text(encoding='utf-8')
        # Do not label a truncated PDF as a full read.
        if scope=='full_text':
            info=shutil.which('pdfinfo')
            if not info:raise ValueError('Full-text PDF import also requires pdfinfo to verify the page bound.')
            try:result=subprocess.run([info,str(original)],capture_output=True,timeout=10,preexec_fn=limits)
            except subprocess.TimeoutExpired as exc:raise ValueError('PDF page verification exceeded its time limit.') from exc
            import re
            match=re.search(rb'^Pages:\s+(\d+)',result.stdout,re.M)
            if result.returncode or not match or int(match[1])>200:
                raise ValueError('Full-text PDF import cannot verify at most 200 pages; import an excerpt instead.')
    else:
        try:text=raw.decode('utf-8-sig')
        except UnicodeDecodeError as exc:raise ValueError('Text sources must use UTF-8 encoding.') from exc
    if not text.strip():raise ValueError('No readable text was extracted; scanned PDFs require manually supplied OCR/text.')
    if len(text.encode())>1024*1024:raise ValueError('Extracted text exceeds 1 MiB; supply a shorter excerpt.')
    original_url=aliases[0];direct=article['urls']['canonical'] or article['urls']['resolved'] or article['urls']['direct'] or original_url
    capture=Reader._base(original_url,direct,'original',method='local_file')
    now=utcnow();capture.update(id=str(uuid.uuid5(uuid.UUID(article['id']),'local:'+digest+':'+scope)),
        status='full_text' if scope=='full_text' else 'excerpt_only',transport='local_file',title=article['title'],
        attempted_at=now,retrieved_at=now,word_count=len(text.split()),preview=text[:1600],
        reason='Explicit user-supplied local '+scope+' evidence; no publisher request was made.',
        canonical_url=article['urls']['canonical'],resolved_url=article['urls']['resolved'],
        local_source={'source_path':relative(original),'source_sha256':digest,'scope':scope})
    saved=write_private(directory/'extracted.txt',text)
    capture.update(text_path=relative(saved),text_sha256=sha256(text.encode()))
    capture=annotate(capture);write_json(directory/'access.json',capture)
    messages=set()
    with state.db:
        for url in aliases:
            state.db.execute('INSERT OR REPLACE INTO captures VALUES (?,?)',(clean_url(url),json.dumps(capture)))
        for row in state.db.execute('SELECT id,message_id,payload FROM item_work').fetchall():
            if json.loads(row['payload'])['id']==article['id']:
                state.db.execute("UPDATE item_work SET status='pending',error=NULL WHERE id=?",(row['id'],))
                state.db.execute('DELETE FROM settings WHERE key=?',('retry:item:'+row['id'],))
                messages.add(row['message_id'])
        for message_id in messages:
            state.db.execute("UPDATE mail_work SET status='partial',error=NULL WHERE id=?",(message_id,))
            state.db.execute('DELETE FROM settings WHERE key=?',('retry:mail:'+message_id,))
            row=state.db.execute('SELECT payload FROM records WHERE id=?',(message_id,)).fetchone()
            if row:
                message=json.loads(row[0]);message.update(state='partial',updated_at=now)
                state.db.execute('UPDATE records SET payload=? WHERE id=?',(json.dumps(message),message_id))
    state.dump()
    return {'item_id':article['id'],'scope':scope,'text_words':capture['word_count'],
            'capture_record':relative(directory/'access.json'),'queued_messages':sorted(messages),
            'processing':'Next reading run; import makes no model or network calls.'}
