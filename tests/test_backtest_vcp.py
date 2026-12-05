"""Backtestens per-dag-VCP (numba) skal gi nøyaktig samme svar som motor/vcp.finn_vcp."""
import numpy as np
import pytest

pytest.importorskip("numba")

from backtest import forbered, signaler
from backtest import parametre as konfig, referanse_vcp as vcp


def test_vcp_per_dag_lik_finn_vcp():
    df = forbered.last_priser()
    data = forbered.forbered(df[df.Ticker.isin(df.Ticker.unique()[:6])])
    rng = np.random.default_rng(0)
    for d in data.values():
        a, f, s, p, *_ = signaler._vcp_per_dag(
            d.High.to_numpy(), d.Low.to_numpy(), d.Volume.to_numpy().astype(float),
            konfig.VCP_LOOKBACK, konfig.VCP_SVING_VINDU, konfig.VCP_STOY_GRENSE,
            konfig.VCP_TOLERANSE, konfig.VCP_MAKS_KONTR)
        for t in rng.integers(130, len(d), 30):
            r = vcp.finn_vcp(d.iloc[:t + 1])
            mitt = a[t] >= konfig.VCP_MIN_KONTR and f[t] <= konfig.VCP_FORSTE_MAKS \
                and s[t] <= konfig.VCP_SISTE_MAKS
            assert r["har_vcp"] == mitt
            if mitt:
                assert r["pivot"] == pytest.approx(p[t])
