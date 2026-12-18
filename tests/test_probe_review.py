import unittest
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
