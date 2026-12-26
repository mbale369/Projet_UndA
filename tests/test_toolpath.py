"""Toolpath view: valid SVG, geometry, translations. No screen needed."""
import ast
from pathlib import Path
import re
import unittest
from xml.dom.minidom import parseString
import isolation
from unda import grbl, sender, style, toolpath
from unda.gcode import Program
from unda.i18n import EN

TEXT = ('G21\nG90\nG54\nG0 X0 Y0\nG1 Z1 F100\nG1 Z-0.2 F20\nG1 X40 F60\nG2 X40 Y0 I5 J0 F60\nG1 Z5 F100\n'
        'G0 X10 Y-30\nG1 Z-2.5 F60\nG1 Z10 F100\nM2')


class ToolpathTest(unittest.TestCase):
    def setUp(self):
        self.program = Program(TEXT)
        self.scene = toolpath.Scene(self.program)

    def test_valid_svg_in_both_themes(self):
        for tokens in (style.DARK, style.LIGHT):
            for svg in (self.scene.base(tokens, ['a & b', 'c', 'd', 'e']), self.scene.done(tokens, self.program.lines),
                        self.scene.tool(tokens, (20, 0, -.2), True, .2, self.program.lines[6], self.program.lines[7:]),
                        self.scene.tool(tokens, (0, 0, 10), False)):
                parseString(svg)
                self.assertNotIn('nan', svg)
                self.assertFalse(set(re.findall(r'#[0-9a-f]{6}', svg))-set(tokens.values()))

    def test_cut_rapid_and_hole_are_separate(self):
        lines = self.program.lines
        self.assertGreater(self.scene._trace(lines, 'cut').count('L'), 10)
        self.assertEqual(self.scene._trace(lines, 'rapid').count('L'), 1)
        self.assertEqual(self.scene._trace(lines, 'hole').count('M'), 1)

    def test_everything_stays_in_the_picture(self):
        for size in (20, 90, 180):
            scene = toolpath.Scene(Program(f'G21\nG90\nG54\nG0 X0 Y0\nG1 Z10 F100\nG0 X{size} Y-{size}\nM2'))
            for x in (0, size):
                for y in (0, -size):
                    a, b = scene.at(x, y, 0)
                    self.assertTrue(20 < a < toolpath.GAUGE-14 and 60 < b < 380, (a, b))
            levels = [scene.level(z) for z in (10, 5, 0, -.2, -.5)]
            self.assertEqual(levels, sorted(levels))

    def test_every_sentence_has_an_english_version(self):
        texts = set(grbl.ERRORS.values()) | set(grbl.ALARMS.values()) | {t for pair in sender.FAULTS.values() for t in pair}
        root = Path(toolpath.__file__).parent
        for name in ('simulator', 'gcode', 'station', 'desk', 'machine', 'reader', 'home', 'driver'):
            tree = ast.parse((root/(name+'.py')).read_text())
            docs = {n.body[0].value.value for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef))
                    and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and getattr(node.func, 'id', '') in ('tr', 'ValueError', 'Refused') and node.args and isinstance(node.args[0], ast.Constant):
                    texts.add(node.args[0].value)
                if isinstance(node, ast.Assign) and node.targets[0].__class__ is ast.Name and node.targets[0].id in ('STATES', 'PAUSE', 'FAILURES', 'TASKS', 'GESTURES', 'WORKS', 'PORTS', 'NAMES'):
                    value = ast.literal_eval(node.value)
                    texts |= {v[0] if isinstance(v, tuple) else v for v in value.values()} if isinstance(value, dict) else {b for _, b in value}
                if name == 'home' and isinstance(node, ast.Constant) and isinstance(node.value, str) and re.search('[éèàêô’]| [a-z]+ ', node.value) and node.value not in docs:
                    texts.add(node.value)
                if name == 'home' and isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') in ('SETTINGS', 'AXES'):
                    texts |= set(ast.literal_eval(node.value).values())
                if name in ('reader', 'machine') and isinstance(node, ast.keyword) and node.arg == 'reason' and isinstance(node.value, ast.Constant):
                    texts.add(node.value.value)
                target = node.targets[0] if isinstance(node, ast.Assign) else None
                sentence = isinstance(target, ast.Attribute) and target.attr == 'notice' or isinstance(target, ast.Name) and target.id.isupper()
                if name == 'station' and sentence and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and node.value.value:
                    texts.add(node.value.value)
        self.assertEqual({t for t in texts-{'Pause', 'Play'} if t not in EN}, set())


if __name__ == '__main__':
    unittest.main()
