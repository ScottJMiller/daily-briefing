"""Schema-driven evaluation tasks sharing the same bounded API ledger."""
from decimal import Decimal
import json
import time
import requests

from briefing_access.storage import write_json, utcnow
from .contract import privacy_flags
from .providers import api_key
from .store import Store
from .baseline import EVAL

def invoke(instructions, payload, schema, config, directory, output_limit=4096):
    text=json.dumps(payload,ensure_ascii=False,separators=(',',':'))
    if privacy_flags(text):raise ValueError('Task input failed privacy check.')
    key=api_key()
    if not key:raise ValueError('OPENAI_API_KEY not configured.')
    store=Store(EVAL/'state.sqlite')
    input_rate=Decimal(config['input_usd_per_million'])*Decimal('1.25')
    output_rate=Decimal(config['output_usd_per_million'])
    upper=len((instructions+text+json.dumps(schema)).encode())+4096
    maximum=(Decimal(upper)*input_rate+Decimal(output_limit)*output_rate)/1000000
    reservation=store.reserve(maximum,utcnow()[:7],'phase3',config['monthly_budget_usd'],config['pilot_budget_usd'])
    request={'model':config['cloud_model'],'store':False,'instructions':instructions,'input':text,
             'reasoning':{'effort':config['cloud_reasoning']},'max_output_tokens':output_limit,
             'text':{'format':{'type':'json_schema','name':'evaluation_task','strict':True,'schema':schema}}}
    write_json(directory/'input.json',{'instructions':instructions,'payload':payload,'schema':schema,
                                    'model':config['cloud_model'],'reasoning':config['cloud_reasoning'],'max_output_tokens':output_limit})
    started=time.monotonic()
    response=requests.post('https://api.openai.com/v1/responses',json=request,headers={'Authorization':'Bearer '+key},timeout=(15,900))
    if response.status_code!=200:raise ValueError('API HTTP '+str(response.status_code)+'; reservation retained.')
    raw=response.json();write_json(directory/'response.json',raw)
    usage=raw.get('usage')
    if not usage:raise ValueError('Missing usage; reservation retained.')
    cost=(Decimal(usage['input_tokens'])*input_rate+Decimal(usage['output_tokens'])*output_rate)/1000000
    within=store.settle(reservation,cost)
    metrics={'model':raw.get('model'),'input_tokens':usage['input_tokens'],'output_tokens':usage['output_tokens'],
             'cost_usd':str(cost),'elapsed_seconds':time.monotonic()-started,'reservation_id':reservation,
             'status':raw.get('status'),'cost_basis':'conservative measured-token estimate'}
    write_json(directory/'metrics.json',metrics)
    if not within or raw.get('status')!='completed':raise ValueError('Incomplete response or reservation overrun.')
    text=''.join(c.get('text','') for o in raw.get('output',[]) if o.get('type')=='message' for c in o.get('content',[]) if c.get('type')=='output_text')
    parsed=json.loads(text)
    from jsonschema import Draft202012Validator
    Draft202012Validator(schema).validate(parsed)
    write_json(directory/'result.json',parsed)
    return parsed
