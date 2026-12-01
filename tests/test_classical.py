import unittest
from examples.classical import analyze


class ClassicalTests(unittest.TestCase):
    graph = {1: (2,), 2: (3,), 3: (4, 7), 4: (5,),
             5: (6,), 6: (3,), 7: ()}
    definitions = {1: {'x'}, 2: {'y'}, 4: {'z'}, 5: {'a'},
                   6: {'x'}, 7: {'r'}}

    def test_liveness_table(self):
        uses = {2: {'a', 'b'}, 3: {'x', 'n'}, 4: {'a', 'b'},
                5: {'a'}, 6: {'x'}, 7: {'a', 'b'}}
        result, before, after = analyze(self.graph, 1, uses, self.definitions,
                                       {'r'}, direction='backward')
        self.assertEqual(result.status, 'converged')
        self.assertEqual(before[1], frozenset({'a', 'b', 'n'}))
        for n in range(2, 7):
            self.assertEqual(before[n], frozenset({'a', 'b', 'x', 'n'}))
        self.assertEqual(before[7], frozenset({'a', 'b'}))
        self.assertEqual(after[7], frozenset({'r'}))
        self.assertNotIn('y', after[2])
        self.assertNotIn('z', after[4])

    def test_availability_killed_on_backedge(self):
        gen = {2: {'a+b'}, 4: {'a+b'}, 7: {'a+b'}}
        result, before, after = analyze(self.graph, 1, gen, {5: {'a+b'}},
                                       must=True, universe={'a+b'})
        self.assertEqual(result.status, 'converged')
        self.assertEqual(before[3], frozenset())
        self.assertEqual(before[5], frozenset({'a+b'}))
        self.assertEqual(before[7], frozenset())
        self.assertEqual(after[7], frozenset({'a+b'}))

    def test_availability_survives_without_kill(self):
        gen = {2: {'a+b'}, 4: {'a+b'}, 7: {'a+b'}}
        result, before, after = analyze(self.graph, 1, gen, {},
                                       must=True, universe={'a+b'})
        self.assertEqual(before[3], frozenset({'a+b'}))
        self.assertEqual(before[7], frozenset({'a+b'}))

    def test_self_update_keeps_incoming_use_live(self):
        r, before, after = analyze({1: ()}, 1, {1: {'x'}}, {1: {'x'}},
                                    direction='backward')
        self.assertEqual(before[1], frozenset({'x'}))
        self.assertEqual(after[1], frozenset())


if __name__ == '__main__':
    unittest.main()
