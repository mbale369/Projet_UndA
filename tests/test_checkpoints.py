import isolation
import unittest
from unda.checkpoints import program

class Checkpoints(unittest.TestCase):
    def test_preserves_original(self):
        source = 'G21\nG90\nG54\nG0 S800\nM3\nG1 Z5 F100\nG0 X2 Y3\nG1 Z-0.1 F20\nG1 X3 Y4 Z-0.2 F60\nG1 Z5 F100\nM5\nM2\n'
        out, points = program(source, 1)
        self.assertEqual(points, [dict(X=3,Y=4,Z=10)])
        inserted=('G0 Z10.00000\nM5\nG4 P3\nM0 (UNDA_CHECKPOINT X3.00000 Y4.00000 Z10.00000)\n'
                  'M3\nG4 P3\nG1 Z5.00000\n')
        self.assertEqual(out.replace(inserted,''), source)
        for command in ('G91', 'G92 Z0', 'G2 X1 Y1', 'G20'):
            with self.assertRaises(ValueError):
                program(source.replace('G1 X3 Y4 Z-0.2 F60',command),1)

    def test_no_retract(self):
        with self.assertRaises(ValueError):
            program('G21\nG90\nG54\nG1 Z1\n',1)

    def test_stops_only_at_10_mm_and_keeps_the_path(self):
        source='G21\nG90\nG54\nG0 S180\nM3\nG1 Z5 F100\n'+''.join(
            f'G0 X{i} Y0\nG1 Z-0.15 F20\nF60\nG1 X{i} Y1\nG0 Z{5 if i%2 else 12}\nX{i} Y2\n' for i in range(9))+'M5\nM2\n'
        out,points=program(source,2)
        self.assertEqual({p['Z'] for p in points},{10.0,12.0})
        pos,mode,spin,cuts,want={},None,False,[],[]
        def walk(text,cuts):
            pos,mode,spin,feed={},None,False,None
            for line in text.splitlines():
                code=line.split('(')[0].split()
                for w in code:
                    if w in ('G0','G1'):mode=w
                    if w[0]=='F':feed=w
                if 'M3' in code:spin=True
                if 'M5' in code:spin=False
                if 'M0' in code:
                    self.assertGreaterEqual(pos['Z'],10)
                    self.assertFalse(spin)
                axes={w[0]:float(w[1:]) for w in code if w[0] in 'XYZ'}
                old=dict(pos);pos.update(axes)
                if 'X' in axes:cuts.append((mode,feed if mode=='G1' else None,spin,old.get('Z'),dict(pos)))
        walk(source,want);walk(out,cuts)
        self.assertEqual(cuts,want)
