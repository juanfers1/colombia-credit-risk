"""A small exact linear-program solver: the two-phase simplex method in fractions, with Bland's rule.

    maximize c . x   subject to   A x <= b,  x >= 0.

Rows are sparse: each is ({column: coefficient}, bound). Every coefficient is a Fraction, so the answer is
exact and needs no tolerance. Bland's rule (enter the lowest-index improving column, leave the
lowest-index tied row) cannot cycle (Bertsimas and Tsitsiklis, 1997, section 3.4), so the method ends.
Lesson 9, section 10 explains the method; tests/test_lp.py checks it against vertex enumeration.
"""

from fractions import Fraction


class Infeasible(ValueError):
    pass


class Unbounded(ValueError):
    pass


def maximize(objective, rows, n):
    """Return (value, x) for max objective . x s.t. each (row, bound): row . x <= bound, x >= 0.

    `objective` and every row are {column: Fraction} with columns in range(n).
    """
    # Column layout: 0..n-1 decision variables, n..n+m-1 slacks, then one artificial per negative bound.
    m = len(rows)
    tableau, rhs, basis, artificial = [], [], [], []
    for i, (row, bound) in enumerate(rows):
        r = {j: Fraction(v) for j, v in row.items() if v}
        r[n + i] = Fraction(1)
        bound = Fraction(bound)
        if bound < 0:                               # -row . x - slack + artificial = -bound > 0
            r = {j: -v for j, v in r.items()}
            a = n + m + len(artificial)
            r[a] = Fraction(1)
            artificial.append(a)
            tableau.append(r), rhs.append(-bound), basis.append(a)
        else:
            tableau.append(r), rhs.append(bound), basis.append(n + i)
    banned = set(artificial)

    if artificial:                                  # phase 1: maximize -(sum of artificials)
        cost = {a: Fraction(-1) for a in artificial}
        value = _simplex(tableau, rhs, basis, cost, set())
        if value < 0:
            raise Infeasible("no x satisfies every row")
        _drive_out(tableau, rhs, basis, banned)
    value = _simplex(tableau, rhs, basis, {j: Fraction(v) for j, v in objective.items()}, banned)
    x = [Fraction(0)] * n
    for r, b in enumerate(basis):
        if b < n:
            x[b] = rhs[r]
    return value, x


def _reduced(tableau, rhs, basis, cost):
    """The objective as z0 + sum_j d_j x_j over the nonbasic columns."""
    d, z0 = dict(cost), Fraction(0)
    for r, b in enumerate(basis):
        cb = cost.get(b, 0)
        if cb:
            z0 += cb * rhs[r]
            for j, v in tableau[r].items():
                d[j] = d.get(j, 0) - cb * v
    for b in basis:
        d.pop(b, None)
    return d, z0


def _simplex(tableau, rhs, basis, cost, banned):
    d, z = _reduced(tableau, rhs, basis, cost)
    while True:
        entering = min((j for j, v in d.items() if v > 0 and j not in banned), default=None)
        if entering is None:
            return z
        best = None
        for r, row in enumerate(tableau):
            a = row.get(entering, 0)
            if a > 0:
                key = (rhs[r] / a, basis[r])
                if best is None or key < best[0]:
                    best = (key, r)
        if best is None:
            raise Unbounded("the objective has no maximum")
        z += d[entering] * best[0][0]
        _pivot(tableau, rhs, basis, best[1], entering, d)


def _pivot(tableau, rhs, basis, p, e, d=None):
    row = tableau[p]
    a = row[e]
    row = {j: v / a for j, v in row.items()}
    tableau[p], rhs[p] = row, rhs[p] / a
    for r, other in enumerate(tableau):
        f = other.get(e, 0) if r != p else 0
        if f:
            for j, v in row.items():
                w = other.get(j, 0) - f * v
                if w:
                    other[j] = w
                else:
                    other.pop(j, None)
            rhs[r] -= f * rhs[p]
    if d is not None:                               # every row holds its own basic column, so this also
        f = d.get(e, 0)                             # zeroes d[e] and prices the leaving column
        for j, v in row.items():
            w = d.get(j, 0) - f * v
            if w:
                d[j] = w
            else:
                d.pop(j, None)
    basis[p] = e


def _drive_out(tableau, rhs, basis, banned):
    """After phase 1, pivot each artificial still basic (at zero) out, or drop its redundant row."""
    r = 0
    while r < len(tableau):
        if basis[r] in banned:
            e = min((j for j, v in tableau[r].items() if v and j not in banned), default=None)
            if e is None:
                del tableau[r], rhs[r], basis[r]
                continue
            _pivot(tableau, rhs, basis, r, e)
        r += 1
