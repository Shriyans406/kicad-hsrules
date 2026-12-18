import pytest


@pytest.fixture(autouse=True)
def not_on_github(monkeypatch):
    """Keep the tests the same on a laptop and inside a GitHub workflow."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)