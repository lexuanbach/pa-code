import unittest
from examples.modelchecking import (reachability, eventual_goal, bounded_bad,
                                    abstract_graph, occupancy)


class ModelCheckingTests(unittest.TestCase):
    def test_safe_closure_and_shortest_overflow_trace(self):
        good = reachability(occupancy(), {0}, set())
        self.assertEqual(good.status, 'safe')
        self.assertEqual(good.visited, {0, 1, 2})
        graph = occupancy(True)
        bad = reachability(graph, {0}, {3})
        self.assertEqual(bad.status, 'unsafe')
        self.assertEqual(bad.path, (0, 1, 2, 3))
        self.assertTrue(all(b in graph[a] for a, b in zip(bad.path, bad.path[1:])))
        self.assertEqual(bounded_bad(graph, {0}, {3}, 2), set())
        self.assertEqual(bounded_bad(graph, {0}, {3}, 3), {3})

    def test_initial_error_and_short_deadlock_survive_larger_bounds(self):
        graph = {'start': ('error',), 'error': ()}
        self.assertEqual(reachability(graph, {'error'}, {'error'}).path, ('error',))
        self.assertEqual(bounded_bad(graph, {'error'}, {'error'}, 0), {'error'})
        self.assertEqual(bounded_bad(graph, {'start'}, {'error'}, 3), {'error'})

    def test_state_budget_keeps_incomplete_status(self):
        result = reachability(occupancy(), {0}, set(), max_states=1)
        self.assertEqual(result.status, 'incomplete')
        self.assertEqual(result.processed, 1)
        self.assertEqual(result.visited, {0, 1})
        self.assertEqual(reachability(occupancy(), {0}, set(), max_states=0).status, 'incomplete')

    def test_eventual_goal_distinguishes_waiting_cycle(self):
        graph = {'Requested': ('Waiting',), 'Waiting': ('Waiting', 'Granted'), 'Granted': ()}
        self.assertEqual(eventual_goal(graph, {'Granted'}), {'Granted'})
        graph['Waiting'] = ('Granted',)
        self.assertEqual(eventual_goal(graph, {'Granted'}), set(graph))
        self.assertEqual(eventual_goal({'dead': ()}, set()), set())
        self.assertEqual(eventual_goal({'done': ()}, {'done'}), {'done'})

    def test_spurious_composition_removed_by_refinement(self):
        concrete = {'s': ('a',), 'a': ('a',), 'b': ('e',), 'e': ('e',)}
        self.assertEqual(reachability(concrete, {'s'}, {'e'}).status, 'safe')
        coarse = {'s': 's', 'a': 'A', 'b': 'A', 'e': 'e'}
        graph, initial, bad = abstract_graph(concrete, {'s'}, {'e'}, coarse)
        self.assertEqual(reachability(graph, initial, bad).path, ('s', 'A', 'e'))
        refined = {s: s for s in concrete}
        graph, initial, bad = abstract_graph(concrete, {'s'}, {'e'}, refined)
        self.assertEqual(reachability(graph, initial, bad).status, 'safe')

    def test_possibly_bad_is_existential_over_class(self):
        concrete = {'good': (), 'bad': ()}
        graph, initial, bad = abstract_graph(concrete, {'good'}, {'bad'},
                                            {'good': 'merged', 'bad': 'merged'})
        self.assertEqual(bad, {'merged'})
        self.assertEqual(reachability(graph, initial, bad).status, 'unsafe')

    def test_undeclared_targets_and_missing_partition_are_rejected(self):
        with self.assertRaises(ValueError):
            reachability({0: (1,)}, {0}, set())
        with self.assertRaises(ValueError):
            reachability({0: ()}, {1}, set())
        with self.assertRaises(ValueError):
            abstract_graph({0: (), 1: ()}, {0}, {1}, {0: 'a'})


if __name__ == '__main__':
    unittest.main()
