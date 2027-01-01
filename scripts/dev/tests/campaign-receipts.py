"""Campaign evidence and durable launch preferences with no real services or credentials."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import sys
import os

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import knowledges as forge
import campaign_receipts as receipts


class Settings(unittest.TestCase):
    def test_relaunch_and_repeat_without_interfering_with_the_live_service(self):
        with tempfile.TemporaryDirectory() as d, patch.multiple(forge, PLACE=Path(d), SETTINGS=Path(d)/'profile'), \
             patch.object(forge, 'launch_service') as launch, patch.dict(os.environ, OS_MODEL_NAME='previous', OS_WRITER_LIMIT='0'):
            self.assertEqual(forge.writer_environment()['OS_WRITER_LIMIT'], '3')
            with patch.dict(os.environ, OS_WRITER_LIMIT='1'):
                self.assertEqual(forge.settings([])['effectiveWriters'], 1)
            args = ['--provider','codex','--writers','1']
            forge.settings(args)
            inode = forge.SETTINGS.stat().st_ino
            forge.settings(args)
            self.assertEqual(forge.SETTINGS.stat().st_ino, inode)
            env = forge.writer_environment()
            self.assertEqual((env['OS_MODEL_PROVIDER'],env['OS_WRITER_LIMIT']), ('codex','1'))
            forge.settings(['--provider','claude'])
            self.assertNotIn('OS_MODEL_NAME', forge.writer_environment())
            self.assertEqual(forge.writer_settings()['writers'], 1)
            forge.SETTINGS.write_text('{"provider":"codex","writers":true}')
            with self.assertRaises(ValueError):
                forge.writer_environment()
            launch.assert_not_called()


class Receipt(unittest.TestCase):
    def test_revision_and_other_files_are_required(self):
        item = {'id':'a','revision':2}
        files = {'record.json':'a','history.json':'b'}
        def run(revision=2, validator=True, remote=files):
            with patch.object(receipts, 'observation', return_value=dict(revision=revision,reviewer=True,validator=validator,
                              deliveryAttempt=dict(cpuSeconds=1.5), missingTurns=1)), \
                 patch.object(receipts, 'unpack', return_value=Mock(withdrawn=False, entry={'article':item})):
                return receipts.evidence(None, {'article':'a'}, {'a':item}, Mock(), {'a':files}, {'a':remote})
        self.assertTrue(run()['verified'])
        self.assertEqual(run()['deliveryAttempt']['cpuSeconds'],1.5)
        self.assertEqual(run()['missingTurns'],1)
        self.assertFalse(run(revision=1)['verified'])
        self.assertFalse(run(validator=False)['verified'])
        self.assertFalse(run(remote={'record.json':'a'})['verified'])
        self.assertFalse(run(remote={})['verified'])

    def test_identical_truncated_directories_fail_exchange_validation(self):
        exchange = Mock()
        exchange.contents.return_value = {'record.json':b'{}'}
        folders = {'a':{'record.json':'a'}}
        with patch.object(receipts, 'observation', return_value=dict(revision=2,reviewer=True,validator=True)):
            with self.assertRaises(receipts.Refused):
                receipts.evidence(None, {'article':'a'}, {'a':{'id':'a','revision':2}}, exchange, folders, folders)

    def test_missing_delivery_never_calls_an_editor_or_contacts_a_remote(self):
        exchange = Mock()
        self.assertEqual(receipts.folders(exchange, None, {'a'}), {})
        exchange.listing.assert_not_called()


if __name__ == '__main__':
    unittest.main()
