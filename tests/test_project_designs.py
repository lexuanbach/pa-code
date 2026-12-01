"""Protect the supplied worked designs, without claiming completed projects."""
import json
from pathlib import Path
import unittest
from examples.project_designs import checks, affected


class ProjectDesignTests(unittest.TestCase):
    def test_local_matrices_and_inclusion_outcomes(self):
        report = checks()
        dbm = report['dbm']
        self.assertEqual(dbm['header'], ((0, 0, 0), (6, 0, 0), (6, 6, 0)))
        self.assertEqual(dbm['body'][1][2], -1)
        self.assertEqual(dbm['after'][1][2], 0)
        self.assertEqual(dbm['after'][0][1], -1)
        self.assertEqual((dbm['exit'][1][2], dbm['exit'][2][1]), (0, 0))
        self.assertTrue(dbm['entry_included'])
        self.assertTrue(dbm['preservation_included'])
        self.assertFalse(dbm['increment_two_preserves_header'])
        self.assertEqual(dbm['increment_two_i_minus_n_bound'], 1)
        cached = json.loads(Path('examples/results/project-design-checks.json').read_text())
        self.assertEqual(json.loads(json.dumps(report)), cached)

    def test_dependency_direction_and_inlined_outcomes(self):
        result = checks()['invalidation']
        self.assertEqual(result['affected'], ['F', 'H', 'R'])
        self.assertEqual(result['reusable_unaffected'], ['G'])
        self.assertEqual((result['old_inline_status'], result['new_inline_status']), ('done', 'error'))
        users = {'H': ('F',), 'F': ('R',), 'G': ('R',), 'R': ()}
        self.assertEqual(affected({'R'}, users), {'R'})
        self.assertEqual(affected({'G'}, users), {'G', 'R'})
        self.assertEqual(affected({'H'}, {**users, 'R': ('F',)}), {'H', 'F', 'R'})
