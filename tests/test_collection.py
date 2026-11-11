"""Current Thunderbird collection preserves source mail and stable identities."""
import mailbox
from pathlib import Path
import unittest
from briefing.collect import collect,store_message
from briefing_access.storage import file_sha256
from support import SourceCase,email_bytes

class CollectionTests(SourceCase):
    def test_initial_window_is_required_and_source_is_read_only(self):
        path=self.mbox([email_bytes()]);before=file_sha256(path)
        with self.assertRaisesRegex(ValueError,'First run requires'):collect(self.state,self.config,'run',mailbox_path=path)
        path.chmod(0o400)
        report=collect(self.state,self.config,'run',since='2026-10-30',mailbox_path=path)
        self.assertEqual(len(report['new_message_ids']),1);self.assertEqual(file_sha256(path),before)
        self.assertFalse(report['reader_writes_to_mailbox'])
    def test_late_synchronized_old_date_is_not_lost_or_historical_mail_backfilled(self):
        path=self.mbox([email_bytes('old','Wed, 28 Oct 2026 09:00:00 -0400'),email_bytes('current')])
        first=collect(self.state,self.config,'first','2026-10-30',path)
        self.assertEqual(first['initial_excluded_count'],1)
        box=mailbox.mbox(path);box.add(email_bytes('late','Thu, 29 Oct 2026 09:00:00 -0400'));box.flush();box.close()
        second=collect(self.state,self.config,'second',mailbox_path=path)
        self.assertEqual(len(second['new_message_ids']),1);self.assertEqual(len(self.state.pending()),2)
        self.assertEqual(len(collect(self.state,self.config,'third',mailbox_path=path)['new_message_ids']),0)
    def test_deleted_mail_and_duplicate_deliveries_do_not_duplicate_work(self):
        deleted=email_bytes('deleted').replace(b'MIME-Version:',b'X-Mozilla-Status: 0008\nMIME-Version:')
        path=self.mbox([email_bytes(),email_bytes(),deleted]);report=collect(self.state,self.config,'run','2026-10-30',path)
        self.assertEqual(len(report['new_message_ids']),1)
    def test_msf_is_never_used_as_mail(self):
        path=self.root/'Daily Briefing.msf';path.write_text('Index')
        with self.assertRaisesRegex(ValueError,'not the .msf'):collect(self.state,self.config,'run','2026-10-30',path)

