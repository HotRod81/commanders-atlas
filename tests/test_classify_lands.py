import unittest
from classify_lands import classify

class ClassificationTests(unittest.TestCase):
    def setUp(self):
        self.registry = {'language': 'en', 'cycles': [
            {'id': 'shock', 'name': 'Shock', 'status': 'approved',
             'members': [{'name': 'A', 'oracle_id': 'a'}]},
            {'id': 'dual', 'name': 'Dual', 'status': 'approved',
             'members': [{'name': 'A', 'oracle_id': 'a'}, {'name': 'Missing', 'oracle_id': 'z'}]},
            {'id': 'pending', 'name': 'Pending', 'status': 'pending_review',
             'members': [{'name': 'B', 'oracle_id': 'b'}]},
        ]}
        self.lands = [{'id': 'a', 'name': 'A', 'cycle_ids': ['old']},
                      {'id': 'b', 'name': 'B'}]

    def test_classification_and_no_mutation(self):
        output, report = classify(self.lands, self.registry)
        self.assertEqual(output[0]['cycle_ids'], ['dual', 'shock'])
        self.assertEqual(output[1]['cycle_ids'], [])
        self.assertEqual(self.lands[0]['cycle_ids'], ['old'])
        self.assertEqual(report['counts']['classified_land_identities'], 1)
        self.assertEqual(report['counts']['unclassified_land_identities'], 1)
        self.assertEqual(report['registry_oracle_ids_not_in_import'], ['z'])

    def test_duplicate_land_rejected(self):
        with self.assertRaises(ValueError):
            classify(self.lands + [self.lands[0]], self.registry)

    def test_duplicate_cycle_rejected(self):
        with self.assertRaises(ValueError):
            classify(self.lands, {'language': 'en', 'cycles': self.registry['cycles'][:1] * 2})

if __name__ == '__main__':
    unittest.main()
