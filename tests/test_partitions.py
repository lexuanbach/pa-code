import unittest
from examples.intervals import TOP, interval
from examples.partitions import (split, guard, assign, collapse, coarsen,
                                 contains, request_partitions, request_warnings)


class PartitionTests(unittest.TestCase):
    def test_request_precision_and_real_failure(self):
        two = request_partitions()
        three = request_partitions(True)
        self.assertEqual(request_warnings(collapse(two)), (True, False))
        self.assertEqual(request_warnings(two), (True, False))
        self.assertEqual(request_warnings(three), (False, False))
        reset = assign(three, 'mode', 0)
        self.assertEqual(request_warnings(reset), (True, False))
        self.assertTrue(contains(reset, {'mode': 0, 'length': 9}))

    def test_historical_key_does_not_reapply_guard(self):
        old = {(): {'x': interval(-3, -1)}}
        divided = split(old, 'negative', ('<', 'x', 0))
        new = assign(divided, 'x', ('+', 'x', 10))
        self.assertEqual(next(iter(new.values()))['x'], interval(7, 9))
        self.assertTrue(contains(new, {'x': 8}))
        self.assertFalse(guard(new, ('<', 'x', 0)))

    def test_split_and_merge_cover_concrete_states(self):
        original = {(): {'x': interval(-8, 8), 'y': interval(-2, 3)}}
        divided = split(original, 'eq', ('==', 'x', 'y'))
        merged = collapse(divided)
        for x in range(-8, 9):
            for y in range(-2, 4):
                self.assertTrue(contains(divided, {'x': x, 'y': y}))
                self.assertTrue(contains(merged, {'x': x, 'y': y}))

    def test_request_covers_all_sampled_accepted_inputs(self):
        for parts in (request_partitions(), request_partitions(True)):
            for mode in range(-3, 4):
                for length in range(0, 5 if mode == 0 else 10):
                    self.assertTrue(contains(parts, {'mode': mode, 'length': length}))

    def test_coarsening_introduces_gap(self):
        parts = {('a',): {'x': interval(0, 2)}, ('b',): {'x': interval(8, 10)}}
        self.assertFalse(contains(parts, {'x': 5}))
        self.assertTrue(contains(collapse(parts), {'x': 5}))
        with self.assertRaises(KeyError):
            coarsen(parts, {('a',): ()})

    def test_unsupported_syntax_even_if_unreachable(self):
        with self.assertRaises(ValueError):
            assign({}, 'x', ('/', 1, 0))
        with self.assertRaises(ValueError):
            guard({}, ('mystery', 1, 2))


if __name__ == '__main__':
    unittest.main()
