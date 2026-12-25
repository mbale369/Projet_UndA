import isolation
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
        for ac in (True,None):
            for state in ('Charging','Discharging','Full','Unknown','Not charging'):
                self.assertFalse(power.Supply(42,state,ac).low)
        self.assertFalse(power.Supply(42,'Charging',False).low)

    def test_reconnect_resets_timer(self):
        guard=power.LowBattery()
        off=power.Supply(59,'Discharging',False)
        on=power.Supply(59,'Discharging',True)
        with patch.object(power.time,'monotonic',side_effect=[0,4,6,11]):
            self.assertFalse(guard.update(off))
            self.assertFalse(guard.update(off))
            self.assertFalse(guard.update(on))
            self.assertFalse(guard.update(off))
            self.assertTrue(guard.update(off))
            self.assertFalse(guard.update(on))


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
            (root/'USB').mkdir()
            (root/'USB/type').write_text('USB_PD')
            self.assertIsNone(power.inspect(root).ac)
            (root/'USB/online').write_text('1')
            self.assertTrue(power.inspect(root).ac)
            self.assertFalse(power.inspect(root).low)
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
