"""Konstanten für Withings Schlafverlauf."""

DOMAIN = "withings_schlafverlauf"

AUTHORIZE_URL = "https://account.withings.com/oauth2_user/authorize2"
TOKEN_URL = "https://wbsapi.withings.net/v2/oauth2"
SLEEP_URL = "https://wbsapi.withings.net/v2/sleep"

SCOPE = "user.activity"

# Withings-Schlafphasen (Sleep v2 - Get, Feld "state")
PHASEN = {0: "wach", 1: "leicht", 2: "tief", 3: "rem", 4: "manuell"}
