# Withings Schlafverlauf

Home-Assistant-Integration, die Daten von Withings holt, die die offizielle Integration nicht liefert.

**Schlaf, getrennt nach Gerät** (Schlafmatte und Uhr):
- `sensor.withings_schlafverlauf` (Matte) und `sensor.withings_schlafverlauf_uhr`
- Zustand = Aufstehzeit der letzten Nacht dieses Geräts
- Attribute: Abschnitte mit Uhrzeit und Phase (wach, leicht, tief, REM), Minuten je Phase,
  Schlafwert, Zusammenfassung der Nacht sowie Kurven für Puls, Atmung, Schnarchen und HRV
  (5-Minuten-Werte)

**Tagesverlauf der Uhr** (heute ab Mitternacht):
- `sensor.withings_puls_heute`: letzter Puls, Verlauf, min/max/Mittel, Tageswerte mit Pulszonen
- `sensor.withings_blutsauerstoff_heute`: letzte automatische SpO2-Messung und Verlauf
- `sensor.withings_hrv_heute`: letzte HRV-Messung (RMSSD) und Verlauf
- `sensor.withings_schritte_pro_stunde`: Schritte heute, je Stunde in den Attributen

Abruf alle 15 Minuten. Die langen Listen werden nicht in die HA-Datenbank geschrieben.

Einrichtung: Withings-Entwickler-App mit Weiterleitungsadresse
`https://my.home-assistant.io/redirect/oauth` anlegen, Integration über HACS installieren,
HA neu starten, Integration hinzufügen und Client-ID/Secret eintragen.
