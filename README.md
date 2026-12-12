# Withings Sleep History

> ⚠️ **Note:** I built this project with AI assistance (Claude) for my own use and share it in case it's useful to someone. It is tailored to my setup and not widely tested. I provide little to no support and may not respond to issues or pull requests. Use at your own risk.

Home Assistant integration that fetches data from Withings that the official integration does not provide.

Entity names and attribute keys are in German (e.g. `sensor.withings_schlafverlauf`, `verlauf`).

**Sleep, separated by device** (sleep mat and watch):
- `sensor.withings_schlafverlauf` (mat) and `sensor.withings_schlafverlauf_uhr` (watch)
- State = wake-up time of the last night recorded by that device
- Attributes: segments with time and phase (awake, light, deep, REM), minutes per phase,
  sleep score, a summary of the night, and curves for heart rate, breathing, snoring and HRV
  (5-minute values)

**Daily history of the watch** (today, starting at midnight):
- `sensor.withings_puls_heute`: latest heart rate, history, min/max/mean, daily values with heart rate zones
- `sensor.withings_blutsauerstoff_heute`: latest automatic SpO2 measurement and history
- `sensor.withings_hrv_heute`: latest HRV measurement (RMSSD) and history
- `sensor.withings_schritte_pro_stunde`: steps today, per hour in the attributes

**Body measurements from the scale** (since 0.3.0):
- `sensor.withings_korper`: latest weight
- Attributes: latest values for weight, fat mass (kg), fat percentage, muscle, bone, water,
  fat-free mass, time of the weigh-in, `trend_30_tage` (change compared to the last
  weigh-in 30 days ago) and `verlauf` (all weigh-ins of the last 400 days)
- Requires the `user.metrics` permission. After updating from 0.2.0, HA asks once for a
  new login at Withings.

**Heart: single heart rate measurements and VO2max** (since 0.4.0, experimental, needs `user.metrics`):
- `sensor.withings_puls_einzelmessung`: heart rate of the latest deliberate measurement of the
  watch (measure type 11, e.g. recorded with an ECG)
- Attributes: `zeit`, `messungen` (all measurements of the last 60 days as `[time, bpm]`) and
  `ekg` (ECG recordings from the Heart API, if Withings provides any)
- `sensor.withings_vo2max`: latest VO2max value (measure type 123; Withings computes it after
  walks/runs with Connected GPS), history in `verlauf`
- If Withings refuses one of these requests, only a warning is logged; the other sensors keep working.
- 0.4.1: VO2max now reads type 123 (0.4.0 read type 54, which is SpO2), the ECG sensor became the
  single-measurement sensor.

Data is polled every 15 minutes. The long lists are not written to the HA database.

Setup: create a Withings developer app with the redirect URI
`https://my.home-assistant.io/redirect/oauth`, install the integration via HACS,
restart HA, add the integration and enter the client ID/secret.
