"""Luna-only Responses calls, private evidence and a shared $5 monthly ceiling."""
from decimal import Decimal
import json
import sqlite3
import time
from jsonschema import Draft202012Validator
import requests

from briefing_access.storage import ROOT,file_sha256,private_dir,read_json,write_json,sha256,utcnow
from briefing_eval.baseline import Sanitizer
from briefing_eval.contract import privacy_flags
from briefing_eval.providers import api_key
from briefing_eval.store import Store as Ledger


def no_duplicate_keys(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate JSON property: '+key)
        result[key]=value
    return result

class Luna:
    def __init__(self,config):
        self.config=config;self.ledger=Ledger(config['ledger'])
        # One-time import retains prior evaluation charges without changing the
        # accepted evaluation database. Reservations have globally unique IDs.
        previous=ROOT/'evaluation/private/phase3/state.sqlite'
        if previous.exists() and previous.resolve()!=config['ledger'].resolve():
            old=sqlite3.connect('file:'+str(previous)+'?mode=ro',uri=True)
            try:
                rows=old.execute('SELECT * FROM reservations').fetchall()
                with self.ledger.db:self.ledger.db.executemany('INSERT OR IGNORE INTO reservations VALUES (?,?,?,?,?,?,?)',rows)
            finally:old.close()
        self.metrics=[]

    def call(self,instructions,payload,schema,directory,validate_result=None,output_limit=4096):
        sanitizer=Sanitizer();payload=json.loads(sanitizer(json.dumps(payload,ensure_ascii=False)))
        text=json.dumps(payload,ensure_ascii=False,separators=(',',':'))
        if privacy_flags(text):raise ValueError('Model input contains unmapped private URLs or credentials.')
        if len(text.encode())>self.config['maximum_input_bytes']:raise ValueError('Input exceeds the bounded request size; task remains unfinished.')
        identity=sha256(json.dumps([instructions,payload,schema,self.config['model'],self.config['reasoning'],output_limit],sort_keys=True).encode())
        directory=private_dir(directory/identity)
        cached=directory/'accepted.json'
        if cached.exists():
            result=read_json(cached);Draft202012Validator(schema).validate(result)
            if validate_result:validate_result(result)
            return result
        key=api_key()
        if not key:raise ValueError('Set OPENAI_API_KEY in the private .env file before running Luna.')
        # URL mappings are private and separate from model requests.
        write_json(directory/'url-map.json',sanitizer.urls)
        failures=[]
        for attempt in range(1,self.config['maximum_attempts']+1):
            root=directory/('attempt-'+str(attempt))
            if (root/'result.json').exists():
                result=read_json(root/'result.json')
            elif (root/'started.json').exists():
                # A timed-out/interrupted request may have incurred a charge.
                # Do not silently deliver it again on resume.
                failures.append('Attempt outcome unknown; inspect its held reservation.');continue
            else:
                feedback=('\nPrior validation failure: '+failures[-1]+'. Correct the JSON using the same source evidence.') if failures else ''
                instruction=instructions+feedback
                input_rate=Decimal(self.config['input_usd_per_million'])*Decimal('1.25');output_rate=Decimal(self.config['output_usd_per_million'])
                upper=len((instruction+text+json.dumps(schema)).encode())+4096
                maximum=(Decimal(upper)*input_rate+Decimal(output_limit)*output_rate)/1000000
                month=utcnow()[:7]
                reservation=self.ledger.reserve(maximum,month,'production:'+month,self.config['monthly_budget_usd'],self.config['monthly_budget_usd'])
                request={'model':self.config['model'],'store':False,'instructions':instruction,'input':text,
                    'reasoning':{'effort':self.config['reasoning']},'max_output_tokens':output_limit,
                    'text':{'format':{'type':'json_schema','name':'briefing_result','strict':True,'schema':schema}}}
                write_json(root/'started.json',{'started_at':utcnow(),'reservation':reservation,'request_sha256':identity})
                write_json(root/'input.json',request)
                started=time.monotonic()
                try:
                    response=requests.post('https://api.openai.com/v1/responses',json=request,
                        headers={'Authorization':'Bearer '+key},timeout=(15,900))
                    if response.status_code!=200:raise ValueError('Luna HTTP '+str(response.status_code)+'; reservation retained for inspection.')
                    raw=response.json();write_json(root/'response.json',raw)
                    usage=raw.get('usage')
                    if not usage:raise ValueError('Luna usage missing; reservation retained.')
                    cost=(Decimal(usage['input_tokens'])*input_rate+Decimal(usage['output_tokens'])*output_rate)/1000000
                    within=self.ledger.settle(reservation,cost)
                    metric={'created_at':utcnow(),'run_id':getattr(self,'run_id',None),'model':raw.get('model'),'input_tokens':usage['input_tokens'],
                        'output_tokens':usage['output_tokens'],'cost_usd':str(cost),'elapsed_seconds':time.monotonic()-started,
                        'request_sha256':identity,'reservation_id':reservation}
                    self.metrics.append(metric);write_json(root/'metrics.json',metric)
                    if not within or raw.get('status')!='completed':raise ValueError('Luna response incomplete or reservation exceeded; usage retained.')
                    answer=''.join(c.get('text','') for o in raw.get('output',[]) if o.get('type')=='message' for c in o.get('content',[]) if c.get('type')=='output_text')
                    result=json.loads(answer,object_pairs_hook=no_duplicate_keys)
                    write_json(root/'result.json',result)
                except (requests.RequestException,ValueError) as exc:
                    write_json(root/'error.json',{'error':str(exc),'reservation_id':reservation});failures.append(str(exc));continue
            try:
                Draft202012Validator(schema).validate(result)
                if validate_result:validate_result(result)
            except (ValueError,__import__('jsonschema').ValidationError) as exc:
                error=str(exc).splitlines()[0][:800];write_json(root/'validation.json',{'error':error});failures.append(error);continue
            write_json(cached,result);return result
        raise ValueError('Luna task failed after bounded attempts: '+'; '.join(failures))

    def usage(self):
        rows=self.ledger.db.execute('SELECT month,reserved,actual,status FROM reservations').fetchall()
        month=utcnow()[:7];selected=[r for r in rows if r[0]==month]
        return {'month':month,'settled_usd':str(sum((Decimal(r[2]) for r in selected if r[3]=='settled'),Decimal(0))),
            'reserved_usd':str(sum((Decimal(r[1]) for r in selected if r[3]!='settled'),Decimal(0))),
            'limit_usd':self.config['monthly_budget_usd'],'includes_imported_phase3_usage':True}
