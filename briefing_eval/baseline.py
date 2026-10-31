"""Immutable comparison assets, sanitized packets and private provenance."""
from collections import Counter
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from briefing_access.storage import ROOT, PRIVATE, file_sha256, sha256, read_json, write_json, write_private, utcnow
from .contract import SYSTEM, SCHEMA, privacy_flags

EVAL = PRIVATE / 'phase3'

class Sanitizer:
    def __init__(self):
        self.urls = {}

    def __call__(self, text):
        def replace(match):
            url = match.group(0)
            identifier = 'U' + sha256(url.encode())[:16]
            self.urls[identifier] = url
            return '[' + identifier + ']'
        text = re.sub(r'https?://[^\s<>\]"\u201d]+', replace, text)
        text = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[email redacted]', text)
        text = re.sub(r'(?<!\w)@[\w.-]+', '[account handle redacted]', text)
        text = re.sub(r'\b[A-Za-z0-9_-]{64,}\b', '[opaque token redacted]', text)
        text = re.sub(r'(?i)\butm_[a-z_]+=[^\s&]*', '[tracking redacted]', text)
        return text

def chunks(text, maximum):
    """Lossless character-bounded split, shared by every candidate."""
    if not text:
        return []
    result = []
    while len(text) > maximum:
        stop = text.rfind('\n', maximum // 2, maximum)
        if stop < 0:
            stop = maximum
        else:
            stop += 1
        result.append(text[:stop])
        text = text[stop:]
    result.append(text)
    return result

def freeze(root=ROOT, destination=None):
    config = read_json(root / 'config/phase3.json')
    destination = destination or EVAL / 'baselines' / config['baseline_version']
    if (destination / 'manifest.json').exists():
        verify(destination, root)
        return destination
    if destination.exists() and any(destination.iterdir()):
        raise ValueError('Incomplete baseline directory exists; preserve it and use a new baseline version.')
    review = read_json(root / 'evaluation/private/phase2/review-report.json')
    access = {r['id']: r for r in read_json(root / 'evaluation/private/phase2/access-results.json')['results']}
    fixtures = read_json(root / 'evaluation/manifest.json')['fixtures']
    originals = {f['key']: f for f in fixtures}
    sources = {s['id']: s for s in read_json(root / 'config/sources.json')['sources']}
    inventory = {f['fixture_key']: f for f in read_json(root / 'evaluation/private/phase2/inventory.json')['fixtures']}
    sanitizer = Sanitizer()
    inputs, packets, annotations = {}, [], []

    def pin(relative, expected=None):
        path = root / relative
        digest = file_sha256(path)
        if expected and digest != expected:
            raise ValueError('Accepted input hash mismatch: ' + relative)
        inputs[relative] = digest
        return path

    for relative in ['evaluation/manifest.json', 'evaluation/private/phase2/review-report.json',
                     'evaluation/private/phase2/inventory.json', 'evaluation/private/phase2/access-results.json',
                     'config/sources.json', 'config/reading-rules.json', 'config/phase3.json',
                     'config/local-model.json', 'docs/editorial-policy.md', 'schemas/library.schema.json']:
        pin(relative)
    for fixture in review['fixtures']:
        key = fixture['fixture_key']
        original = originals[key]
        pin(original['raw_path'], original['raw_sha256'])
        pin(original['normalized_path'], original['normalized_sha256'])
        # review.normalized_sha256 refers to the immutable phase-1 inspection copy.
        # The phase-2 copy additionally contains the reviewed inventory and copy URL.
        path = pin(f'evaluation/private/phase2/normalized/{key}.json')
        message = read_json(path)
        if message['raw_sha256'] != original['raw_sha256'] or message['id'] != original['id']:
            raise ValueError('Phase-2 normalization is not bound to the original email: ' + key)
        newsletter = sources[fixture['source_id']]['name']
        # Original inventory contains annotations; it is NEVER copied into a model packet.
        item_details = {i['item_id']: i.get('details', {}) for i in inventory[key]['items']}
        for item in fixture['items']:
            ids = list(dict.fromkeys(item.get('access_ids', []) + item.get('related_access_ids', [])))
            results = [access[i] for i in ids]
            for capture in results:
                for field in ('text', 'html'):
                    if capture.get(field + '_path'):
                        pin(capture[field + '_path'], capture[field + '_sha256'])
            canonical = [r.get('canonical_url') or r.get('resolved_url') or r.get('direct_url') for r in results]
            canonical = list(dict.fromkeys(u for u in canonical if u))
            # Freeze explicit selective reads before looking at any candidate output.
            technical_ai = item['item_id'] in {
                '566136cb-47a9-5928-8a84-7a9b05e77f97',
                '601ad9de-492b-582d-8b32-1f94749e29eb',
                '54136664-1220-5317-b3be-6d94471a5fdb',
                'edff95ff-1574-51f5-a9a7-5485e49357f6',
                '51d4c055-8d26-50f6-ad3c-b6e3ee77731c',
                '43818a3a-d7ea-551f-8cd1-ba391b2f4223',
                'b19b469f-b4bb-5748-b0e7-21075330850d',
                'a38d9c30-be7c-5a4e-bda6-1d00be55f025',
            } or any(r.get('content_kind') == 'paper' for r in results)
            email_only = item.get('summary_scope') == 'newsletter_only' or any(
                r.get('reading_policy', {}).get('summary_scope') == 'newsletter_only' for r in results)
            if newsletter == 'The AI Report':
                email_only = email_only or not technical_ai
            readable = [r for r in results if r['status'] in {'full_text', 'excerpt_only'} and r.get('text_path')]
            if item.get('preferred_access_id'):
                readable = [r for r in readable if r['id'] == item['preferred_access_id']]
            documents = []
            email_id = 'E' + sha256((message['id'] + ':newsletter').encode())[:16]
            scope = 'newsletter_only'
            if item['kind'] == 'event' or item['kind'] == 'embedded' or email_only:
                body = message['body_text']
                if item['kind'] == 'embedded':
                    detail = item_details[item['item_id']]
                    if detail.get('body_start') and detail.get('body_end'):
                        begin = body.find(detail['body_start'])
                        stop = body.find(detail['body_end'], max(0, begin) + len(detail['body_start']))
                        if begin >= 0 and stop > begin:
                            body = body[begin:stop]
                documents = [{'evidence_id': email_id, 'scope': 'newsletter_only', 'text': sanitizer(body)}]
            elif readable:
                unique = {}
                for capture in readable:
                    unique.setdefault(capture['text_sha256'], capture)
                for capture in unique.values():
                    scope = ('abstract' if capture.get('content_scope') == 'abstract' else
                             'video_description' if capture.get('content_scope') == 'video_description' else
                             'excerpt' if capture['status'] == 'excerpt_only' else 'full_text')
                    documents.append({'evidence_id': 'E' + capture['text_sha256'][:16], 'scope': scope,
                                      'text': sanitizer((root / capture['text_path']).read_text())})
                scopes = {d['scope'] for d in documents}
                scope = 'excerpt' if 'excerpt' in scopes else documents[0]['scope']
            elif newsletter == 'Medium Daily Digest' or (results and all(r['status'] == 'title_only' for r in results)):
                scope = 'title_only'
            else:
                # Preserve useful email coverage of failed/blocked reads without claiming access.
                documents = [{'evidence_id': email_id, 'scope': 'newsletter_only', 'text': sanitizer(message['body_text'])}]
            pdfs = [link['url'] for r in results for link in r.get('related_links', []) if link['relation'] == 'pdf']
            parts = []
            for document in documents:
                for index, part in enumerate(chunks(document['text'], config['source_chunk_characters'])):
                    parts.append({**document, 'text': part, 'part': index + 1})
            packet = {'item_id': item['item_id'], 'title': sanitizer(item['title']),
                      'kind': 'event' if item['kind'] == 'event' else 'article',
                      'newsletter': newsletter, 'email_date': message['sent_at'],
                      'reading_scope': scope, 'documents': parts}
            encoded = json.dumps(packet, ensure_ascii=False)
            if privacy_flags(encoded):
                raise ValueError('Packet privacy check failed for '+item['item_id']+': ' + repr(privacy_flags(encoded)))
            path = destination / 'packets' / (item['item_id'] + '.json')
            write_json(path, packet)
            packets.append({'item_id': item['item_id'], 'fixture_key': key,
                            'path': 'packets/' + path.name, 'sha256': file_sha256(path),
                            'reading_scope': scope, 'parts': len(parts),
                            'editorial_action': item.get('editorial_action', 'include')})
            annotations.append({'item_id': item['item_id'], 'fixture_key': key, 'accepted_item': item,
                                'email_evidence_id': email_id, 'source_access_ids': ids,
                                'canonical_urls': canonical, 'pdf_urls': list(dict.fromkeys(pdfs)),
                                'event_reference': item_details[item['item_id']] if item['kind'] == 'event' else None,
                                'ai_report_selected_read': technical_ai if newsletter == 'The AI Report' else None,
                                'selected_read_reason': 'Technical implementation or paper evidence adds substance' if technical_ai else None})
    available = {p['item_id'] for p in packets}
    if len(config['pilot_items']) != 16 or not set(config['pilot_items']) <= available:
        raise ValueError('Pilot selection must contain 16 existing fixed items.')
    write_json(destination / 'private-reference.json', {'annotations': annotations, 'url_map': sanitizer.urls})
    write_private(destination / 'system.txt', SYSTEM)
    write_json(destination / 'result-schema.json', SCHEMA)
    write_json(destination / 'run-config.json', config)
    files = {str(p.relative_to(destination)): file_sha256(p) for p in destination.rglob('*') if p.is_file()}
    manifest = {'baseline_version': config['baseline_version'], 'created_at': utcnow(),
                'original_inputs': inputs, 'files': files, 'packets': packets,
                'pilot_items': config['pilot_items'], 'fixture_count': len(fixtures),
                'item_count': len(packets), 'scopes': dict(Counter(p['reading_scope'] for p in packets)),
                'annotation_separation': 'Only packets, system.txt and result-schema.json go to models.',
                'source_originals_modified': False}
    write_json(destination / 'manifest.json', manifest)
    verify(destination, root)
    return destination

def verify(directory, root=ROOT):
    manifest = read_json(directory / 'manifest.json')
    for path, expected in manifest['files'].items():
        if file_sha256(directory / path) != expected:
            raise ValueError('Frozen baseline file changed: ' + path)
    for path, expected in manifest['original_inputs'].items():
        # A versioned baseline retains its own run configuration. Changing the current
        # candidate plan must not invalidate the historical inputs of an earlier run.
        actual = directory / 'run-config.json' if path == 'config/phase3.json' else root / path
        if file_sha256(actual) != expected:
            raise ValueError('Accepted source or frozen configuration changed: ' + path)
    return manifest
