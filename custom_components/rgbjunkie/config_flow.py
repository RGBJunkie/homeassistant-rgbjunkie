"""Config flow for RGBJunkie."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import RgbjunkieApi, RgbjunkieApiError, RgbjunkieAuthError
from .const import (
    CONF_HUD_PORT,
    CONF_HUD_TOKEN,
    CONF_TOKEN,
    DEFAULT_HUD_NAME,
    DEFAULT_HUD_PORT,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DOMAIN,
)
from .hud_api import HudApi


def _schema(values: Mapping[str, Any]) -> vol.Schema:
    """One form for setup, reauth, and reconfigure, filled with what is known."""

    def token(key: str) -> vol.Optional:
        # A suggestion, not a default, so the field can be cleared.
        return vol.Optional(
            key, description={"suggested_value": str(values.get(key) or "")}
        )

    host = str(values.get(CONF_HOST) or "")
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=host) if host else vol.Required(CONF_HOST): str,
            token(CONF_TOKEN): str,
            token(CONF_HUD_TOKEN): str,
            vol.Optional(
                CONF_PORT, default=int(values.get(CONF_PORT) or DEFAULT_PORT)
            ): int,
            vol.Optional(
                CONF_HUD_PORT, default=int(values.get(CONF_HUD_PORT) or DEFAULT_HUD_PORT)
            ): int,
        }
    )


def _entry_data(user_input: Mapping[str, Any]) -> dict[str, Any]:
    return {
        CONF_HOST: str(user_input[CONF_HOST]).strip(),
        CONF_PORT: int(user_input.get(CONF_PORT) or DEFAULT_PORT),
        CONF_TOKEN: str(user_input.get(CONF_TOKEN) or "").strip(),
        CONF_HUD_PORT: int(user_input.get(CONF_HUD_PORT) or DEFAULT_HUD_PORT),
        CONF_HUD_TOKEN: str(user_input.get(CONF_HUD_TOKEN) or "").strip(),
    }


async def _check(
    hass: HomeAssistant, data: dict[str, Any], old: Mapping[str, Any]
) -> tuple[dict[str, str], str]:
    """Try each app that has a token. Returns form errors and an entry title.

    An app that does not answer is an error when its settings are new, so a typo
    or a firewall shows up here. Settings that already worked may be offline.
    """
    session = async_get_clientsession(hass)
    apps = (
        (RgbjunkieApi, CONF_PORT, CONF_TOKEN, "lights", DEFAULT_NAME),
        (HudApi, CONF_HUD_PORT, CONF_HUD_TOKEN, "hud", DEFAULT_HUD_NAME),
    )
    errors: dict[str, str] = {}
    offline: dict[str, str] = {}
    title = ""
    for client, port_key, token_key, app, fallback in apps:
        if not data[token_key]:
            continue
        api = client(data[CONF_HOST], data[port_key], data[token_key], session)
        try:
            status = await api.get_status()
        except RgbjunkieAuthError:
            errors[token_key] = f"invalid_auth_{app}"
        except RgbjunkieApiError:
            offline[token_key] = f"cannot_connect_{app}"
            if any(data[k] != old.get(k) for k in (CONF_HOST, port_key, token_key)):
                errors[token_key] = offline[token_key]
        else:
            title = title or str(status.get("pcName") or "").strip() or fallback

    if not data[CONF_TOKEN] and not data[CONF_HUD_TOKEN]:
        errors["base"] = "missing_token"
    elif not title and not errors:
        errors = offline
    return errors, title


class RgbjunkieConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow."""

    VERSION = 1

    def _host_configured(self, host: str, *, ignore_entry_id: str | None = None) -> bool:
        return any(
            str(entry.data.get(CONF_HOST) or "").strip() == host
            for entry in self._async_current_entries()
            if entry.entry_id != ignore_entry_id
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _entry_data(user_input)
            if self._host_configured(data[CONF_HOST]):
                return self.async_abort(reason="already_configured")
            errors, title = await _check(self.hass, data, {})
            if not errors:
                port = data[CONF_PORT] if data[CONF_TOKEN] else data[CONF_HUD_PORT]
                await self.async_set_unique_id(f"{data[CONF_HOST]}:{port}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=title, data=data)

        return self.async_show_form(
            step_id="user", data_schema=_schema(user_input or {}), errors=errors
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication when a token is rejected."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for fresh tokens."""
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        if entry is None:
            return self.async_abort(reason="reauth_failed")
        return await self._async_update(
            entry, "reauth_confirm", "reauth_successful", user_input
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the host, or add or replace a token."""
        return await self._async_update(
            self._get_reconfigure_entry(),
            "reconfigure",
            "reconfigure_successful",
            user_input,
        )

    async def _async_update(
        self,
        entry: ConfigEntry,
        step_id: str,
        done: str,
        user_input: dict[str, Any] | None,
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = _entry_data(user_input)
            if self._host_configured(data[CONF_HOST], ignore_entry_id=entry.entry_id):
                return self.async_abort(reason="already_configured")
            errors, _title = await _check(self.hass, data, entry.data)
            if not errors:
                return self.async_update_reload_and_abort(entry, data=data, reason=done)

        return self.async_show_form(
            step_id=step_id, data_schema=_schema(user_input or entry.data), errors=errors
        )
