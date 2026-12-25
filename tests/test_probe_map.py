import isolation
import unittest
import xml.etree.ElementTree as ET
from unda import core, preferences, style
from unda.probe_map import ProbeMap

GRID = dict(minX=6, maxX=102, minY=-88, maxY=-1, stepResolution=10)
WORDS = ('a', 'b & c', 'd')


class MapTest(unittest.TestCase):
    def setUp(self):
        self.map = ProbeMap()
        self.map.load(GRID)
        self.nx, self.ny = core.shape(GRID)

    def nodes(self):
        for j in range(self.ny):
            for i in range(self.nx):
                yield (i, j), (min(102, 6+10*i), min(-1, -88+10*j))

    def test_every_node_including_short_last_step(self):
        for expected, point in self.nodes():
            self.assertEqual(self.map.node(*point), expected)

    def test_new_scan_clears_previous_points(self):
        self.map.measure(6, -88, 1)
        self.map.measure(16, -88, 2)
        self.map.flag([(16, -88)])
        self.map.measure(6, -88, 1)
        self.assertEqual((self.map.measured, self.map.suspects), ({(0, 0)}, set()))

    def test_drawing_is_valid_in_both_themes_and_every_size(self):
        big = dict(GRID, minX=0, maxX=600, minY=0, maxY=600)
        for settings in (None, GRID, big):
            self.map.load(settings)
            for light in (True, False):
                ET.fromstring(self.map.svg(style.tokens(light), WORDS, 1.3))

    def test_suspect_replaces_measured_mark(self):
        t = style.tokens(False)
        for n, (_, point) in enumerate(self.nodes(), 1):
            self.map.measure(*point, n)
        clean = self.map.svg(t, WORDS).count(t['bad'])
        self.map.flag([(36, -58)])
        self.assertEqual(self.map.svg(t, WORDS).count(t['bad']), clean+1)


class ThemeTest(unittest.TestCase):
    def test_contrast_of_text_tokens(self):
        def lum(c):
            v = [int(c[i:i+2], 16)/255 for i in (1, 3, 5)]
            v = [x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4 for x in v]
            return .2126*v[0]+.7152*v[1]+.0722*v[2]
        for t in (style.DARK, style.LIGHT):
            pairs = [(t[k], t[b]) for k in ('text', 'muted', 'ok', 'warn', 'bad') for b in ('bg', 'surface', 'alt')]
            for a, b in pairs+[(t['ink'], t['action'])]:
                high, low = sorted((lum(a), lum(b)), reverse=True)
                self.assertGreaterEqual((high+.05)/(low+.05), 7, (a, b))

    def test_monitoring_is_on_for_earlier_preferences(self):
        old = {k: v for k, v in preferences.DEFAULTS.items() if k != 'controls'}
        self.assertTrue(preferences.validate(old)['controls'])


if __name__ == '__main__':
    unittest.main()
