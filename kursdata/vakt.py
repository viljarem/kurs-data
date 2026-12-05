"""vakt.py – skal roboten kjøre for denne børsen nå?

GitHub sine planlagte kjøringer går i UTC, er ofte forsinket og droppes av og
til. Derfor har workflowen flere backup-tidspunkt hver kveld, og denne vakta
sørger for at hver børs bare kjøres til dagens data er komplett:

  ja  hvis lokal tid er etter børsens kjor_fra OG dagens kjøring ikke allerede
      har gitt komplett data (status.json: kjoredato = i dag og komplett = true)

Skriver kjor=ja/nei til $GITHUB_OUTPUT (eller stdout lokalt).
"""
from __future__ import annotations

import json
import os
import sys

import pandas as pd

from . import konfig


def skal_kjore(bors: konfig.Bors, naa: pd.Timestamp | None = None) -> tuple[bool, str]:
    naa = naa or pd.Timestamp.now(tz=bors.tidssone).tz_localize(None)
    if naa.dayofweek >= 5:
        return False, "helg"
    if naa.strftime("%H:%M") < bors.kjor_fra:
        return False, f"for tidlig (lokal tid {naa:%H:%M} < {bors.kjor_fra})"
    if bors.status.exists():
        st = json.loads(bors.status.read_text(encoding="utf-8"))
        if st.get("kjoredato") == str(naa.date()) and st.get("komplett"):
            return False, "dagens data er allerede komplett"
    return True, f"lokal tid {naa:%H:%M}"


def main() -> int:
    bors = konfig.BORSER[sys.argv[1]]
    ja, grunn = skal_kjore(bors)
    print(f"{bors.navn}: {'KJØRER' if ja else 'hopper over'} ({grunn})")
    ut = os.environ.get("GITHUB_OUTPUT")
    if ut:
        with open(ut, "a") as f:
            f.write(f"kjor={'ja' if ja else 'nei'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
