"""Shared settings for the repository-level integration suites in tests/.

These suites drive several services in one process and register many accounts from the same test client address.
Joey Saade's Users service limits registrations and logins per address (Sprint II rate limiting enhancement), so
here the limits are raised far above what any suite uses. The enhancement itself is tested with its real defaults
in joey/services/users/tests/test_users.py.
"""
import pytest


@pytest.fixture(autouse=True)
def generous_rate_limits(monkeypatch):
    for name in ("RATE_LIMIT_LOGIN", "RATE_LIMIT_REGISTER", "RATE_LIMIT_API"):
        monkeypatch.setenv(name, "100000/60")
