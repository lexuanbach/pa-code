import unittest
from examples.difference_bounds import top, close, constrain, contains, forget, assign_offset, join


class DifferenceBoundTests(unittest.TestCase):
    def test_invalid_indices_fail_explicitly(self):
        for bad in (-1, 3, 99, True, False, 1.0, '1', None):
            for operation in (lambda: constrain(top(3), bad, 0, 1),
                              lambda: constrain(top(3), 0, bad, 1),
                              lambda: forget(top(3), bad),
                              lambda: assign_offset(top(3), bad, 1, 2),
                              lambda: assign_offset(top(3), 1, bad, 2)):
                with self.subTest(index=bad), self.assertRaises(ValueError):
                    operation()
        for operation in (lambda: forget(top(3), 0),
                          lambda: assign_offset(top(3), 0, 1, 0)):
            with self.assertRaises(ValueError): operation()
        self.assertEqual(assign_offset(top(3), 1, 0, 7)[1][0], 7)

    def test_dimension_and_bound_contract(self):
        for size in (0, -1, True, 2.0):
            with self.assertRaises(ValueError): top(size)
        for bound in (True, 1.5, float('-inf'), float('nan')):
            with self.assertRaises(ValueError): constrain(top(2), 1, 0, bound)
        self.assertIsNone(assign_offset(None, 1, 0, 2))
        self.assertIsNone(forget(None, 1))
        with self.assertRaises(ValueError): assign_offset(None, True, 0, 2)

    def body(self):
        d = top(3)
        for i, j, c in [(0, 1, 0), (0, 2, 0), (2, 0, 6), (1, 2, -1)]:
            d = constrain(d, i, j, c)
        return d

    def test_body_closure_table(self):
        self.assertEqual(self.body(), ((0, 0, -1), (5, 0, -1), (6, 6, 0)))
        for i in range(-2, 9):
            for n in range(-2, 9):
                self.assertEqual(contains(self.body(), [0, i, n]), 0 <= i < n <= 6)

    def test_negative_cycle(self):
        d = constrain(top(3), 1, 2, 1)
        self.assertIsNone(constrain(d, 2, 1, -2))

    def test_projection_retains_transitive_bound(self):
        d = [list(row) for row in top(4)]
        d[1][3], d[3][2] = 2, 3
        projected = forget(d, 3)
        self.assertEqual(projected[1][2], 5)

    def test_copy_offset_against_concrete_updates(self):
        d = self.body()
        for target, source, offset in [(1, 1, 2), (1, 2, -1), (2, 0, 4)]:
            output = assign_offset(d, target, source, offset)
            for i in range(7):
                for n in range(7):
                    values = [0, i, n]
                    if contains(d, values):
                        updated = values.copy()
                        updated[target] = values[source] + offset
                        self.assertTrue(contains(output, updated))

    def test_huge_integer_with_unbounded_matrix(self):
        huge = 10 ** 1000
        d = constrain(top(2), 1, 0, huge)
        self.assertEqual(d[1][0], huge)
        shifted = assign_offset(d, 1, 1, huge)
        self.assertEqual(shifted[1][0], 2 * huge)

    def test_join_contains_both_inputs(self):
        a = self.body()
        b = assign_offset(a, 1, 1, 3)
        merged = join(a, b)
        for i in range(-2, 11):
            for n in range(-2, 9):
                if contains(a, [0, i, n]) or contains(b, [0, i, n]):
                    self.assertTrue(contains(merged, [0, i, n]))
        self.assertEqual(close(merged), merged)


if __name__ == '__main__':
    unittest.main()
