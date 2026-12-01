import itertools
import unittest
from examples.heap_updates import abstract_heap, store


class HeapUpdateTests(unittest.TestCase):
    def test_summary_singleton_target_keeps_untouched_object(self):
        before = {'a1': 0, 'a2': 0}
        mapping = {'a1': 'A', 'a2': 'A'}
        abstract = abstract_heap(before, mapping)
        after = {**before, 'a1': 1}
        expected = abstract_heap(after, mapping)
        result = store(abstract, {'A'}, {1})
        self.assertEqual(result.kind, 'weak')
        self.assertEqual(result.contents, expected)
        self.assertNotEqual({'A': frozenset({1})}, expected)

    def test_unique_target_removes_old_contents(self):
        result = store({'A': {2, 5}, 'B': {9}}, {'A'}, {8}, {'A', 'B'})
        self.assertEqual(result.kind, 'strong')
        self.assertEqual(result.contents, {'A': {8}, 'B': {9}})

    def test_uncertain_target_requires_weak_update(self):
        result = store({'A': {3}, 'B': {4}}, {'A', 'B'}, {6}, {'A', 'B'})
        self.assertEqual(result.kind, 'weak')
        self.assertEqual(result.contents, {'A': {3, 6}, 'B': {4, 6}})

    def test_small_concrete_stores_are_covered(self):
        # Check both precise and summarized object abstractions and both exact
        # and overapproximated target sets. Singleton metadata follows the map.
        for mapping in ({'a': 'A', 'b': 'B'}, {'a': 'A', 'b': 'A'}):
            names = set(mapping.values())
            unique = {a for a in names if list(mapping.values()).count(a) == 1}
            for left, right, new in itertools.product(range(-1, 2), repeat=3):
                before = {'a': left, 'b': right}
                abstract = abstract_heap(before, mapping)
                for chosen in before:
                    for targets in ({mapping[chosen]}, names):
                        result = store(abstract, targets, {new}, unique)
                        concrete_after = {**before, chosen: new}
                        for cell, values in abstract_heap(concrete_after, mapping).items():
                            self.assertLessEqual(values, result.contents[cell])

    def test_unknown_or_empty_normal_target_rejected(self):
        with self.assertRaises(ValueError):
            store({'A': {0}}, set(), {1})
        with self.assertRaises(ValueError):
            store({'A': {0}}, {'missing'}, {1})
        with self.assertRaises(ValueError):
            store({'A': {0}}, {'A'}, {1}, {'missing'})

    def test_input_heap_unchanged(self):
        heap = {'A': {0}}
        result = store(heap, {'A'}, {1}, {'A'})
        self.assertEqual(heap, {'A': {0}})
        self.assertEqual(result.contents['A'], {1})


if __name__ == '__main__':
    unittest.main()
