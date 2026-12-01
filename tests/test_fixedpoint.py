import unittest
from examples.fixedpoint import solve, postfixed, reachability_equations


class FixedPointTests(unittest.TestCase):
    def run_sets(self, equations, dependencies, limit=100):
        return solve(equations, dependencies, frozenset(),
                     lambda a, b: a | b, lambda a, b: a <= b, limit)

    def test_graph_cycle_and_disconnected_node(self):
        graph = {'a': ('b',), 'b': ('c',), 'c': ('b', 'd'),
                 'd': (), 'e': ('e',)}
        eq, deps = reachability_equations(graph, 'a')
        r = self.run_sets(eq, deps)
        self.assertEqual(r.status, 'converged')
        self.assertEqual(r.values['reachable'], frozenset('abcd'))

    def test_backward_dependency_rescheduled(self):
        eq = {'use': lambda v: v['definition'],
              'definition': lambda v: frozenset({'d'})}
        deps = {'use': (), 'definition': ('use',)}
        r = self.run_sets(eq, deps)
        self.assertEqual(r.values['use'], frozenset({'d'}))
        self.assertEqual(r.status, 'converged')

    def test_missing_dependency_fails_audit(self):
        eq = {'use': lambda v: v['definition'],
              'definition': lambda v: frozenset({'d'})}
        r = self.run_sets(eq, {'use': (), 'definition': ()})
        self.assertEqual(r.status, 'invalid')

    def test_non_strict_generator_scheduled(self):
        r = self.run_sets({'a': lambda v: frozenset({'fact'})}, {'a': ()})
        self.assertEqual(r.values['a'], frozenset({'fact'}))

    def test_budget_is_not_convergence(self):
        eq, deps = reachability_equations({'a': ('b',), 'b': ()}, 'a')
        r = self.run_sets(eq, deps, limit=1)
        self.assertEqual(r.status, 'budget')
        self.assertFalse(postfixed(eq, r.values, lambda a, b: a <= b))

    def test_reverse_inclusion_domain(self):
        universe = frozenset({'x', 'y'})
        eq = {'a': lambda v: frozenset({'x'}), 'b': lambda v: v['a']}
        r = solve(eq, {'a': ('b',), 'b': ()}, universe,
                  lambda a, b: a & b, lambda a, b: a >= b)
        self.assertEqual(r.status, 'converged')
        self.assertEqual(r.values['b'], frozenset({'x'}))


if __name__ == '__main__':
    unittest.main()
