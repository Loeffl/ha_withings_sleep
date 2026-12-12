"""Auswertung der Withings-Antworten (ohne Home-Assistant-Abhängigkeiten, damit testbar)."""

from __future__ import annotations

from datetime import datetime, tzinfo
from typing import Any, Iterable

from .const import PHASEN, RASTER_S, TRACKER_MODEL_IDS

MATTE = "matte"
UHR = "uhr"
UHR_NAMEN = ("scanwatch", "steel", "move", "pulse", "activit")


def _int(wert: Any) -> int | None:
    try:
        return int(wert)
    except (TypeError, ValueError):
        return None


def geraet_art(eintrag: dict[str, Any]) -> str:
    """Uhr oder Matte – nach model_id, sonst nach model (16 = Tracker, 32 = Matte)."""
    model_id = _int(eintrag.get("model_id"))
    if model_id is not None:
        return UHR if model_id in TRACKER_MODEL_IDS else MATTE
    model = eintrag.get("model")
    if isinstance(model, str) and _int(model) is None:
        # In der get-Antwort steht der Gerätename als Text (z. B. "ScanWatch 2")
        name = model.lower()
        return UHR if any(t in name for t in UHR_NAMEN) else MATTE
    return UHR if _int(model) == 16 else MATTE


def neueste_naechte(zusammenfassungen: Iterable[dict[str, Any]]) -> dict[str, dict]:
    """Je Gerät (Matte/Uhr) die zuletzt beendete Nacht."""
    ergebnis: dict[str, dict] = {}
    for nacht in zusammenfassungen:
        art = geraet_art(nacht)
        if art not in ergebnis or int(nacht["enddate"]) > int(ergebnis[art]["enddate"]):
            ergebnis[art] = nacht
    return ergebnis


def _verdichten(
    punkte: dict[int, float], modus: str = "mittel", raster: int = RASTER_S
) -> list[list[int | float]]:
    """Messpunkte {Zeit: Wert} auf ein festes Zeitraster verdichten (Mittel oder Summe)."""
    toepfe: dict[int, list[float]] = {}
    for ts, wert in punkte.items():
        if wert is None:
            continue
        toepfe.setdefault(ts - ts % raster, []).append(float(wert))
    ergebnis: list[list[int | float]] = []
    for ts in sorted(toepfe):
        werte = toepfe[ts]
        zahl = sum(werte) if modus == "summe" else sum(werte) / len(werte)
        ergebnis.append([ts, round(zahl, 1)])
    return ergebnis


def _messpunkte(eintraege: Iterable[dict[str, Any]], feld: str) -> dict[int, float]:
    """Sammelt {Zeit: Wert} eines Feldes aus allen Abschnitten."""
    punkte: dict[int, float] = {}
    for eintrag in eintraege:
        werte = eintrag.get(feld)
        if isinstance(werte, dict):
            for ts, wert in werte.items():
                ts_int = _int(ts)
                if ts_int is not None and wert is not None:
                    punkte[ts_int] = wert
    return punkte


def nacht_auswerten(
    nacht: dict[str, Any], verlauf: Iterable[dict[str, Any]], start: int, ende: int
) -> dict[str, Any]:
    """Abschnitte, Minuten je Phase und Kurven einer Nacht für ein Gerät."""
    art = geraet_art(nacht)
    eigene = [
        s
        for s in verlauf
        if (s.get("model_id") is None and s.get("model") is None) or geraet_art(s) == art
    ]
    segmente = []
    minuten: dict[str, int] = {}
    for s in sorted(eigene, key=lambda s: int(s["startdate"])):
        phase = PHASEN.get(_int(s.get("state")), "unbekannt")
        von, bis = int(s["startdate"]), int(s["enddate"])
        segmente.append({"von": von, "bis": bis, "phase": phase})
        minuten[phase] = minuten.get(phase, 0) + round((bis - von) / 60)

    daten = nacht.get("data") or {}
    return {
        "geraet": art,
        "model_id": _int(nacht.get("model_id")),
        "start": start,
        "ende": ende,
        "segmente": segmente,
        "minuten": minuten,
        "schlafwert": daten.get("sleep_score"),
        "zusammenfassung": daten,
        "puls": _verdichten(_messpunkte(eigene, "hr")),
        "atmung": _verdichten(_messpunkte(eigene, "rr")),
        "schnarchen": _verdichten(_messpunkte(eigene, "snoring"), "summe"),
        "hrv": _verdichten(_messpunkte(eigene, "rmssd")),
    }


def tagesverlauf(serie: dict[str, Any], zeitzone: tzinfo) -> dict[str, Any]:
    """Tagesverlauf aus Getintradayactivity: Puls, SpO2, HRV, Schritte pro Stunde."""
    puls: dict[int, float] = {}
    spo2: dict[int, float] = {}
    hrv: dict[int, float] = {}
    schritte_stunde: dict[int, int] = {}
    for ts, eintrag in (serie or {}).items():
        ts_int = _int(ts)
        if ts_int is None or not isinstance(eintrag, dict):
            continue
        if eintrag.get("heart_rate"):
            puls[ts_int] = eintrag["heart_rate"]
        if eintrag.get("spo2_auto"):
            spo2[ts_int] = eintrag["spo2_auto"]
        if eintrag.get("rmssd"):
            hrv[ts_int] = eintrag["rmssd"]
        if eintrag.get("steps"):
            lokal = datetime.fromtimestamp(ts_int, tz=zeitzone)
            stunde = int(lokal.replace(minute=0, second=0, microsecond=0).timestamp())
            schritte_stunde[stunde] = schritte_stunde.get(stunde, 0) + int(eintrag["steps"])

    def letzter(punkte: dict[int, float]) -> tuple[int | None, float | None]:
        if not punkte:
            return None, None
        ts = max(punkte)
        return ts, punkte[ts]

    def kennzahlen(punkte: dict[int, float]) -> dict[str, Any]:
        werte = list(punkte.values())
        if not werte:
            return {"min": None, "max": None, "mittel": None}
        return {
            "min": min(werte),
            "max": max(werte),
            "mittel": round(sum(werte) / len(werte), 1),
        }

    return {
        "puls": {
            "letzter": letzter(puls),
            "verlauf": _verdichten(puls),
            **kennzahlen(puls),
        },
        "spo2": {
            "letzter": letzter(spo2),
            "verlauf": [[ts, spo2[ts]] for ts in sorted(spo2)],
            **kennzahlen(spo2),
        },
        "hrv": {
            "letzter": letzter(hrv),
            "verlauf": _verdichten(hrv),
            **kennzahlen(hrv),
        },
        "schritte": {
            "summe": sum(schritte_stunde.values()),
            "stunden": [[ts, schritte_stunde[ts]] for ts in sorted(schritte_stunde)],
        },
    }


def tageswerte(aktivitaeten: Iterable[dict[str, Any]], datum: str) -> dict[str, Any]:
    """Puls-Tageswerte und Pulszonen aus Getactivity für ein Datum (JJJJ-MM-TT)."""
    passende = [a for a in aktivitaeten if a.get("date") == datum]
    # Bevorzugt den Eintrag, der Pulswerte hat (die Uhr)
    mit_puls = [a for a in passende if a.get("hr_average")]
    wahl = (mit_puls or passende or [None])[0]
    if not wahl:
        return {}

    def minuten(sekunden: Any) -> int | None:
        wert = _int(sekunden)
        return None if wert is None else round(wert / 60)

    return {
        "puls_mittel": wahl.get("hr_average"),
        "puls_min": wahl.get("hr_min"),
        "puls_max": wahl.get("hr_max"),
        "zonen_min": {
            "leicht": minuten(wahl.get("hr_zone_0")),
            "mittel": minuten(wahl.get("hr_zone_1")),
            "hoch": minuten(wahl.get("hr_zone_2")),
            "maximal": minuten(wahl.get("hr_zone_3")),
        },
    }


def koerper_messungen(
    gruppen: Iterable[dict[str, Any]], typen: dict[int, str]
) -> dict[int, dict[str, Any]]:
    """Wiegungen {grpid: {zeit, gewicht, fett, ...}} aus Getmeas (nur echte Messungen)."""
    ergebnis: dict[int, dict[str, Any]] = {}
    for gruppe in gruppen:
        if _int(gruppe.get("category")) != 1:
            continue
        werte: dict[str, Any] = {}
        for m in gruppe.get("measures", []):
            name = typen.get(_int(m.get("type")))
            if name is None:
                continue
            try:
                werte[name] = round(float(m["value"]) * 10 ** int(m["unit"]), 2)
            except (KeyError, TypeError, ValueError):
                continue
        if werte:
            werte["zeit"] = int(gruppe["date"])
            ergebnis[int(gruppe["grpid"])] = werte
    return ergebnis


def koerper_verlauf(messungen: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    """Wiegungen nach Zeit sortiert; Gruppen derselben Minute zusammengeführt."""
    zusammen: dict[int, dict[str, Any]] = {}
    for m in sorted(messungen.values(), key=lambda x: x["zeit"]):
        schluessel = m["zeit"] - m["zeit"] % 60
        zusammen.setdefault(schluessel, {}).update(m)
    return [zusammen[k] for k in sorted(zusammen)]


def koerper_trend(
    verlauf: list[dict[str, Any]], jetzt: int, tage: int = 30
) -> dict[str, Any]:
    """Veränderung je Wert: neueste Wiegung minus letzte Wiegung vor `tage` Tagen."""
    if not verlauf:
        return {}
    grenze = jetzt - tage * 86400
    ergebnis: dict[str, Any] = {}
    for name in ("gewicht", "fett", "fettanteil", "muskeln", "knochen", "wasser", "fettfrei"):
        mit = [m for m in verlauf if name in m]
        if not mit:
            continue
        vorher = [m for m in mit if m["zeit"] <= grenze]
        if not vorher:
            continue
        ergebnis[name] = round(mit[-1][name] - vorher[-1][name], 2)
    return ergebnis


def ekg_aufnahmen(serie: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """EKG-Aufnahmen [{zeit, puls, afib, model}] aus Heart v2 - List, älteste zuerst.

    Der Puls steht je nach Gerät als Zahl oder als {"value": ...} in "heart_rate".
    """
    ergebnis: list[dict[str, Any]] = []
    for s in serie:
        zeit = _int(s.get("timestamp"))
        puls = s.get("heart_rate")
        if isinstance(puls, dict):
            puls = puls.get("value")
        try:
            puls = round(float(puls))
        except (TypeError, ValueError):
            continue
        if zeit is None or not 20 <= puls <= 250:
            continue
        ergebnis.append(
            {
                "zeit": zeit,
                "puls": puls,
                "afib": _int((s.get("ecg") or {}).get("afib")),
                "model": s.get("model"),
            }
        )
    return sorted(ergebnis, key=lambda e: e["zeit"])


def einzelmessungen(
    gruppen: Iterable[dict[str, Any]], typen: dict[int, str]
) -> dict[str, list[list[float]]]:
    """Einzelmessungen je Typ als [[zeit, wert], ...] aus Getmeas, älteste zuerst."""
    ergebnis: dict[str, list[list[float]]] = {name: [] for name in typen.values()}
    for gruppe in gruppen:
        if _int(gruppe.get("category")) != 1:
            continue
        zeit = _int(gruppe.get("date"))
        if zeit is None:
            continue
        for m in gruppe.get("measures", []):
            name = typen.get(_int(m.get("type")))
            if name is None:
                continue
            try:
                ergebnis[name].append([zeit, round(float(m["value"]) * 10 ** int(m["unit"]), 1)])
            except (KeyError, TypeError, ValueError):
                continue
    for liste in ergebnis.values():
        liste.sort(key=lambda p: p[0])
    return ergebnis
