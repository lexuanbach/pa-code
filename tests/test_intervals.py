import unittest
from math import inf
from examples.intervals import Interval, interval, BOTTOM, TOP, evaluate


class IntervalTests(unittest.TestCase):
    def test_all_small_arithmetic_memberships(self):
        intervals = [Interval(l, u) for l in range(-3, 4) for u in range(l, 4)]
        for a in intervals:
            for b in intervals:
                add, sub, mul = a.add(b), a.sub(b), a.mul(b)
                for x in range(a.lo, a.hi + 1):
                    for y in range(b.lo, b.hi + 1):
                        self.assertTrue(add.contains(x + y))
                        self.assertTrue(sub.contains(x - y))
                        self.assertTrue(mul.contains(x * y))

    def test_square_preserves_repeated_operand(self):
        self.assertEqual(Interval(-3, 2).mul(Interval(-3, 2)), Interval(-6, 9))
        self.assertEqual(Interval(-3, 2).square(), Interval(0, 9))

    def test_unbounded_endpoint_arithmetic(self):
        self.assertEqual(Interval(0, 0).mul(TOP), Interval(0, 0))
        self.assertEqual(Interval(0, inf).mul(Interval(-inf, -1)), Interval(-inf, 0))
        self.assertEqual(TOP.add(TOP), TOP)
        self.assertEqual(Interval(-inf, -2).square(), Interval(4, inf))

    def test_bottom_and_exclusion(self):
        self.assertEqual(interval(4, 3), BOTTOM)
        self.assertEqual(BOTTOM.add(TOP), BOTTOM)
        self.assertEqual(Interval(2, 2).without(2), BOTTOM)
        self.assertEqual(Interval(0, 3).without(0), Interval(1, 3))
        self.assertEqual(Interval(0, 3).without(2), Interval(0, 3))

    def test_widening_and_narrowing(self):
        self.assertEqual(Interval(0, 1).widen(Interval(0, 2)), Interval(0, inf))
        self.assertEqual(Interval(0, 1).widen(Interval(0, 2), [0, 10]), Interval(0, 10))
        self.assertEqual(Interval(0, inf).narrow(Interval(0, 8)), Interval(0, 8))
        with self.assertRaises(ValueError):
            Interval(0, 8).narrow(Interval(0, 9))

    def test_huge_integer_keeps_exact_endpoints(self):
        huge = 10 ** 100
        self.assertEqual(Interval(huge, huge).add(Interval(1, 1)),
                         Interval(huge + 1, huge + 1))

    def test_huge_integer_with_infinite_bound(self):
        huge = 10 ** 1000
        point = Interval(huge, huge)
        self.assertEqual(point.add(TOP), TOP)
        self.assertEqual(point.sub(TOP), TOP)
        self.assertEqual(point.mul(TOP), TOP)

    def test_invalid_finite_float_rejected(self):
        with self.assertRaises(ValueError):
            Interval(1.5, 3)

    def test_expression_dependency_limit(self):
        self.assertEqual(evaluate(('-', 'x', 'x'), {'x': Interval(1, 4)}),
                         Interval(-3, 3))


if __name__ == '__main__':
    unittest.main()
