"""figur.py – tegner årsresultatene (fast konto på 100 000 kr): standardmodellen, strengeste fyllingstest og walk-forward.

    python -m backtest.forskning.figur        # skriver backtest/forskning/resultater/aarsresultat.png
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import PathPatch
from matplotlib.path import Path

RES = "backtest/forskning/resultater"
BLAA, FLATE, BLEKK, BLEKK2, RUTE, GRUNN = "#257de0", "#ffffff", "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def _soyle(ax, x, v, bredde_px=30, radius_px=7):
    """Søyle med avrundet ende mot verdien og rett kant mot grunnlinjen."""
    inv = ax.transData.inverted()
    (x0, y0), (x1, y1) = inv.transform((0, 0)), inv.transform((1, 1))
    px_x, px_y = x1 - x0, y1 - y0                      # dataenheter per piksel
    w = bredde_px * px_x / 2
    ry = min(radius_px * px_y, abs(v)) * np.sign(v)
    rx = radius_px * px_x
    p = [(x - w, 0), (x - w, v - ry), (x - w, v), (x - w + rx, v), (x + w - rx, v), (x + w, v), (x + w, v - ry), (x + w, 0), (x - w, 0)]
    k = [Path.MOVETO, Path.LINETO, Path.CURVE3, Path.CURVE3, Path.LINETO, Path.CURVE3, Path.CURVE3, Path.LINETO, Path.CLOSEPOLY]
    ax.add_patch(PathPatch(Path(p, k), facecolor=BLAA, edgecolor="none", zorder=3))


def _panel(ax, s: pd.Series, tittel: str, under: str, aar0: int, aar1: int):
    ax.set_xlim(aar0 - 0.7, aar1 + 0.7)
    ax.set_ylim(-19, 50)
    ax.set_facecolor(FLATE)
    for y in (-10, 10, 20, 30, 40):
        ax.axhline(y, color=RUTE, lw=0.7, zorder=1)
    ax.axhline(0, color=GRUNN, lw=0.7, zorder=2)
    ax.figure.canvas.draw()
    for a, v in s.items():
        _soyle(ax, a, v)
    snitt = s.mean()
    ax.plot([s.index[0] - 0.5, aar1 + 0.5], [snitt, snitt], color=BLEKK2, lw=1.1, dashes=(5.5, 3.7), zorder=4)
    ax.annotate(f"snitt\n{snitt:.1f} %".replace(".", ","), (aar1 + 0.5, snitt), xytext=(6, 0), textcoords="offset points",
                ha="left", va="center", fontsize=8.5, color=BLEKK2, annotation_clip=False)
    for a in (s.idxmin(), s.idxmax()):
        v = s[a]
        kant = a == aar0                                  # ytterst til venstre: start teksten ved søylens venstre kant
        ax.annotate(f"{v:+.1f} %".replace(".", ",").replace("-", "−"), (a, v), xytext=(-7 if kant else 0, 4 if v > 0 else -4),
                    textcoords="offset points", ha="left" if kant else "center", va="bottom" if v > 0 else "top", fontsize=8.5, color=BLEKK)
    ax.set_yticks([-10, 0, 10, 20, 30, 40])
    ax.set_yticklabels(["−10 %", "0", "10 %", "20 %", "30 %", "40 %"], fontsize=8.5, color=BLEKK2)
    ax.set_xticks(range(aar0, aar1 + 1))
    ax.set_xticklabels([f"{a}" if a % 5 == 0 else "" for a in range(aar0, aar1 + 1)], fontsize=8.5, color=BLEKK2)
    ax.tick_params(length=0)
    for k in ax.spines.values():
        k.set_visible(False)
    ax.text(0, 1.14, tittel, transform=ax.transAxes, fontsize=11, color=BLEKK, fontweight="bold", va="bottom")
    ax.text(0, 1.035, under, transform=ax.transAxes, fontsize=8.5, color=BLEKK2, va="bottom")


def tegn(fil: str = f"{RES}/aarsresultat.png") -> str:
    aar = pd.read_csv(f"{RES}/standard_aar.csv", index_col=0)
    std, streng = aar["fast_100k_pst"], aar["streng_fyll_fast_100k_pst"]
    wf = pd.read_csv(f"{RES}/wf_aar.csv", index_col=0)["fast_100k_pst"]
    plt.rcParams["font.family"] = ["DejaVu Sans"]
    fig, akser = plt.subplots(3, 1, figsize=(8, 9.6), dpi=200, facecolor=FLATE)
    fig.subplots_adjust(left=0.075, right=0.915, top=0.932, bottom=0.05, hspace=0.46)
    _panel(akser[0], std, "Faste regler: resultat per år, konto på 100 000 kr",
           f"Prosent av kontoen etter kurtasje og kursglidning. Pluss i {int((std > 0).sum())} av {len(std)} år.", 2005, 2026)
    _panel(akser[1], streng, "Samme regler, strengeste fyllingstest",
           f"Limitordre fylles bare når kursen går minst 0,3 % gjennom, og aldri til bedre kurs enn limiten. Pluss i {int((streng > 0).sum())} av {len(streng)} år.",
           2005, 2026)
    _panel(akser[2], wf, "Walk-forward: reglene for hvert år er valgt bare på årene før",
           f"Konto og kostnader som øverst, første år 2010. Pluss i {int((wf > 0).sum())} av {len(wf)} år.", 2005, 2026)
    fig.text(0.075, 0.01, "Test på historiske kurser fra Oslo Børs (Yahoo). Ingen garanti for framtidig resultat – se LESMEG for forbehold.",
             fontsize=7.5, color=BLEKK2)
    fig.savefig(fil, facecolor=FLATE)
    plt.close(fig)
    return fil


if __name__ == "__main__":
    print(tegn())
