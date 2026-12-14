"""Prisvarsler for aksjeappen (Aksjer K2), uten TradingView og Google.

Kjøres av .github/workflows/varsler.yml hvert 5. minutt i børstiden.

- Aktive varsler ligger kryptert i aktive.enc på grenen `varsler-data`
  (skrives av Claude-synken fra appens database). Nøkkelen er hemmeligheten
  VARSLER_NOKKEL, så listen er ikke lesbar i det offentlige repoet.
- Utløste varsler legges i utlost.json på samme gren (id, tid, kurs), så de
  bare fyrer én gang. Synken leser dem tilbake inn i appen.
- Push sendes via ntfy.sh til emnet i hemmeligheten NTFY_EMNE.

Bruk: python -m varsler.sjekk <mappe med varsler-data>
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

OSLO = ZoneInfo("Europe/Oslo")


def i_borstid(na: datetime) -> bool:
    if na.weekday() >= 5:
        return False
    hm = na.hour * 60 + na.minute
    return 9 * 60 <= hm <= 16 * 60 + 35


def dekrypter(fil: Path, nokkel: str) -> list[dict]:
    if not fil.exists():
        return []
    ut = subprocess.run(
        ["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-a", "-A",
         "-pass", "env:VARSLER_NOKKEL", "-in", str(fil)],
        capture_output=True, check=True, env={**os.environ, "VARSLER_NOKKEL": nokkel},
    ).stdout
    return json.loads(ut or b"[]")


def siste_kurser(tickere: list[str]) -> dict[str, float]:
    import yfinance as yf

    kurser: dict[str, float] = {}
    if not tickere:
        return kurser
    syms = [t if "." in t else f"{t}.OL" for t in tickere]
    df = yf.download(syms, period="1d", interval="1m", progress=False,
                     group_by="ticker", auto_adjust=False, threads=True)
    for t, s in zip(tickere, syms):
        try:
            col = df[s]["Close"] if len(syms) > 1 else df["Close"]
            col = col.squeeze().dropna()
            if len(col):
                kurser[t] = float(col.iloc[-1])
        except Exception:
            pass
    return kurser


def send_push(emne: str, v: dict, kurs: float) -> None:
    pil = "over" if v["retning"] == "over" else "under"
    tekst = f"{v['aksje']} {kurs:.2f} er {pil} {v['pris']:g}"
    if v.get("notat"):
        tekst += f"\n{v['notat']}"
    req = urllib.request.Request(
        f"https://ntfy.sh/{emne}", data=tekst.encode(), method="POST",
        headers={"Title": f"Prisvarsel {v['aksje']}".encode().decode("latin-1", "ignore"),
                 "Tags": "chart_with_upwards_trend" if pil == "over" else "chart_with_downwards_trend",
                 "Priority": "high"},
    )
    urllib.request.urlopen(req, timeout=20).read()


def treff(v: dict, kurs: float) -> bool:
    return kurs >= v["pris"] if v["retning"] == "over" else kurs <= v["pris"]


def main(mappe: str) -> int:
    na = datetime.now(OSLO)
    if not i_borstid(na) and not os.environ.get("TVING"):
        print("Utenfor børstid", na.isoformat())
        return 0
    nokkel = os.environ["VARSLER_NOKKEL"]
    emne = os.environ["NTFY_EMNE"]
    d = Path(mappe)
    aktive = dekrypter(d / "aktive.enc", nokkel)
    utfil = d / "utlost.json"
    utlost = json.loads(utfil.read_text()) if utfil.exists() else []
    ferdig = {u["id"] for u in utlost}
    igjen = [v for v in aktive if v["id"] not in ferdig]
    print(f"{len(aktive)} aktive, {len(igjen)} ikke utløst")
    if not igjen:
        return 0
    kurser = siste_kurser(sorted({v["aksje"] for v in igjen}))
    nye = []
    for v in igjen:
        k = kurser.get(v["aksje"])
        if k is not None and treff(v, k):
            send_push(emne, v, k)
            nye.append({"id": v["id"], "tid": na.isoformat(timespec="seconds"), "kurs": round(k, 4)})
            print("Utløst:", v["aksje"], v["retning"], v["pris"], "kurs", k)
    if nye:
        utfil.write_text(json.dumps(utlost + nye, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "varsler-data"))
