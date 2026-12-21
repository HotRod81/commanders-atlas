import unittest
from detect_new_cycles import detect

class DetectionTests(unittest.TestCase):
    def setUp(self):
        self.lands = [{'id': 'old', 'name': 'Old', 'cycle_ids': ['shock']},
                      {'id': 'a', 'name': 'A', 'cycle_ids': []},
                      {'id': 'b', 'name': 'B', 'cycle_ids': []},
                      {'id': 'c', 'name': 'C', 'cycle_ids': []}]
        self.printings = [{'id': f'p{i}', 'land_ids': [i], 'lang': 'en',
                           'set': 'abc', 'released_at': '2026-01-01'} for i in ['a','b','c']]

    def test_initial_baseline_has_no_alerts(self):
        state, report = detect(self.lands, self.printings)
        self.assertEqual(report['mode'], 'baseline_initialized')
        self.assertEqual(report['candidates'], [])
        self.assertEqual(len(state['known_oracle_ids']), 4)

    def test_incremental_candidates(self):
        prior = {'version': 1, 'language': 'en', 'known_oracle_ids': ['old']}
        state, report = detect(self.lands, self.printings, prior)
        self.assertEqual(report['new_unclassified_count'], 3)
        self.assertEqual(len(report['candidates']), 1)
        self.assertEqual(report['candidates'][0]['set'], 'abc')
        state2, report2 = detect(self.lands, self.printings, state)
        self.assertEqual(report2['candidates'], [])

    def test_no_candidate_for_small_group(self):
        prior = {'version': 1, 'language': 'en', 'known_oracle_ids': ['old']}
        _, report = detect(self.lands[:3], self.printings, prior)
        self.assertEqual(report['candidates'], [])

    def test_non_english_printing_ignored(self):
        prior = {'version': 1, 'language': 'en', 'known_oracle_ids': ['old']}
        prints = [{**p, 'lang': 'ja'} for p in self.printings]
        _, report = detect(self.lands, prints, prior)
        self.assertEqual(report['candidates'], [])

if __name__ == '__main__':
    unittest.main()
