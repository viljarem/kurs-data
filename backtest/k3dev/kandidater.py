"""Låste K3-dev-kandidater (se PLAN.md). Returnerer (maske, exit-kwargs)."""
CH5 = dict(trail=None, chand=5)


def _base(e):
    return ((e.type == "vcp") | (e.n == 40)) & (e.ext <= 0.03)


def squeeze(e, ak=0.80, vr=1.4, tt=5):
    return _base(e) & (e.atr_kontr <= ak) & (e.volratio >= vr) & (e.tt >= tt)


def k2(e):
    from .felles import k2_maske
    b, v = k2_maske(e)
    return b | v


def k2_40d(e):
    from .felles import k2_maske
    return k2_maske(e)[0]


KANDIDATER = {
    "K2 (produksjon)": (k2, {}),
    "C1 K2 + chandelier": (k2, CH5),
    "C2 Squeeze, K2-exit": (squeeze, {}),
    "C3 Squeeze + chandelier": (squeeze, CH5),
    "C4 Squeeze|K2-40D + chandelier": (lambda e: squeeze(e) | k2_40d(e), CH5),
    "C5 Squeeze 0,75 + chandelier": (lambda e: squeeze(e, ak=0.75), CH5),
    "C6 Squeeze uten volum + chandelier": (lambda e: squeeze(e, vr=0), CH5),
}
