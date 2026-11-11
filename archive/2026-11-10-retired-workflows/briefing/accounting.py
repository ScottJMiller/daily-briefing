"""Invoice estimates alongside the unchanged conservative reservation ledger."""
from decimal import Decimal
import json

from briefing_access.storage import ROOT,read_json


def google_estimate(config,db,month,settled,metric_roots=None):
    policy=read_json(ROOT/'config/google-tts-accounting.json')
    profile=read_json(ROOT/'config/audio.json')
    rate=Decimal(profile['usd_per_million_characters'])/1000000
    rows={r[0]:Decimal(r[1]) for r in db.execute(
        "SELECT id,actual FROM reservations WHERE month=? AND status='settled'",(month,))}
    if metric_roots is None:
        metric_roots=[*config['exports'].glob('*/revision-*/audio'),
                      ROOT/'audio/voice-trials',config['state']/'voice-auditions']
    # Count each paid request once, including charged validation failures. Copied
    # artifacts may retain the same reservation ID; cached playback creates none.
    requests={}
    for root in metric_roots:
        for path in root.rglob('metrics.json'):
            try:metric=json.loads(path.read_text())
            except (OSError,ValueError):continue
            identifier=metric.get('reservation_id')
            characters=metric.get('characters',metric.get('characters_including_markup'))
            if identifier in rows and rows[identifier]>0 and isinstance(characters,int) and characters>=0:
                requests[identifier]=max(requests.get(identifier,0),characters)
    characters=sum(requests.values())
    gross=sum((rows[identifier] for identifier in requests),Decimal(0))
    free=policy['monthly_free_characters']
    billable=max(0,characters-free)
    # Never subtract more than the actual gross charges identified in the ledger.
    credit=min(gross,Decimal(min(characters,free))*rate)
    google_invoice=gross-credit
    return {'estimated_invoice_settled_usd':str(Decimal(settled)-credit),
            'budget_basis':policy['budget_basis'],
            'google_chirp3_hd':{'monthly_free_characters':free,
                'recorded_characters':characters,'remaining_free_characters':max(0,free-characters),
                'estimated_billable_characters':billable,'list_price_usd':str(gross),
                'estimated_invoice_usd':str(google_invoice),'verified_by':policy['verified_by'],
                'verified_on':policy['verified_on'],'estimate_scope':policy['estimate_scope']}}
