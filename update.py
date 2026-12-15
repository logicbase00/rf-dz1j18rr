#!/usr/bin/env python3
"""
Holt die Belegung der Rektorats-Unterrichtsräume aus der öffentlichen ETH-Rauminfo
und schreibt sie nach site/data.json. Wird von GitHub Actions regelmässig ausgeführt.
Nur Python-Standardbibliothek.
"""

import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

GEBAEUDE = ["HIT", "HCI", "HIL", "HPH"]  # hier weitere Gebäudekürzel ergänzen
TAGE = 7
API = "https://ethz.ch/bin/ethz/roominfo"
LEHRRAUM_TYPEN = {"Hörsaal", "Seminare / Kurse"}
REKTORAT = "Unterrichtsräume Rektorat"
ZH = ZoneInfo("Europe/Zurich")


def hole_json(path, **params):
    query = urllib.parse.urlencode({"path": path, **params}, quote_via=urllib.parse.quote)
    url = f"{API}?{query}"
    for versuch in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "hit-raumfinder/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception:
            if versuch == 2:
                raise
            time.sleep(3)


FETCH = hole_json


def raumname(r):
    return f"{r['building']} {r['floor']} {r['room']}"


def main(ziel=Path("site/data.json")):
    jetzt = datetime.now(ZH)
    tage = [(jetzt.date() + timedelta(days=i)).isoformat() for i in range(TAGE)]
    alle = FETCH("/rooms", lang="de")
    daten = {"stand": jetzt.strftime("%Y-%m-%dT%H:%M"), "tage": tage, "gebaeude": {}}
    fehler = 0
    for geb in GEBAEUDE:
        raeume = []
        for r in sorted(alle, key=raumname):
            if r.get("building") != geb or r.get("type") not in LEHRRAUM_TYPEN:
                continue
            if not any(o.get("name") == REKTORAT for o in (r.get("orgunit") or [])):
                continue
            eintrag = {"name": raumname(r), "plaetze": r.get("seats"), "typ": r.get("type"), "belegungen": []}
            try:
                for b in FETCH(f"/rooms/{raumname(r)}/allocations", **{"from": tage[0], "to": tage[-1]}):
                    v = (b.get("belegungsserie") or {}).get("veranstaltung")
                    eintrag["belegungen"].append({
                        "von": b["date_from"][:16], "bis": b["date_to"][:16],
                        "titel": v.get("allocationTitle") if v else None})
                eintrag["belegungen"].sort(key=lambda x: x["von"])
            except Exception as e:
                eintrag["fehler"] = True
                fehler += 1
                print(f"! {eintrag['name']}: {e}", file=sys.stderr)
            raeume.append(eintrag)
            time.sleep(0.2)  # die ETH-Server schonen
        daten["gebaeude"][geb] = raeume
        print(f"{geb}: {len(raeume)} Räume")
    gesamt = sum(len(v) for v in daten["gebaeude"].values())
    if gesamt == 0 or fehler > gesamt / 2:
        sys.exit("Zu viele Fehler – alte Daten bleiben online.")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(json.dumps(daten, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
