"""Pytest fixtures for Home Assistant custom component tests."""

from __future__ import annotations

import pytest

try:
    import pytest_homeassistant_custom_component  # noqa: F401

    pytest_plugins = "pytest_homeassistant_custom_component"

    # pycares starts a daemon shutdown thread on first DNS use. Start it before
    # tests snapshot threads so Home Assistant setup does not fail teardown.
    try:
        import pycares

        pycares._shutdown_manager.start()
    except Exception:
        pass

    @pytest.fixture(autouse=True)
    def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
        """Enable loading custom_components/ in tests."""
        return None

    @pytest.fixture(autouse=True)
    def fast_auth_retry(monkeypatch: pytest.MonkeyPatch) -> None:
        """Keep rejected-token retries from slowing the suite."""
        monkeypatch.setattr(
            "custom_components.rgbjunkie.coordinator.AUTH_RETRY_DELAY_SECONDS", 0
        )

    @pytest.fixture(autouse=True)
    def mock_checkin(aioclient_mock) -> None:
        """Keep the daily check-in off the real site during tests."""
        from custom_components.rgbjunkie.checkin import CHECKIN_URL

        aioclient_mock.post(CHECKIN_URL, json={"ok": True})

    @pytest.fixture(autouse=True)
    def match_ports(monkeypatch: pytest.MonkeyPatch) -> None:
        """Lights3D and HUD differ only by port, which the HTTP mock ignores."""
        from pytest_homeassistant_custom_component.test_util.aiohttp import (
            AiohttpClientMockResponse,
        )
        from yarl import URL

        match = AiohttpClientMockResponse.match_request

        def match_with_port(self, method, url, params=None):
            return match(self, method, url, params) and URL(url).port == self._url.port

        monkeypatch.setattr(AiohttpClientMockResponse, "match_request", match_with_port)

except ImportError:
    pytest_plugins = ()
