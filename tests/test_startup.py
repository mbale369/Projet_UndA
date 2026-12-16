import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from unda import bridge

class Startup(unittest.TestCase):
    def test_open_ugs_precedes_profile_and_launcher(self):
        with patch.object(bridge.start,'ugs_process_running',return_value=True),patch.object(bridge,'launcher') as launcher:
            with self.assertRaisesRegex(ValueError,'déjà ouvert'):
                bridge.preflight({})
            launcher.assert_not_called()

    def test_stale_lock_untouched(self):
        with tempfile.TemporaryDirectory() as d,patch.object(bridge.start,'ugs_process_running',return_value=False):
            lock=Path(d)/'lock'
            lock.symlink_to('missing')
            with self.assertRaisesRegex(ValueError,'Verrou UGS'):
                bridge.start.check_closed(lock)
            self.assertTrue(lock.is_symlink())

    def test_no_private_output(self):
        for text in ('OutOfMemoryError','Error opening zip file','Permission denied','HeadlessException','UnsupportedClassVersionError'):
            reason=bridge.startup_reason('/private/filename '+text)
            self.assertTrue(reason)
            self.assertNotIn('private',reason)
        self.assertIsNone(bridge.startup_reason('warning'))
