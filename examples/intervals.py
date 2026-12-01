"""Integer interval domain for Chapters 12–13.

None endpoints denote bottom. All non-bottom finite endpoints are Python
integers; +/- infinity denotes an unbounded mathematical integer interval.
No floating-point arithmetic model is claimed.
"""
from dataclasses import dataclass
from math import inf


def _bound(value):
    return type(value) is int or (type(value) is float and value in (-inf, inf))


def add_bound(a, b):
    # Handle infinity before host arithmetic can coerce a huge integer to float.
    if a == inf or b == inf:
        if a == -inf or b == -inf:
            raise ValueError('indeterminate endpoint sum')
        return inf
    if a == -inf or b == -inf:
        return -inf
    return a + b


def multiply_bound(a, b):
    if a == 0 or b == 0:
        return 0
    if a in (-inf, inf) or b in (-inf, inf):
        return inf if (a < 0) == (b < 0) else -inf
    return a * b


@dataclass(frozen=True)
class Interval:
    lo: object = None
    hi: object = None

    def __post_init__(self):
        if self.lo is None and self.hi is None:
            return
        if not _bound(self.lo) or not _bound(self.hi):
            raise ValueError('endpoints must be integers or signed infinity')
        if self.lo > self.hi or self.lo == inf or self.hi == -inf:
            raise ValueError('use interval() to normalize an empty interval')

    @property
    def bottom(self):
        return self.lo is None

    def contains(self, value):
        return not self.bottom and self.lo <= value <= self.hi

    def leq(self, other):
        return self.bottom or (not other.bottom and
                               other.lo <= self.lo and self.hi <= other.hi)

    def join(self, other):
        if self.bottom:
            return other
        if other.bottom:
            return self
        return Interval(min(self.lo, other.lo), max(self.hi, other.hi))

    def meet(self, other):
        if self.bottom or other.bottom:
            return BOTTOM
        return interval(max(self.lo, other.lo), min(self.hi, other.hi))

    def add(self, other):
        if self.bottom or other.bottom:
            return BOTTOM
        return Interval(add_bound(self.lo, other.lo), add_bound(self.hi, other.hi))

    def sub(self, other):
        if self.bottom or other.bottom:
            return BOTTOM
        return Interval(add_bound(self.lo, -other.hi), add_bound(self.hi, -other.lo))

    def mul(self, other):
        if self.bottom or other.bottom:
            return BOTTOM
        corners = [multiply_bound(a, b) for a in (self.lo, self.hi)
                   for b in (other.lo, other.hi)]
        return Interval(min(corners), max(corners))

    def square(self):
        if self.bottom:
            return self
        high = max(self.lo * self.lo, self.hi * self.hi)
        low = 0 if self.lo <= 0 <= self.hi else min(self.lo * self.lo,
                                                   self.hi * self.hi)
        return Interval(low, high)

    def without(self, value):
        """Best interval hull after excluding one integer."""
        if self.bottom or not self.contains(value):
            return self
        if self.lo == value:
            return interval(value + 1, self.hi)
        if self.hi == value:
            return interval(self.lo, value - 1)
        return self

    def widen(self, other, thresholds=()):
        if self.bottom:
            return other
        if other.bottom:
            return self
        if any(type(t) is not int for t in thresholds):
            raise ValueError('thresholds must be finite integers')
        lo, hi = self.lo, self.hi
        if other.lo < lo:
            lo = max((t for t in thresholds if t <= other.lo), default=-inf)
        if other.hi > hi:
            hi = min((t for t in thresholds if t >= other.hi), default=inf)
        return Interval(lo, hi)

    def narrow(self, other):
        if not other.leq(self):
            raise ValueError('narrowing requires candidate below current value')
        if other.bottom:
            return BOTTOM
        return Interval(other.lo if self.lo == -inf else self.lo,
                        other.hi if self.hi == inf else self.hi)

    def __str__(self):
        return 'bottom' if self.bottom else f'[{self.lo}, {self.hi}]'


def interval(lo, hi):
    if not _bound(lo) or not _bound(hi):
        raise ValueError('invalid endpoint')
    return BOTTOM if lo > hi or lo == inf or hi == -inf else Interval(lo, hi)


BOTTOM = Interval()
TOP = Interval(-inf, inf)


def evaluate(expr, store):
    if type(expr) is int:
        return Interval(expr, expr)
    if isinstance(expr, str):
        return store[expr]
    if not isinstance(expr, tuple) or len(expr) != 3:
        raise ValueError('invalid interval expression')
    op, left, right = expr
    a, b = evaluate(left, store), evaluate(right, store)
    if op == '+':
        return a.add(b)
    if op == '-':
        return a.sub(b)
    if op == '*':
        return a.mul(b)
    raise ValueError(f'unsupported interval operator {op!r}')


if __name__ == '__main__':
    x = Interval(-3, 2)
    print('independent multiplication:', x.mul(x))
    print('same-value square:', x.square())
    print('zero times unbounded:', Interval(0, 0).mul(TOP))
    print('widen:', Interval(0, 1).widen(Interval(0, 2)))
    print('threshold widen:', Interval(0, 1).widen(Interval(0, 2), [0, 10]))
