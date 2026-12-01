import unittest
from examples.summary_relations import (ZERO, apply, compose, encode, identity,
                                       relay_problem, solve, subsets)


class SummaryTests(unittest.TestCase):
    def test_singleton_encoding_matches_transfer_on_every_input(self):
        domain, copy, source, _ = relay_problem()
        for s in subsets(domain):
            expected = (s - {'y'}) | ({'y'} if 'x' in s else set())
            self.assertEqual(apply(copy, s), expected)
            self.assertEqual(apply(source, s), s | {'x'})
            self.assertEqual(apply(compose(source, copy), s), (s - {'y'}) | {'x', 'y'})

    def test_generated_fact_and_return_marker_have_different_roles(self):
        domain = {'x'}
        no_facts = encode(domain, lambda s: set())
        self.assertEqual(apply(no_facts, {'x'}), frozenset())
        self.assertIsNone(apply(frozenset(), {'x'}))
        self.assertIn((ZERO, ZERO), no_facts)

    def test_non_distributive_joint_dependency_is_rejected(self):
        with self.assertRaises(ValueError):
            encode({'a', 'b', 'c'}, lambda s: {'c'} if {'a', 'b'} <= s else set())
        valid = encode({'a', 'b', 'c'}, lambda s: {'c'} if {'a', 'b'} & s else set())
        self.assertEqual(apply(valid, {'a', 'b'}), {'c'})

    def test_recursive_closure_matches_unfoldings(self):
        domain, copy, source, procedures = relay_problem()
        result = solve(procedures, domain)
        self.assertEqual(result.status, 'converged')
        self.assertEqual(result.rounds, 3)
        accumulated = frozenset()
        prefix = identity(domain)
        for depth in range(1, 8):
            accumulated |= compose(prefix, copy)
            prefix = compose(prefix, source)
            if depth >= 2:
                self.assertEqual(accumulated, result.summaries['relay'])
        self.assertEqual(apply(result.summaries['relay'], set()), {'x', 'y'})
        self.assertEqual(apply(result.summaries['relay'], {'z'}), {'x', 'y', 'z'})

    def test_no_base_case_has_no_normal_return(self):
        domain, _, source, _ = relay_problem()
        result = solve({'forever': [[('flow', source), ('call', 'forever')]]}, domain)
        self.assertEqual(result.status, 'converged')
        self.assertIsNone(apply(result.summaries['forever'], set()))

    def test_mutual_recursion_and_budget_status(self):
        domain = {'x'}
        clean = encode(domain, lambda s: set())
        procedures = {'a': [[('call', 'b')]],
                      'b': [[('flow', clean)], [('call', 'a')]]}
        partial = solve(procedures, domain, max_rounds=1)
        self.assertEqual(partial.status, 'budget')
        final = solve(procedures, domain)
        self.assertEqual(final.status, 'converged')
        self.assertEqual(apply(final.summaries['a'], {'x'}), set())
        self.assertEqual(apply(final.summaries['b'], {'x'}), set())

    def test_unknown_callee_rejected_before_iteration(self):
        with self.assertRaises(ValueError):
            solve({'a': [[('call', 'missing')]]}, {'x'}, max_rounds=0)


if __name__ == '__main__':
    unittest.main()
