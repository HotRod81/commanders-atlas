import copy
import unittest
from match_land_cycles import match, normalize

class MatchingTests(unittest.TestCase):
    def test_exact_and_unmatched(self):
        registry = {'language':'en','cycles':[{'id':'shock','members':[
            {'name':'Steam Vents','oracle_id':None},{'name':'Unknown Land','oracle_id':None}]}]}
        lands = [{'id':'oracle-1','name':'Steam Vents','card_faces':[]}]
        updated, results = match(copy.deepcopy(registry), lands)
        self.assertEqual(updated['cycles'][0]['members'][0]['oracle_id'], 'oracle-1')
        self.assertEqual(len(results['unmatched']),1)
    def test_ambiguous_and_conflict(self):
        registry={'language':'en','cycles':[{'id':'x','members':[
            {'name':'Same','oracle_id':None},{'name':'Other','oracle_id':'old'}]}]}
        lands=[{'id':'a','name':'Same'},{'id':'b','name':'Same'}, {'id':'new','name':'Other'}]
        updated, results=match(registry,lands)
        self.assertEqual(len(results['ambiguous']),1)
        self.assertEqual(len(results['conflicts']),1)
        self.assertEqual(updated['cycles'][0]['members'][0]['oracle_id'],None)
    def test_face_name(self):
        registry={'language':'en','cycles':[{'id':'x','members':[{'name':'Back Land'}]}]}
        lands=[{'id':'a','name':'Front Spell // Back Land','card_faces':[{'name':'Front Spell'},{'name':'Back Land'}]}]
        _,results=match(registry,lands)
        self.assertEqual(len(results['matched']),1)
    def test_typography(self):
        self.assertEqual(normalize('Jetmir\u2019s Garden'),normalize("Jetmir's Garden"))

if __name__=='__main__':unittest.main()
