"""Konstanten für Withings Schlafverlauf."""

DOMAIN = "withings_schlafverlauf"

AUTHORIZE_URL = "https://account.withings.com/oauth2_user/authorize2"
TOKEN_URL = "https://wbsapi.withings.net/v2/oauth2"
SLEEP_URL = "https://wbsapi.withings.net/v2/sleep"
MEASURE_URL = "https://wbsapi.withings.net/v2/measure"
HEART_URL = "https://wbsapi.withings.net/v2/heart"

# EKG-Aufnahmen der Uhr (Heart v2 - List): so weit zurück laden (Tage)
EKG_TAGE = 7
# Einzelmessungen aus Measure - Getmeas: 11 = Puls (z. B. bei EKG/SpO2-Messung der Uhr),
# 123 = VO2max (54 wäre SpO2)
HERZ_TYPEN = {11: "puls", 123: "vo2max"}
HERZ_TAGE = 60

SCOPE = "user.activity,user.metrics"

# Körpermessungen der Waage (Measure - Getmeas, Feld "type")
KOERPER_TYPEN = {
    1: "gewicht",
    5: "fettfrei",
    6: "fettanteil",
    8: "fett",
    76: "muskeln",
    77: "wasser",
    88: "knochen",
}
# So weit zurück werden Wiegungen geladen (Tage)
KOERPER_TAGE = 400

# Withings-Schlafphasen (Sleep v2 - Get, Feld "state")
PHASEN = {0: "wach", 1: "leicht", 2: "tief", 3: "rem", 4: "manuell", 5: "unbekannt"}

# Geräte-IDs (model_id) der Withings-Uhren/Tracker laut API-Doku.
# Alles andere (Sleep Analyzer, Aura) gilt als Matte.
TRACKER_MODEL_IDS = {51, 52, 53, 54, 55, 58, 59, 90, 91, 92, 93, 94, 95}

# Zusammenfassung der Nacht (Sleep v2 - Getsummary)
SUMMARY_FIELDS = ",".join(
    [
        "total_timeinbed",
        "total_sleep_time",
        "sleep_efficiency",
        "sleep_latency",
        "wakeup_latency",
        "wakeupcount",
        "waso",
        "deepsleepduration",
        "lightsleepduration",
        "remsleepduration",
        "hr_average",
        "hr_min",
        "hr_max",
        "rr_average",
        "rr_min",
        "rr_max",
        "rmssd_start_avg",
        "rmssd_end_avg",
        "snoring",
        "snoringepisodecount",
        "breathing_disturbances_intensity",
        "apnea_hypopnea_index",
        "sleep_score",
    ]
)

# Verlauf in der Nacht (Sleep v2 - Get)
NIGHT_FIELDS = "hr,rr,snoring,rmssd"

# Tagesverlauf (Measure v2 - Getintradayactivity)
INTRADAY_FIELDS = "heart_rate,steps,spo2_auto,rmssd"

# Tageswerte (Measure v2 - Getactivity)
ACTIVITY_FIELDS = "hr_average,hr_min,hr_max,hr_zone_0,hr_zone_1,hr_zone_2,hr_zone_3"

# Kurven werden auf 5-Minuten-Werte verdichtet (hält die Attribute klein)
RASTER_S = 300
