"""Bords et coins de la grille : contrôlés, sans accuser une surface saine."""
import isolation
import unittest
from unda.probe_review import EDGE_TOLERANCE_MM, suspects

XS = [6+10*i for i in range(10)]+[102]
YS = [-88+10*i for i in range(9)]+[-1]


def board(f=lambda x, y: 0):
    return {(x, y): f(x, y) for x in XS for y in YS}


BORDER = [(x, y) for x in XS for y in YS if x in (XS[0], XS[-1]) or y in (YS[0], YS[-1])]


class Edges(unittest.TestCase):
    def test_every_border_node_is_checked(self):
        self.assertEqual(len(BORDER), 38)
        for base in (board(), board(lambda x, y: .004*x-.003*y)):
            for node in BORDER:
                for error in (-.5, -.15, .15):
                    values = dict(base)
                    values[node] += error
                    self.assertIn(node, suspects(values), (node, error))

    def test_tilted_and_bowed_boards_stay_clean(self):
        self.assertEqual(suspects(board(lambda x, y: .006*x-.004*y)), {})
        self.assertEqual(suspects(board(lambda x, y: .3*(((x-54)/48)**2+((y+44)/44)**2))), {})

    def test_small_noise_is_accepted(self):
        values = board()
        values[XS[0], YS[0]] = -EDGE_TOLERANCE_MM
        self.assertEqual(suspects(values), {})
