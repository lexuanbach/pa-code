"""Small integer DBM operations; index 0 is the fixed zero variable.

D[i][j] bounds x_i - x_j. None represents inconsistency. This module is a
laboratory domain, not a full relational program analyzer or octagon library.
"""
from math import inf


def add_bound(a, b):
    return inf if a == inf or b == inf else a + b


def top(size):
    if type(size) is not int or size < 1:
        raise ValueError('dimension must be a positive integer')
    return tuple(tuple(0 if i == j else inf for j in range(size))
                 for i in range(size))


def close(matrix):
    if matrix is None:
        return None
    n = len(matrix)
    if not n or any(len(row) != n for row in matrix):
        raise ValueError('DBM must be a nonempty square matrix')
    if any(not (type(x) is int or (type(x) is float and x == inf))
           for row in matrix for x in row):
        raise ValueError('bounds must be integers or positive infinity')
    d = [list(row) for row in matrix]
    for i in range(n):
        d[i][i] = min(d[i][i], 0)
    for k in range(n):
        for i in range(n):
            for j in range(n):
                d[i][j] = min(d[i][j], add_bound(d[i][k], d[k][j]))
    if any(d[i][i] < 0 for i in range(n)):
        return None
    return tuple(tuple(row) for row in d)


def check_index(matrix, index, target=False):
    """Bottom has no dimension; still reject noninteger/negative indices."""
    lower = 1 if target else 0
    if type(index) is not int or index < lower or (matrix is not None and index >= len(matrix)):
        raise ValueError('index outside DBM variable range')


def constrain(matrix, i, j, bound):
    check_index(matrix, i)
    check_index(matrix, j)
    if not (type(bound) is int or (type(bound) is float and bound == inf)):
        raise ValueError('bound must be an integer or positive infinity')
    if matrix is None:
        return None
    d = [list(row) for row in matrix]
    d[i][j] = min(d[i][j], bound)
    return close(d)


def contains(matrix, values):
    if matrix is None:
        return False
    if len(values) != len(matrix) or values[0] != 0:
        raise ValueError('valuation must match dimensions and fix index 0 to zero')
    return all(values[i] - values[j] <= matrix[i][j]
               for i in range(len(matrix)) for j in range(len(matrix)))


def forget(matrix, variable):
    check_index(matrix, variable, target=True)
    d = close(matrix)
    if d is None:
        return None
    return tuple(tuple(0 if i == j else inf if variable in (i, j) else d[i][j]
                       for j in range(len(d))) for i in range(len(d)))


def assign_offset(matrix, target, source, offset):
    check_index(matrix, target, target=True)
    check_index(matrix, source)
    if type(offset) is not int:
        raise ValueError('offset must be an integer')
    old = close(matrix)
    if old is None:
        return None
    n = len(old)
    if target == source:
        return tuple(tuple(add_bound(old[i][j], (offset if i == target else 0)
                                     - (offset if j == target else 0))
                           for j in range(n)) for i in range(n))
    d = [list(row) for row in forget(old, target)]
    for j in range(n):
        if j != target:
            d[target][j] = add_bound(old[source][j], offset)
            d[j][target] = add_bound(old[j][source], -offset)
    d[target][target] = 0
    return close(d)


def join(left, right):
    left, right = close(left), close(right)
    if left is None:
        return right
    if right is None:
        return left
    if len(left) != len(right):
        raise ValueError('incompatible dimensions')
    return close(tuple(tuple(max(a, b) for a, b in zip(lrow, rrow))
                       for lrow, rrow in zip(left, right)))


if __name__ == '__main__':
    # Index 1 is i and index 2 is n: i>=0, n>=0, n<=6, i<n.
    d = top(3)
    for i, j, c in [(0, 1, 0), (0, 2, 0), (2, 0, 6), (1, 2, -1)]:
        d = constrain(d, i, j, c)
    print('closed body matrix:')
    for row in d:
        print(row)
