import isolation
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

    def test_recovery_preserves_lock(self):
        from unda import ugs
        with tempfile.TemporaryDirectory() as directory:
            lock = Path(directory)/'lock'
            lock.symlink_to('missing')
            with patch.object(ugs,'check_recoverable_lock',side_effect=lambda path:path.lstat()):
                backup = ugs.archive_stale_lock(lock)
            self.assertFalse(lock.is_symlink())
            self.assertEqual(backup.readlink(),Path('missing'))

    def test_recovery_refuses_active_process(self):
        from unda import ugs
        with tempfile.TemporaryDirectory() as directory:
            lock = Path(directory)/'lock'
            lock.write_text('lock')
            with patch.object(ugs,'ugs_process_running',return_value=True):
                with self.assertRaisesRegex(ValueError,'déjà ouvert'):
                    ugs.archive_stale_lock(lock)
            self.assertEqual(lock.read_text(),'lock')

    def test_mixed_installation_reports_readable_error(self):
        with patch.object(bridge.start,'archive_stale_lock',None):
            with self.assertRaisesRegex(ValueError,'incomplète'):
                bridge.check_installation()
            with self.assertRaisesRegex(ValueError,'incomplète'):
                bridge.preflight({})
        bridge.check_installation()
