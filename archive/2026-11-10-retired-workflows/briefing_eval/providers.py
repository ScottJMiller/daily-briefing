"""Bounded inference adapters. No paid fallback or hidden article retrieval."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import urllib.request
from decimal import Decimal

from briefing_access.storage import ROOT, file_sha256, write_private, write_json, utcnow
from .contract import SYSTEM, SCHEMA

def local_api(endpoint, path, payload=None, timeout=900):
    request = urllib.request.Request(endpoint + '/api/' + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={'Content-Type':'application/json'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:
        return json.load(response)

def api_key():
    if os.environ.get('OPENAI_API_KEY'):
        return os.environ['OPENAI_API_KEY']
    path = ROOT / '.env'
    if path.exists():
        for line in path.read_text().splitlines():
            key, separator, value = line.strip().partition('=')
            if separator and key.removeprefix('export ').strip() == 'OPENAI_API_KEY':
                return value.strip().strip('\"\'')
    return None

def preflight(config, local_profile):
    result = {'checked_at': utcnow(), 'api_key_present': bool(api_key()), 'codex_executable': shutil.which('codex'),
              'local_profile': local_profile, 'paid_calls': 0}
    if shutil.which('codex'):
        status = subprocess.run(['codex','login','status'], capture_output=True, text=True, timeout=15)
        result['codex_chatgpt_login'] = 'Logged in using ChatGPT' in status.stdout + status.stderr
    try:
        tags = local_api(local_profile['endpoint'], 'tags', timeout=5)
        identity = next(m for m in tags['models'] if m['name'] == local_profile['model'])
        if identity['digest'] != local_profile['expected_model_digest']:
            raise ValueError('Local model API identity changed.')
        manifest = ROOT / local_profile['model_store'] / 'manifests/registry.ollama.ai/library/qwen3.5/9b'
        if file_sha256(manifest) != local_profile['manifest_file_sha256']:
            raise ValueError('Local model manifest bytes changed.')
        result['local_identity_verified'] = True
        result['local_version'] = local_api(local_profile['endpoint'], 'version')
    except Exception as error:
        result['local_identity_verified'] = False
        result['local_error'] = type(error).__name__ + ': ' + str(error)
    return result

def local(text, config, profile):
    started = time.monotonic()
    request = {'model':profile['model'], 'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':text}],
               'format':SCHEMA, 'stream':False, 'think':False, 'keep_alive':'5m',
               'options':{'num_ctx':profile['context_tokens'], 'num_thread':profile['cpu_threads'],
                          'num_predict':config['max_output_tokens'], 'temperature':profile['temperature'], 'seed':42}}
    raw = local_api(profile['endpoint'], 'chat', request, config['request_timeout_seconds'])
    return raw['message']['content'], {'provider':'ollama', 'model':raw['model'], 'raw':raw,
        'elapsed_seconds':time.monotonic()-started, 'input_tokens':raw.get('prompt_eval_count'),
        'output_tokens':raw.get('eval_count'), 'cost_usd':None}

def cloud(text, config, store):
    import requests
    key = api_key()
    if not key:
        raise ValueError('OPENAI_API_KEY is not configured. No subscription token fallback is permitted.')
    # Byte count bounds text token count conservatively for byte-level BPE, with a schema/role margin.
    input_upper = len((SYSTEM + text + json.dumps(SCHEMA)).encode()) + 4096
    output_upper = config['max_output_tokens']
    input_rate = Decimal(config['input_usd_per_million'])
    output_rate = Decimal(config['output_usd_per_million'])
    reserve = (Decimal(input_upper)*input_rate*Decimal('1.25') + Decimal(output_upper)*output_rate)/1000000
    identifier = store.reserve(reserve, utcnow()[:7], 'phase3', config['monthly_budget_usd'], config['pilot_budget_usd'])
    request = {'model':config['cloud_model'], 'store':False, 'instructions':SYSTEM, 'input':text,
               'reasoning':{'effort':config['cloud_reasoning']}, 'max_output_tokens':output_upper,
               'text':{'format':{'type':'json_schema','name':'reading_note','schema':SCHEMA,'strict':True}}}
    started = time.monotonic()
    # Never log headers/key; ambiguous failures keep the maximum reservation held.
    response = requests.post('https://api.openai.com/v1/responses', json=request,
        headers={'Authorization':'Bearer '+key}, timeout=(15,config['request_timeout_seconds']))
    if response.status_code != 200:
        raise ValueError('OpenAI request failed with HTTP '+str(response.status_code)+'; reservation retained.')
    raw = response.json()
    usage = raw.get('usage')
    if usage is None:
        raise ValueError('Cloud response lacks usage; reservation retained.')
    # Conservative upper billing estimate: all input at cache-write rate; includes billed reasoning output.
    cost = (Decimal(usage['input_tokens'])*input_rate*Decimal('1.25') + Decimal(usage['output_tokens'])*output_rate)/1000000
    if not store.settle(identifier, cost):
        raise ValueError('Observed charge exceeds reservation; stop and review pricing/token accounting.')
    if raw.get('status') != 'completed':
        raise ValueError('Cloud response incomplete; usage recorded.')
    answer = ''.join(c.get('text','') for item in raw.get('output',[]) if item.get('type') == 'message' for c in item.get('content',[]) if c.get('type') == 'output_text')
    return answer, {'provider':'openai_api','model':raw.get('model'), 'raw':raw, 'elapsed_seconds':time.monotonic()-started,
                    'input_tokens':usage['input_tokens'], 'output_tokens':usage['output_tokens'],
                    'cost_usd':str(cost), 'cost_basis':'conservative estimate from measured usage; input at cache-write ceiling',
                    'reservation_id':identifier}

def reference(text, config, directory):
    """Supported signed-in CLI; no direct access to subscription credentials."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    schema = directory / 'schema.json'
    answer_path = directory / 'answer.json'
    write_json(schema, SCHEMA)
    command = ['codex','exec','--ignore-user-config','--ignore-rules','--ephemeral',
               '--skip-git-repo-check','--sandbox','read-only', '--json',
               '--model',config['reference_model'], '--output-schema',str(schema.resolve()),
               '--output-last-message',str(answer_path.resolve()),
               '-c','approval_policy="never"','-c','model_reasoning_effort="low"',
               '-c','web_search="disabled"','-c','features.shell_tool=false',
               '-c','features.multi_agent=false','-c','features.apps=false',
               '-c','features.plugins=false','-c','features.browser_use=false',
               '-c','features.computer_use=false','-c','features.image_generation=false',
               '-c','features.skill_search=false','-c','features.sleep_tool=false',
               '-c','forced_login_method="chatgpt"','-']
    env = {k:v for k,v in os.environ.items() if k not in {'OPENAI_API_KEY','OPENAI_BASE_URL','OPENAI_ORG_ID','OPENAI_PROJECT_ID'}}
    started = time.monotonic()
    completed = subprocess.run(command, input=SYSTEM+'\n\n'+text, cwd=directory,
                               env=env, capture_output=True, text=True, timeout=config['request_timeout_seconds'])
    write_private(directory/'events.jsonl', completed.stdout)
    write_private(directory/'stderr.txt', completed.stderr)
    if completed.returncode or not answer_path.exists():
        raise ValueError('Included Codex reference failed; see private stderr. No paid fallback.')
    events = [json.loads(line) for line in completed.stdout.splitlines() if line.strip().startswith('{')]
    if any(e.get('item',{}).get('type') in {'command_execution','web_search','mcp_tool_call','collab_tool_call'} for e in events):
        raise ValueError('Reference used a tool; exclude from the fixed-input comparison.')
    usage = next((e.get('usage') for e in reversed(events) if e.get('type') == 'turn.completed'), None)
    return answer_path.read_text(), {'provider':'codex_chatgpt_subscription', 'model':config['reference_model'],
        'actual_model_verification':'requested CLI model; see CLI diagnostics, provider build unavailable',
        'elapsed_seconds':time.monotonic()-started, 'input_tokens':usage.get('input_tokens') if usage else None,
        'output_tokens':usage.get('output_tokens') if usage else None, 'cost_usd':None,
        'subscription_allowance':'consumed; monetary per-run cost unavailable', 'usage':usage,
        'cli_command':command[:-1], 'cli_return_code':completed.returncode}
