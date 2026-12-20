import pytest

from mittelrag import metrics


def test_kappa():
    assert metrics.kappa(20, 5, 10, 15) == pytest.approx(0.4)  # 70 % agree, 50 % would by chance
    assert metrics.kappa(5, 0, 0, 5) == 1
    assert metrics.kappa(25, 25, 25, 25) == 0
