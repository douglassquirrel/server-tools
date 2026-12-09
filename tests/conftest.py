"""Shared by every tier: no test sees the user's own settings.

SERVER_TOOLS_SETTINGS names the settings file a command reads when --settings is not given. A user who sets it in
their shell would otherwise have the tests read their real servers and write their real log.
"""
import pytest


@pytest.fixture(autouse=True)
def no_settings_from_the_users_environment(monkeypatch):
    monkeypatch.delenv("SERVER_TOOLS_SETTINGS", raising=False)
