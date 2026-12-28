"""Config flow for RGBJunkie Lights3D."""

from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import RgbjunkieApi, RgbjunkieApiError, RgbjunkieAuthError
from .const import (
    CONF_TOKEN,
    DEFAULT_HUD_NAME,
    DEFAULT_HUD_PORT,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DOMAIN,
)
from .hud_api import async_probe_hud

STEP_USER = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): int,
        vol.Optional(CONF_TOKEN, default=""): str,
    }
)


def _entry_data(host: str, port: int, token: str) -> dict[str, Any]:
    return {
        CONF_HOST: host,
        CONF_PORT: port,
        CONF_TOKEN: token,
    }


def _unique_id(host: str, port: int, lights_ok: bool) -> str:
    """Keep Lights3D entries on host:port; HUD-only entries use the HUD port."""
    if lights_ok:
        return f"{host}:{port}"
    return f"{host}:{DEFAULT_HUD_PORT}"


async def _validate_lights(
    hass: HomeAssistant, host: str, port: int, token: str
) -> dict[str, str]:
    session = async_get_clientsession(hass)
    api = RgbjunkieApi(host=host, port=port, token=token, session=session)
    status = await api.get_status()
    name = str(status.get("pcName") or "").strip() or DEFAULT_NAME
    return {"title": name}


async def _validate(
    hass: HomeAssistant, host: str, port: int, token: str
) -> dict[str, Any]:
    """Validate Lights3D and/or HUD. Token is required only for Lights3D."""
    token = token.strip()
    lights_ok = False
    title = DEFAULT_NAME
    lights_error: Exception | None = None

    if token:
        try:
            info = await _validate_lights(hass, host, port, token)
        except RgbjunkieAuthError:
            raise
        except (RgbjunkieApiError, aiohttp.ClientError, TimeoutError) as err:
            lights_error = err
        else:
            lights_ok = True
            title = info["title"]

    session = async_get_clientsession(hass)
    hud = await async_probe_hud(session, host)
    hud_ok = hud is not None

    if lights_ok:
        return {
            "title": title,
            "lights_ok": True,
            "hud_ok": hud_ok,
            "unique_id": _unique_id(host, port, True),
        }
    if hud_ok:
        return {
            "title": DEFAULT_HUD_NAME,
            "lights_ok": False,
            "hud_ok": True,
            "unique_id": _unique_id(host, port, False),
        }
    if lights_error is not None:
        raise lights_error
    raise RgbjunkieApiError("cannot_connect")


class RgbjunkieConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow."""

    VERSION = 1
    _reauth_entry: ConfigEntry | None = None

    def _host_configured(self, host: str, *, ignore_entry_id: str | None = None) -> bool:
        for entry in self._async_current_entries():
            if ignore_entry_id and entry.entry_id == ignore_entry_id:
                continue
            if str(entry.data.get(CONF_HOST) or "").strip() == host:
                return True
        return False

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input.get(CONF_PORT) or DEFAULT_PORT)
            token = str(user_input.get(CONF_TOKEN) or "").strip()
            try:
                info = await _validate(self.hass, host, port, token)
            except RgbjunkieAuthError:
                errors["base"] = "invalid_auth"
            except (RgbjunkieApiError, aiohttp.ClientError, TimeoutError):
                errors["base"] = "cannot_connect"
            else:
                unique_id = str(
                    info.get("unique_id")
                    or _unique_id(host, port, bool(info.get("lights_ok", bool(token))))
                )
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                if self._host_configured(host):
                    return self.async_abort(reason="already_configured")
                return self.async_create_entry(
                    title=info["title"],
                    data=_entry_data(host, port, token),
                )

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER, errors=errors
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication when the token is rejected."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a fresh token (and optional host/port)."""
        errors: dict[str, str] = {}
        entry = self._reauth_entry
        if entry is None:
            return self.async_abort(reason="reauth_failed")

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=entry.data[CONF_HOST]): str,
                vol.Required(
                    CONF_PORT, default=int(entry.data.get(CONF_PORT) or DEFAULT_PORT)
                ): int,
                vol.Required(CONF_TOKEN): str,
            }
        )

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            token = user_input[CONF_TOKEN].strip()
            try:
                info = await _validate_lights(self.hass, host, port, token)
            except RgbjunkieAuthError:
                errors["base"] = "invalid_auth"
            except (RgbjunkieApiError, aiohttp.ClientError, TimeoutError):
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(entry.unique_id or f"{host}:{port}")
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    entry,
                    title=info["title"],
                    data=_entry_data(host, port, token),
                    reason="reauth_successful",
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user change host, port, or token."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=entry.data[CONF_HOST]): str,
                vol.Optional(
                    CONF_PORT, default=int(entry.data.get(CONF_PORT) or DEFAULT_PORT)
                ): int,
                vol.Optional(
                    CONF_TOKEN, default=str(entry.data.get(CONF_TOKEN) or "")
                ): str,
            }
        )

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input.get(CONF_PORT) or DEFAULT_PORT)
            token = str(user_input.get(CONF_TOKEN) or "").strip()
            try:
                info = await _validate(self.hass, host, port, token)
            except RgbjunkieAuthError:
                errors["base"] = "invalid_auth"
            except (RgbjunkieApiError, aiohttp.ClientError, TimeoutError):
                errors["base"] = "cannot_connect"
            else:
                if self._host_configured(host, ignore_entry_id=entry.entry_id):
                    return self.async_abort(reason="already_configured")
                return self.async_update_reload_and_abort(
                    entry,
                    title=info["title"] if info.get("lights_ok") else entry.title,
                    data=_entry_data(host, port, token),
                    reason="reconfigure_successful",
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=schema,
            errors=errors,
        )
