"""The provider's maintenance path: think() with personality off, errors audible.

run_maintenance_cycle looks like a drop-in but runs think(ThinkConfig::default())
(run_personality: true), has no knob to turn that off, and reports per-pass
failures in report.errors instead of raising. Until the engine changes that, the
provider must stay on think() and must never count a non-empty errors list as a
completed pass.
"""
from __future__ import annotations

import logging
from unittest.mock import MagicMock, patch


class _Client:
    def __init__(self, result=None):
        self.think_kwargs = None
        self.cycle_calls = 0
        self._result = result or {
            "consolidation_count": 0,
            "conflicts_found": 0,
            "duration_ms": 1,
        }

    def health(self):
        return {"status": "ok"}

    def think(self, **kwargs):
        self.think_kwargs = kwargs
        return dict(self._result)

    def run_maintenance_cycle(self, **kwargs):
        self.cycle_calls += 1
        return {}


def _provider(provider_module, client, monkeypatch, tmp_path):
    monkeypatch.setenv("YANTRIKDB_MODE", "http")
    monkeypatch.setenv("YANTRIKDB_TOKEN", "ydb_test")
    p = provider_module.YantrikDBMemoryProvider()
    with patch.object(provider_module, "make_backend", return_value=client):
        p.initialize(
            "s1", agent_workspace="ws", agent_identity="coder",
            platform="cli", hermes_home=str(tmp_path),
        )
    return p


def test_maintenance_uses_think_and_keeps_personality_off(
    provider_module, monkeypatch, tmp_path,
):
    client = _Client()
    p = _provider(provider_module, client, monkeypatch, tmp_path)
    assert p._run_maintenance(reason="test") is True
    assert client.cycle_calls == 0
    assert client.think_kwargs == {
        "run_consolidation": False,
        "run_pattern_mining": False,
        "run_personality": False,
    }


def test_maintenance_report_errors_are_a_failed_pass(
    provider_module, monkeypatch, tmp_path, caplog,
):
    client = _Client({"consolidation_count": 0, "errors": ["think: scan failed"]})
    p = _provider(provider_module, client, monkeypatch, tmp_path)
    with caplog.at_level(logging.WARNING):
        assert p._run_maintenance(reason="test") is False
    assert p._maintenance_state == "failed"
    assert p._maintenance_failures == 1
    assert any("failed" in r.getMessage() for r in caplog.records)


def test_observe_batch_sends_a_list_not_json(provider_module, plugin):
    embedded = __import__(
        provider_module.__name__ + ".embedded", fromlist=["EmbeddedYantrikDBClient"]
    )
    db = MagicMock()
    db.observe_batch.return_value = 0
    client = embedded.EmbeddedYantrikDBClient.__new__(embedded.EmbeddedYantrikDBClient)
    client._db = db
    events = [{"timestamp": 1.0, "data": {"k": "v"}}]
    client.observe_batch(events, namespace="ns")
    db.observe_batch.assert_called_once_with(events, namespace="ns")


def test_unexpected_exception_still_settles_failed(provider_module, monkeypatch, tmp_path):
    class BoomClient(_Client):
        def think(self, **kwargs):
            raise TypeError("unexpected shape")

    p = _provider(provider_module, BoomClient(), monkeypatch, tmp_path)
    assert p._run_maintenance(reason="test") is False
    assert p._maintenance_state == "failed"
    assert p._maintenance_failures == 1
