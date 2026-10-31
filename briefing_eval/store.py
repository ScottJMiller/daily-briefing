"""Transactional evaluation checkpoints, independent personal state and budget."""
import json
import sqlite3
from decimal import Decimal
from pathlib import Path
import uuid
from briefing_access.storage import private_dir, utcnow

class Store:
    def __init__(self, path):
        private_dir(Path(path).parent)
        self.db = sqlite3.connect(path, timeout=30)
        Path(path).chmod(0o600)
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS tasks (
          run TEXT NOT NULL, item TEXT NOT NULL, input_hash TEXT NOT NULL,
          status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
          result TEXT, error TEXT, updated_at TEXT NOT NULL,
          PRIMARY KEY(run,item));
        CREATE TABLE IF NOT EXISTS personal (
          item TEXT PRIMARY KEY, saved INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '');
        CREATE TABLE IF NOT EXISTS reservations (
          id TEXT PRIMARY KEY, month TEXT NOT NULL, evaluation TEXT NOT NULL,
          reserved TEXT NOT NULL, actual TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL);
        ''')

    def seed(self, run, items):
        with self.db:
            for item, digest in items:
                row = self.db.execute('SELECT input_hash FROM tasks WHERE run=? AND item=?', (run,item)).fetchone()
                if row and row[0] != digest:
                    raise ValueError('Cannot resume with changed inputs.')
                self.db.execute('INSERT OR IGNORE INTO tasks VALUES (?,?,?,?,0,NULL,NULL,?)',
                                (run,item,digest,'pending',utcnow()))

    def begin(self, run, item, maximum_attempts):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.db.execute('SELECT status,attempts FROM tasks WHERE run=? AND item=?', (run,item)).fetchone()
            if not row:
                raise ValueError('Task was not selected.')
            if row[0] == 'done' or row[1] >= maximum_attempts:
                return False
            self.db.execute('UPDATE tasks SET status=?,attempts=attempts+1,updated_at=? WHERE run=? AND item=?',
                            ('running',utcnow(),run,item))
        return True

    def finish(self, run, item, result, fail_before_commit=False):
        with self.db:
            self.db.execute('UPDATE tasks SET status=?,result=?,error=NULL,updated_at=? WHERE run=? AND item=?',
                            ('done',json.dumps(result),utcnow(),run,item))
            if fail_before_commit:
                raise InterruptedError('Injected interruption before completion commit.')

    def fail(self, run, item, error):
        with self.db:
            self.db.execute('UPDATE tasks SET status=?,error=?,updated_at=? WHERE run=? AND item=?',
                            ('failed',error,utcnow(),run,item))

    def rows(self, run):
        self.db.row_factory = sqlite3.Row
        return [dict(r) for r in self.db.execute('SELECT * FROM tasks WHERE run=? ORDER BY rowid', (run,))]

    def reserve(self, maximum, month, evaluation, month_limit, pilot_limit):
        maximum = Decimal(str(maximum))
        if maximum < 0:
            raise ValueError('Negative reservation.')
        identifier = str(uuid.uuid4())
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            entries = self.db.execute('SELECT evaluation,reserved,actual,status FROM reservations WHERE month=?', (month,)).fetchall()
            def charge(row):
                return Decimal(row[2] if row[3] == 'settled' else row[1])
            month_used = sum((charge(r) for r in entries), Decimal(0))
            pilot_entries = self.db.execute('SELECT evaluation,reserved,actual,status FROM reservations WHERE evaluation=?', (evaluation,)).fetchall()
            pilot_used = sum((charge(r) for r in pilot_entries), Decimal(0))
            if month_used + maximum > Decimal(str(month_limit)) or pilot_used + maximum > Decimal(str(pilot_limit)):
                raise ValueError('Cloud spending allowance exhausted before request.')
            self.db.execute('INSERT INTO reservations VALUES (?,?,?,?,NULL,?,?)',
                            (identifier,month,evaluation,str(maximum),'reserved',utcnow()))
        return identifier

    def settle(self, identifier, actual):
        actual = Decimal(str(actual))
        with self.db:
            row = self.db.execute('SELECT reserved,status FROM reservations WHERE id=?', (identifier,)).fetchone()
            if not row or row[1] != 'reserved' or actual < 0:
                raise ValueError('Invalid budget settlement.')
            # Retain even an unexpectedly larger charge; the adapter then stops for review.
            self.db.execute('UPDATE reservations SET actual=?,status=? WHERE id=?', (str(actual),'settled',identifier))
        return actual <= Decimal(row[0])
