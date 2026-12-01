import itertools
import random
import unittest
from examples.points_to import solve, indirect_write_problem


class PointsToTests(unittest.TestCase):
    def test_indirect_write_table_and_constraint_orders(self):
        locations, constraints = indirect_write_problem()
        expected = {'a': set(), 'b': set(), 'p': {'a', 'b'},
                    'q': {'b'}, 'r': {'p'}, 's': {'a', 'b'}}
        for order in itertools.permutations(constraints):
            result = solve(locations, order)
            self.assertEqual(result.status, 'converged')
            self.assertEqual(result.points, expected)
            self.assertEqual(result.inserted_edges, 6)

    def test_delayed_load_revisits_existing_contents(self):
        result = solve(set('abpqr'), [('load', 'r', 'p'), ('copy', 'p', 'q'),
                                    ('addr', 'q', 'a'), ('addr', 'a', 'b')])
        self.assertEqual(result.status, 'converged')
        self.assertEqual(result.points['r'], {'b'})
        self.assertGreater(result.rounds, 1)

    def test_store_updates_every_possible_target(self):
        result = solve(set('abcdpq'), [('store', 'p', 'q')],
                       seeds={'p': {'a', 'b'}, 'q': {'c', 'd'}})
        self.assertEqual(result.points['a'], {'c', 'd'})
        self.assertEqual(result.points['b'], {'c', 'd'})

    def test_budget_is_not_a_no_alias_proof(self):
        result = solve(set('apq'), [('copy', 'p', 'q'), ('addr', 'q', 'a')],
                       max_rounds=1)
        self.assertEqual(result.status, 'budget')
        self.assertEqual(result.points['p'], set())
        final = solve(set('apq'), [('copy', 'p', 'q'), ('addr', 'q', 'a')])
        self.assertEqual(final.points['p'], {'a'})

    def test_random_small_program_prefixes_are_covered(self):
        # Independent concrete execution. Null is None; a null dereference
        # stops the execution with an error and has no subsequent memory.
        rng = random.Random(1701)
        names = list('abcd')
        for _ in range(150):
            program = [('addr', rng.choice(names), rng.choice(names))]
            program += [(rng.choice(['addr', 'copy', 'load', 'store']),
                         rng.choice(names), rng.choice(names)) for _ in range(12)]
            result = solve(names, program)
            self.assertEqual(result.status, 'converged')
            memory = dict.fromkeys(names)
            for op, p, q in program:
                if op == 'addr':
                    memory[p] = q
                elif op == 'copy':
                    memory[p] = memory[q]
                elif op == 'load':
                    if memory[q] is None:
                        break
                    memory[p] = memory[memory[q]]
                else:
                    if memory[p] is None:
                        break
                    memory[memory[p]] = memory[q]
                for cell, target in memory.items():
                    if target is not None:
                        self.assertIn(target, result.points[cell])

    def test_initial_edges_and_rejected_unknowns(self):
        result = solve({'p', 'a'}, [], seeds={'p': {'a'}})
        self.assertEqual(result.status, 'converged')
        self.assertEqual(result.points['p'], {'a'})
        with self.assertRaises(ValueError):
            solve({'p'}, [('addr', 'p', 'missing')], max_rounds=0)
        with self.assertRaises(ValueError):
            solve({'p'}, [], seeds={'p': {'missing'}})


if __name__ == '__main__':
    unittest.main()
