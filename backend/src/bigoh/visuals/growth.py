"""Big-O strings → growth functions and Typst math. Pure; no Manim."""

from __future__ import annotations

import math
import re
from collections.abc import Callable

Growth = Callable[[float], float]


def _log(n: float) -> float:
    return math.log2(1 + n)  # log of n+1 keeps the curve at 0 for n = 0


_GROWTH: dict[str, Growth] = {
    "1": lambda n: 1.0,
    "logn": _log,
    "sqrtn": math.sqrt,
    "n": lambda n: n,
    "nlogn": lambda n: n * _log(n),
    "n^2": lambda n: n**2,
    "n^3": lambda n: n**3,
    "2^n": lambda n: 2**n,
    "n!": lambda n: math.gamma(n + 1),
}

# Several variables count as their product or sum for drawing: n + m grows like n.
_ALIASES = {
    "log(n)": "logn",
    "sqrt(n)": "sqrtn",
    "√n": "sqrtn",
    "n²": "n^2",
    "n³": "n^3",
    "n*n": "n^2",
    "nlog(n)": "nlogn",
    "n*logn": "nlogn",
    "n+m": "n",
    "v+e": "n",
    "m+n": "n",
    "n*m": "n^2",
    "m*n": "n^2",
    "nm": "n^2",
    "mn": "n^2",
    "n·m": "n^2",
    "ndotm": "n^2",
}


def _body(big_o: str) -> str:
    s = big_o.strip()
    if s.startswith("O(") and s.endswith(")"):
        s = s[2:-1]
    return s


def growth_of(big_o: str) -> Growth | None:
    """The growth function to draw for a Big-O string, or None if unrecognized."""
    key = re.sub(r"\s+", "", _body(big_o).lower())
    key = _ALIASES.get(key, key)
    return _GROWTH.get(key)


def to_typst(big_o: str) -> str:
    """Typst math for a Big-O string: O(n * m) → O(n dot m), O(√n) → O(sqrt(n))."""
    s = big_o.strip()
    s = s.replace("·", " dot ").replace("*", " dot ").replace("√n", "sqrt(n)")
    s = s.replace("²", "^2").replace("³", "^3")
    return re.sub(r"\s+", " ", s).strip()


def visible_domain(
    f: Growth, x_max: float, y_max: float, start: float = 0.02
) -> tuple[float, float]:
    """[start, x] where x is the largest input ≤ x_max with f(x) ≤ y_max (f is increasing)."""
    if f(x_max) <= y_max:
        return start, x_max
    lo, hi = start, x_max
    for _ in range(50):
        mid = (lo + hi) / 2
        if f(mid) <= y_max:
            lo = mid
        else:
            hi = mid
    return start, lo
