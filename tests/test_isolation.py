import isolation
import unittest
from pathlib import Path
from unda import bridge, core, preferences


class IsolationTest(unittest.TestCase):
    def test_every_writable_path_is_temporary(self):
        for path in (core.DATA, bridge.CONFIG, bridge.LOG, bridge.LOCK, preferences.PATH):
            self.assertTrue(path.is_relative_to(isolation.HOME), path)

    def test_every_test_module_isolates_before_unda(self):
        for path in Path(__file__).parent.glob('test_*.py'):
            lines = path.read_text(encoding='utf8').splitlines()
            first = next((i for i, l in enumerate(lines) if l.startswith(('import unda', 'from unda'))), None)
            if first is not None:
                self.assertIn('import isolation', lines[:first], path.name)
