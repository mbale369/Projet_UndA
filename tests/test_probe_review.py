import isolation
import unittest
import unda.probe_review as _review
from unda.probe_review import Review, suspects

class ReviewTest(unittest.TestCase):
    def test_isolated_spike_and_two_measured_confirmations(self):
        clean={(x,y): x*.001 for x in range(5) for y in range(5)}
        spike=dict(clean)
        spike[2,2]-=.15
        self.assertEqual(set(suspects(spike)),{(2,2)})
        review=Review()
        quality=dict(status='PASS',worst_nodes=[])
        self.assertEqual(review.evaluate(spike,quality)[0],'suspect')
        self.assertEqual(review.evaluate(clean,quality)[0],'repeat')
        displaced={p:z+.06 for p,z in clean.items()}
        self.assertEqual(review.evaluate(displaced,quality)[0],'unstable')
        self.assertEqual(review.evaluate(displaced,quality)[0],'confirmed')
        self.assertEqual(review.evaluate(clean,quality)[0],'accepted')

    def test_original_refusal_still_blocks(self):
        clean={(x,y):0.0 for x in range(4) for y in range(4)}
        self.assertEqual(Review().evaluate(clean,dict(status='FAIL',worst_nodes=[]))[0],'suspect')

    def test_one_suspect_between_two_clean_scans_is_tolerated(self):
        clean={(x,y): x*.001 for x in range(5) for y in range(5)}
        spike=dict(clean); spike[2,2]-=.15
        review=Review(); quality=dict(status='PASS',worst_nodes=[])
        self.assertEqual(review.evaluate(clean,quality)[0],'accepted')
        self.assertEqual(review.evaluate(spike,quality)[0],'suspect')
        self.assertEqual(review.evaluate(clean,quality)[0],'repeat')
        self.assertEqual(review.evaluate(clean,quality)[0],'confirmed')

    def test_two_suspects_between_scans_reset_confirmation(self):
        clean={(x,y): x*.001 for x in range(5) for y in range(5)}
        spike=dict(clean); spike[2,2]-=.15
        quality=dict(status='PASS',worst_nodes=[])
        review=Review()
        self.assertEqual(review.evaluate(clean,quality)[0],'accepted')
        self.assertEqual(review.evaluate(spike,quality)[0],'suspect')
        self.assertEqual(review.evaluate(spike,quality)[0],'suspect')
        self.assertEqual(review.evaluate(clean,quality)[0],'repeat')
        self.assertEqual(review.evaluate(clean,quality)[0],'confirmed')

class Tolerance006Test(unittest.TestCase):
    """Seuil de revue porté à 0,06 mm le 23 décembre 2026."""

    def test_threshold_is_six_hundredths(self):
        import unda.probe_review as review
        self.assertAlmostEqual(review.TOLERANCE_MM, 0.06)
        self.assertAlmostEqual(review.CONFIRMATION_TOLERANCE_MM, 0.04)

    def test_local_delta_00435_is_no_longer_refused(self):
        # Cas réel X76 Y-78 : écart 0,0435 mm, qui bloquait avec 0,04.
        values={(float(x),float(y)): 0.0 for x in range(4) for y in range(4)}
        values[(1.0,1.0)] = 0.0435
        # pas isolé aux bords, on vérifie la détection par la revue
        self.assertEqual(suspects(values), {})
        control=Review()
        quality=dict(status='PASS', worst_nodes=[])
        self.assertEqual(control.evaluate(values, quality)[0], 'accepted')

    def test_real_pikes_still_refused(self):
        for delta in (0.064, 0.084, 0.1025, 0.15):
            values={(float(x),float(y)): 0.0 for x in range(4) for y in range(4)}
            values[(1.0,1.0)] = delta
            with self.subTest(delta=delta):
                self.assertIn((1.0,1.0), suspects(values))
                self.assertEqual(Review().evaluate(values, dict(status='PASS', worst_nodes=[]))[0], 'suspect')
