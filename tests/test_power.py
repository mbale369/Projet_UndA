import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from unda import core,power,workflow

class PowerTests(unittest.TestCase):
    def test_threshold(self):
        for pct,expected in [(60,False),(59,True),(0,True)]:
            self.assertEqual(power.Supply(pct,'Discharging',False).low,expected)
        self.assertFalse(power.Supply(42,'Charging',True).low)
        self.assertTrue(power.Supply(42,'Discharging',True).low)

    def test_sysfs(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            self.assertIsNone(power.inspect(root).percent)
            for name,values in [('AC',dict(type='Mains',online='0')),
                                ('BAT0',dict(type='Battery',status='Discharging',capacity='58')),
                                ('Mouse',dict(type='Battery',capacity='2',scope='Device'))]:
                (root/name).mkdir()
                for key,value in values.items():
                    (root/name/key).write_text(value)
            self.assertEqual(power.inspect(root),power.Supply(58,'Discharging',False))
            (root/'BAT0/capacity').write_text('101')
            self.assertFalse(power.inspect(root).low)

    def test_checkpoint(self):
        with TemporaryDirectory() as d,patch.object(core,'DATA',Path(d)):
            for face in 'ab':
                target=workflow.checkpoint('a'*64,'PCB',face,{'stepResolution':10},
                         '04',power.Supply(59,'Discharging',False),'battery')
                saved=core.read(target)
                self.assertFalse(saved['resumable'])
                self.assertEqual(saved['face'],face)
                self.assertEqual(saved['power']['percent'],59)
            self.assertEqual(len(list(Path(d).rglob('battery.json'))),2)
