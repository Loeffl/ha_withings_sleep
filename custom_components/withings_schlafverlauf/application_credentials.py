"""Anmeldung bei Withings (OAuth2 mit Withings-Besonderheiten)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.application_credentials import (
    AuthImplementation,
    AuthorizationServer,
    ClientCredential,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import AUTHORIZE_URL, TOKEN_URL


async def async_get_auth_implementation(
    hass: HomeAssistant, auth_domain: str, credential: ClientCredential
) -> config_entry_oauth2_flow.AbstractOAuth2Implementation:
    """Anmelde-Implementierung für Withings."""
    return WithingsAuth(
        hass,
        auth_domain,
        credential,
        AuthorizationServer(authorize_url=AUTHORIZE_URL, token_url=TOKEN_URL),
    )


class WithingsAuth(AuthImplementation):
    """Withings verlangt action=requesttoken und verpackt die Antwort in 'body'."""

    async def _token_request(self, data: dict) -> dict:
        session = async_get_clientsession(self.hass)
        payload: dict[str, Any] = {
            **data,
            "action": "requesttoken",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }
        resp = await session.post(self.token_url, data=payload)
        resp.raise_for_status()
        antwort = await resp.json()
        if antwort.get("status") != 0:
            raise HomeAssistantError(
                f"Withings-Anmeldung fehlgeschlagen (Status {antwort.get('status')}: "
                f"{antwort.get('error', '')})"
            )
        return antwort["body"]
