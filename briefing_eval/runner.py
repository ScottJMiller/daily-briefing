"""Sequential, resumable, identical-input model evaluation."""
import json
from pathlib import Path
import threading
import time
import uuid
from functools import lru_cache

from briefing_access.storage import ROOT, read_json, write_json, write_private, sha256, file_sha256, utcnow
from .baseline import EVAL, verify, chunks
from .contract import SYSTEM, SCHEMA, validate_result, privacy_flags
from . import providers
from .store import Store

def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))

@lru_cache(maxsize=2)
def tokenizer(path, digest):
    from tokenizers import Tokenizer
    if file_sha256(ROOT / path) != digest:
        raise ValueError('Pinned local tokenizer changed.')
    return Tokenizer.from_file(str(ROOT / path))

def input_size(text, config=None):
    if config and config.get('tokenizer'):
        spec=config['tokenizer']
        encoder=tokenizer(spec['path'],spec['sha256'])
        # Include a conservative schema count even though Ollama constrains it as grammar,
        # plus 256 tokens for chat-template/control tokens. Compare actual prompt usage too.
        return len(encoder.encode(SYSTEM+'\n'+text+'\n'+encode(SCHEMA)).ids)+256
    # Safe offline fallback, also used by dependency-free contract tests.
    return len((SYSTEM + text + encode(SCHEMA)).encode()) + 256

def stages(packet, config, context_tokens=16384):
    """All models receive the same lossless bounded source pieces."""
    maximum = context_tokens - config['max_output_tokens'] - 512
    text = encode(packet)
    if input_size(text,config) <= maximum:
        return [packet]
    shell = {**packet, 'documents': [], 'stage':'source_part', 'part':1, 'parts':1}
    allowance = maximum - input_size(encode(shell),config) - 1200
    if allowance < 1000:
        raise ValueError('Instructions/schema leave insufficient source context.')
    pieces = []
    for document in packet['documents']:
        # UTF-8 can use four bytes per character. Split by encoded byte count without loss.
        pending = document['text']
        while pending:
            stop = min(len(pending), allowance)
            while len(pending[:stop].encode()) > allowance:
                stop = max(1, stop * 9 // 10)
            part, pending = pending[:stop], pending[stop:]
            candidate={**shell, 'documents':[{**document, 'text':part}]}
            while input_size(encode(candidate),config)>maximum:
                pending=part[len(part)//2:]+pending
                part=part[:len(part)//2]
                candidate['documents'][0]['text']=part
            pieces.append(candidate)
    for n, piece in enumerate(pieces):
        piece.update(part=n+1, parts=len(pieces))
        if input_size(encode(piece),config) > maximum:
            raise ValueError('Context bound exceeded; no silent truncation permitted.')
    return pieces

def memory_sample():
    values = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key, _, value = line.partition(':')
        if key in {'MemAvailable', 'SwapTotal', 'SwapFree'}:
            values[key] = int(value.strip().split()[0])
    return {'available_kib':values['MemAvailable'], 'swap_used_kib':values['SwapTotal']-values['SwapFree']}

def run(baseline, engine, run_id=None, selection='pilot'):
    manifest = verify(baseline)
    config = read_json(baseline / 'run-config.json')
    profile = read_json(ROOT / config['local_profile'])
    selected = manifest['pilot_items'] if selection == 'pilot' else [p['item_id'] for p in manifest['packets'] if p['editorial_action'] != 'omit']
    packets = {p['item_id']:p for p in manifest['packets']}
    run_id = run_id or utcnow().replace(':','').replace('.','-') + '-' + engine + '-' + selection
    directory = EVAL / 'runs' / run_id
    store = Store(EVAL / 'state.sqlite')
    preflight = providers.preflight(config, profile)
    if engine == 'local' and not preflight['local_identity_verified']:
        raise ValueError('Local preflight failed: ' + preflight.get('local_error', 'identity mismatch'))
    if engine == 'luna' and not preflight['api_key_present']:
        raise ValueError('Luna requires OPENAI_API_KEY; local and reference results remain available.')
    if engine == 'reference' and not preflight.get('codex_chatgpt_login'):
        raise ValueError('Included ChatGPT Codex login unavailable; no paid fallback.')
    metadata = {'run_id':run_id, 'engine':engine, 'selection':selection,
                'baseline_version':manifest['baseline_version'], 'baseline_manifest_sha256':file_sha256(baseline/'manifest.json'),
                'config_sha256':file_sha256(baseline/'run-config.json'), 'preflight':preflight,
                'prompt_sha256':sha256(SYSTEM.encode()), 'started_at':utcnow(),
                'runner_sha256':file_sha256(Path(__file__)), 'provider_sha256':file_sha256(Path(providers.__file__)),
                'pid':__import__('os').getpid(),
                'selected_item_ids':selected, 'automatic_validation_is_factual_review':False}
    if (directory / 'run.json').exists():
        previous = read_json(directory/'run.json')
        for key in ('engine','selection','baseline_manifest_sha256','prompt_sha256','runner_sha256','provider_sha256'):
            if previous[key] != metadata[key]:
                raise ValueError('Cannot resume after changing engine, inputs, prompt or runner.')
        metadata['started_at'] = previous['started_at']
    write_json(directory/'run.json', metadata)
    store.seed(run_id, [(i, packets[i]['sha256']) for i in selected])
    samples, stopped = [], threading.Event()
    def monitor():
        while not stopped.is_set():
            samples.append(memory_sample())
            stopped.wait(1)
    watcher = threading.Thread(target=monitor, daemon=True)
    watcher.start()
    print('RUN '+run_id, flush=True)
    started = time.monotonic()
    try:
        for number, item_id in enumerate(selected):
            packet = read_json(baseline / packets[item_id]['path'])
            if privacy_flags(encode(packet)):
                raise ValueError('Packet failed privacy check.')
            if not store.begin(run_id,item_id,config['maximum_attempts']):
                continue
            row = next(r for r in store.rows(run_id) if r['item'] == item_id)
            attempt = directory / 'items' / item_id / ('attempt-'+str(row['attempts']))
            print(f'START {number+1}/{len(selected)} {item_id} {packet["title"]}', flush=True)
            calls = []
            try:
                def invoke(request, stage):
                    text = encode(request)
                    if privacy_flags(text):
                        raise ValueError('Request privacy check failed.')
                    # Same strict input bound for every provider, including reducers.
                    if input_size(text,config) + config['max_output_tokens'] + 512 > profile['context_tokens']:
                        raise ValueError('Context bound exceeded; split/reduce is required.')
                    call_dir = attempt / stage
                    write_json(call_dir/'input.json', request)
                    print('  CALL '+stage, flush=True)
                    if engine == 'local':
                        answer, metrics = providers.local(text, config, profile)
                    elif engine == 'luna':
                        answer, metrics = providers.cloud(text, config, store)
                    else:
                        answer, metrics = providers.reference(text, config, call_dir/'cli')
                    write_private(call_dir/'answer.txt',answer)
                    write_json(call_dir/'metrics.json',metrics)
                    calls.append(metrics)
                    if engine=='local':
                        raw=metrics['raw']
                        if raw.get('done_reason')=='length' or not raw.get('done'):
                            raise ValueError('Local output did not finish within the limit; raw response retained.')
                        if raw.get('prompt_eval_count',0)>input_size(text,config):
                            raise ValueError('Actual local prompt exceeds tokenizer safety bound; exclude and inspect template.')
                    value = json.loads(answer)
                    validate_result(packet,value)
                    return value
                parts = stages(packet,config,profile['context_tokens'])
                values = [invoke(part,'source-'+str(index+1)) for index,part in enumerate(parts)]
                reduction = 0
                while len(values) > 1:
                    reduction += 1
                    next_values = []
                    # Bounded pairwise reduction cannot silently omit source parts.
                    for offset in range(0,len(values),2):
                        group = values[offset:offset+2]
                        if len(group)==1:
                            next_values.append(group[0])
                            continue
                        request = {k:v for k,v in packet.items() if k!='documents'}
                        request.update(stage='combine_source_notes', source_notes=group,
                            instruction='Combine all supplied source-part notes into one grounded item. Preserve conditions and conflicts, remove repetition, keep original evidence IDs. These are intermediate notes, not new source evidence.')
                        next_values.append(invoke(request,f'reduce-{reduction}-{offset//2+1}'))
                    values = next_values
                result = {'item_id':item_id, 'input_sha256':packets[item_id]['sha256'], 'record':values[0],
                          'calls':len(calls), 'elapsed_seconds':sum(m['elapsed_seconds'] for m in calls),
                          'input_tokens':sum(m.get('input_tokens') or 0 for m in calls),
                          'output_tokens':sum(m.get('output_tokens') or 0 for m in calls),
                          'reading_state':'completed_capture' if packet['reading_scope']=='full_text' else 'partial_or_unread',
                          'human_review':'pending', 'all_source_parts_processed':True,
                          'cost_usd':str(sum(__import__('decimal').Decimal(m['cost_usd']) for m in calls)) if engine=='luna' else None}
                write_json(attempt/'result.json',result)
                store.finish(run_id,item_id,result)
                print('DONE '+item_id+' '+str(round(result['elapsed_seconds'],1))+'s',flush=True)
            except Exception as error:
                # API adapters deliberately return redacted errors; never persist request headers.
                message = type(error).__name__+': '+str(error)
                write_json(attempt/'failure.json',{'error':message,'completed_calls':len(calls)})
                store.fail(run_id,item_id,message)
                print('FAILED '+item_id+' '+message,flush=True)
                if engine == 'reference':
                    # Quota/login failures must not consume repeated subscription calls.
                    break
    finally:
        stopped.set()
        watcher.join(timeout=2)
        rows = store.rows(run_id)
        summary = {'run_id':run_id,'engine':engine,'finished_at':utcnow(),
                   'wall_seconds_this_invocation':round(time.monotonic()-started,3),
                   'selected':len(selected),'done':sum(r['status']=='done' for r in rows),
                   'failed':sum(r['status']=='failed' for r in rows),
                   'status':'generated_awaiting_review' if all(r['status']=='done' for r in rows) else 'partial',
                   'human_acceptance':'pending','tasks':[{k:v for k,v in r.items() if k!='result'} for r in rows],
                   'memory':{'min_system_available_kib':min(s['available_kib'] for s in samples),
                             'max_system_swap_used_kib':max(s['swap_used_kib'] for s in samples)} if samples else None}
        write_json(directory/'summary.json',summary)
        render(directory,store,run_id,baseline)
        if engine=='local':
            try:providers.local_api(profile['endpoint'],'generate',{'model':profile['model'],'keep_alive':0},timeout=30)
            except Exception:pass
    print('RESULTS '+str(directory),flush=True)
    return directory

def render(directory, store, run_id, baseline):
    refs = {r['item_id']:r for r in read_json(baseline/'private-reference.json')['annotations']}
    lines = ['# Pilot reading notes','', 'Generated candidates awaiting factual and usefulness review. Automatic schema checks do not establish accuracy.','']
    scores = []
    for row in store.rows(run_id):
        packet = read_json(baseline/'packets'/ (row['item']+'.json'))
        lines += ['## '+packet['title'],'', f"Item: `{row['item']}` · {packet['newsletter']} · scope `{packet['reading_scope']}`",'']
        if row['status']!='done':
            lines += ['**'+row['status']+'**: '+(row['error'] or 'not yet processed'),'']
            continue
        result=json.loads(row['result'])
        record=result['record']
        lines += [record['takeaway'],'']
        for key,label in [('findings','Findings'),('practical_value','Practical value'),('limitations','Limitations')]:
            if record[key]:
                lines += ['**'+label+'**','']
                lines += ['- '+c['text']+' ('+', '.join(c['evidence_ids'])+')' for c in record[key]]
                lines.append('')
        if record['event']:
            lines += ['Event details: `'+json.dumps(record['event'],ensure_ascii=False)+'`','']
        reference=refs[row['item']]
        for url in reference['canonical_urls']:
            lines += ['[Saved source](<'+url+'>)','']
        for url in reference['pdf_urls']:
            lines += ['[Paper PDF — linked, not read](<'+url+'>)','']
        for document in packet['documents']:
            if document['scope']=='abstract':
                lines += ['**Captured abstract**','',document['text'],'']
        scores.append({'item_id':row['item'],'grounding':None,'substance':None,'practical_value':None,
                       'classification_selection':None,'readability_listening':None,'structural_errors':[],
                       'review_minutes':None,'reviewer':None,'review_notes':''})
    write_private(directory/'review.md','\n'.join(lines)+'\n')
    # Preserve user-entered scores on regeneration/resume.
    if not (directory/'scores.json').exists():
        write_json(directory/'scores.json',{'status':'awaiting_human_review','items':scores})
