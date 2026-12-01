"""Independent finite-path meanings, without calling transfer/solver helpers."""
import itertools
import unittest
from examples.classical import analyze


def paths(graph, node):
    if not graph[node]:
        yield (node,)
    for successor in graph[node]:
        for suffix in paths(graph, successor):
            yield (node,) + suffix


def reaching_oracle(graph, definitions):
    before = {n: set() for n in graph}
    after = {n: set() for n in graph}
    for path in paths(graph, 0):
        last = {}
        for node in path:
            before[node].update(last.values())
            if node in definitions:
                last[definitions[node]] = node
            after[node].update(last.values())
    return before, after


def anticipation_oracle(graph, evaluations, writes, expressions):
    def encountered(expression, continuation):
        operands = expressions[expression]
        for node in continuation:
            if expression in evaluations.get(node, ()):
                return True  # Evaluation precedes the assignment at this node.
            if writes.get(node) in operands:
                return False
        return False
    before, after = {}, {}
    for node in graph:
        continuations = list(paths(graph, node))
        before[node] = {e for e in expressions if all(encountered(e, p) for p in continuations)}
        after[node] = {e for e in expressions if all(encountered(e, p[1:]) for p in continuations)}
    return before, after


class ClassicalPathTests(unittest.TestCase):
    graphs = ({0: (1,), 1: (2,), 2: ()},
              {0: (1, 2), 1: (3,), 2: (3,), 3: ()},
              {0: (1, 2), 1: (3,), 2: (), 3: ()},
              {0: (1, 2), 1: (2, 3), 2: (3,), 3: (4,), 4: ()})

    def test_reaching_definitions_all_maps_and_node_orders(self):
        for graph in self.graphs:
            definitions = {n: ('x' if n % 2 else 'y') for n in graph if n != 0}
            expected = reaching_oracle(graph, definitions)
            gen = {n: {n} for n in definitions}
            kill = {n: {m for m in definitions if m != n and definitions[m] == var}
                    for n, var in definitions.items()}
            for order in itertools.permutations(graph):
                result, before, after = analyze({n: graph[n] for n in order}, 0, gen, kill)
                self.assertEqual(result.status, 'converged')
                self.assertEqual((before, after), expected)

    def test_anticipation_all_maps_and_node_orders(self):
        expressions = {'a+b': {'a', 'b'}, 'a+1': {'a'}}
        for graph in self.graphs:
            for both_arms in (False, True):
                evaluations = {1: {'a+b'}, 3: {'a+1'}}
                if both_arms: evaluations[2] = {'a+b'}
                writes = {2: 'a', 3: 'a'}
                expected = anticipation_oracle(graph, evaluations, writes, expressions)
                kill = {n: {e for e, operands in expressions.items() if writes.get(n) in operands}
                        for n in graph}
                for order in itertools.permutations(graph):
                    result, before, after = analyze({n: graph[n] for n in order}, 0,
                        evaluations, kill, direction='backward', must=True, universe=expressions)
                    self.assertEqual(result.status, 'converged')
                    self.assertEqual((before, after), expected)

    def test_circular_must_fact_does_not_prove_eventual_evaluation(self):
        graph = {0: (1,), 1: (1, 2), 2: (3,), 3: ()}
        _, before, after = analyze(graph, 0, {2: {'a+b'}}, {}, direction='backward',
                                   must=True, universe={'a+b'})
        self.assertEqual(before[1], {'a+b'})
        self.assertEqual(after[1], {'a+b'})
        # The infinite continuation 1,1,... takes real graph edges and never
        # reaches the only evaluation, node 2. No finite-path oracle is used here.
        self.assertIn(1, graph[1])
