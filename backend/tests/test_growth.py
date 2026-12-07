import math

import pytest

from bigoh.visuals.growth import growth_of, to_typst, visible_domain


@pytest.mark.parametrize(
    ("big_o", "at_8"),
    [
        ("O(1)", 1.0),
        ("O(n)", 8.0),
        ("O( n )", 8.0),
        ("O(N)", 8.0),
        ("O(log n)", math.log2(9)),
        ("O(n log n)", 8 * math.log2(9)),
        ("O(n^2)", 64.0),
        ("O(n²)", 64.0),
        ("O(n * m)", 64.0),
        ("O(n + m)", 8.0),
        ("O(V + E)", 8.0),
        ("O(2^n)", 256.0),
        ("O(sqrt(n))", math.sqrt(8)),
        ("O(n!)", 40320.0),
    ],
)
def test_growth_of_known_forms(big_o: str, at_8: float) -> None:
    f = growth_of(big_o)
    assert f is not None
    assert f(8) == pytest.approx(at_8)


def test_unknown_form_has_no_curve() -> None:
    assert growth_of("O(k * log(n / k))") is None


def test_to_typst() -> None:
    assert to_typst("O(n * m)") == "O(n dot m)"
    assert to_typst("O(n·m)") == "O(n dot m)"
    assert to_typst("O(n²)") == "O(n^2)"
    assert to_typst("O(√n)") == "O(sqrt(n))"


def test_visible_domain_clips_where_curve_leaves_the_axes() -> None:
    lo, hi = visible_domain(lambda n: n**2, 10, 10)
    assert lo == pytest.approx(0.02)
    assert hi == pytest.approx(math.sqrt(10), abs=1e-6)
    assert visible_domain(lambda n: n, 10, 10)[1] == 10
