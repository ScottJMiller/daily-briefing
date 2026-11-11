"""Mail collection state and scheduling checkpoints; historical tables stay intact."""
from contextlib import contextmanager
import fcntl
import json
import sqlite3
from functools import lru_cache
from jsonschema import Draft202012Validator, FormatChecker

from briefing_access.storage import ROOT, private_dir, read_json, utcnow


@lru_cache(maxsize=1)
def mail_validator():
    return Draft202012Validator(read_json(ROOT/'schemas/mail.schema.json'),format_checker=FormatChecker())


class State:
    def __init__(self,directory):
        self.directory=private_dir(directory)
        path=self.directory/'library.sqlite'
        self.db=sqlite3.connect(path);path.chmod(0o600);self.db.row_factory=sqlite3.Row
        # Reuse the existing tables without rewriting or deleting archived rows.
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,kind TEXT NOT NULL,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS checkpoints(run TEXT PRIMARY KEY,completed_at TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS seen_mail(id TEXT PRIMARY KEY,initial_excluded INTEGER NOT NULL);
          CREATE TABLE IF NOT EXISTS mail_work(id TEXT PRIMARY KEY,status TEXT NOT NULL,path TEXT NOT NULL,error TEXT,run_id TEXT);
          CREATE TABLE IF NOT EXISTS depth_history(work_id TEXT PRIMARY KEY,item_id TEXT NOT NULL,payload TEXT NOT NULL);
        ''')

    @contextmanager
    def locked(self):
        path=self.directory/'writer.lock'
        with path.open('a+') as handle:
            path.chmod(0o600)
            try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise ValueError('Another briefing writer is running. Read-only commands remain available.')
            try:yield
            finally:fcntl.flock(handle,fcntl.LOCK_UN)

    def apply(self,bundle,checkpoint):
        """Validate new mail and commit it without touching prior editorial data."""
        mail_validator().validate(bundle)
        sources={s['id']:s for s in bundle.get('sources',[])}
        for message in bundle.get('messages',[]):
            source=sources.get(message['source_id'])
            if source is None or message['sender_address'] not in source['sender_addresses']:
                raise ValueError('Collected message does not match its registered sender.')
            if (message['received_at'] is None)!=(message['received_at_basis']=='unknown'):
                raise ValueError('Message receipt timestamp and basis disagree.')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            for kind in ['sources','messages']:
                for record in bundle.get(kind,[]):
                    old=self.db.execute('SELECT kind,payload FROM records WHERE id=?',(record['id'],)).fetchone()
                    if old and old['kind']!=kind:raise ValueError('Record ID changed entity type.')
                    if old and kind=='messages':continue  # First-seen original evidence is immutable.
                    self.db.execute('INSERT INTO records VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',
                                    (record['id'],kind,json.dumps(record)))
            self.db.execute('INSERT OR REPLACE INTO checkpoints VALUES (?,?)',(checkpoint,utcnow()))

    def get(self,key):
        row=self.db.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
        return json.loads(row[0]) if row else None

    def set(self,key,value):
        with self.db:self.db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',(key,json.dumps(value)))

    def records(self,kind):
        return [json.loads(r[0]) for r in self.db.execute('SELECT payload FROM records WHERE kind=? ORDER BY rowid',(kind,))]

    def pending(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM mail_work WHERE status!='completed' ORDER BY rowid")]
