"""Isolated fixtures for the current source-only workflow."""
import mailbox
from pathlib import Path
import tempfile
import unittest
from briefing.settings import load
from briefing.store import State
from briefing_access.storage import ROOT,read_json


def email_bytes(identifier='fixture',date='Fri, 30 Oct 2026 09:00:00 -0400',url='https://www.reuters.com/technology/story'):
    return ('From: KDnuggets <editor1@kdnuggets.com>\nTo: reader@example.com\nMessage-ID: <'+identifier+'@example.com>\nDate: '+date+'\nSubject: A reported change\nMIME-Version: 1.0\nContent-Type: text/plain; charset=utf-8\n\nA reported change: details from the newsletter.\nRead article '+url+'\nUnsubscribe https://example.com/unsubscribe\n').encode()


class SourceCase(unittest.TestCase):
    def setUp(self):
        (ROOT/'data').mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'data',prefix='source-test-');self.root=Path(self.temp.name)
        self.config=load(str(self.root.relative_to(ROOT)));self.config.update(exports=self.root/'exports',source_library={})
        self.state=State(self.root/'state');self.sources=read_json(ROOT/'config/sources.json')['sources']
    def tearDown(self):self.state.db.close();self.temp.cleanup()
    def mbox(self,messages):
        path=self.root/'Daily Briefing';box=mailbox.mbox(path)
        for raw in messages:box.add(raw)
        box.flush();box.close();return path
