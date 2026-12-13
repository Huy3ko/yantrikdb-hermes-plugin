"""The two read knobs the engine has and the client did not expose.

Found while investigating an incident: a measurement harness could not ask for a
read-only recall (`skip_reinforce`), so every recall it made reinforced the hits —
14,710 times on the live store. And `include_consolidated` was unreachable, so a
consolidated source silently left recall (ADR-0142 forbids exactly that).

These tests pin the forwarding: if the client accepts the kwarg, the engine sees it.
"""
from __future__ import annotations

import sys
from unittest.mock import MagicMock

import pytest


@pytest.fixture
def embedded(plugin):
    return sys.modules[plugin[0].__name__ + ".embedded"]


def _client(embedded, monkeypatch):
    cfg = MagicMock()
    cfg.db_path = "/tmp/x.db"
    cfg.namespace = "ns"
    cfg.top_k = 5
    cfg.embedding_dim = 8
    client = object.__new__(embedded.EmbeddedYantrikDBClient)
    client.config = cfg
    client._db = MagicMock()
    client._db.recall.return_value = []
    return client


def test_skip_reinforce_reaches_the_engine(embedded, monkeypatch):
    c = _client(embedded, monkeypatch)
    c.recall("q", skip_reinforce=True)
    assert c._db.recall.call_args.kwargs["skip_reinforce"] is True


def test_include_consolidated_reaches_the_engine(embedded, monkeypatch):
    c = _client(embedded, monkeypatch)
    c.recall("q", include_consolidated=True)
    assert c._db.recall.call_args.kwargs["include_consolidated"] is True


def test_query_embedding_is_refused_with_as_of(embedded, monkeypatch):
    """The historical branch takes no embedding; refusing beats a silent drop."""
    c = _client(embedded, monkeypatch)
    with pytest.raises(embedded.YantrikDBClientError):
        c.recall("q", as_of=1.0, query_embedding=[0.0] * 8)


def test_defaults_are_not_forwarded(embedded, monkeypatch):
    """Only what was asked for is forwarded: older engines lack the keywords."""
    c = _client(embedded, monkeypatch)
    c.recall("q")
    kw = c._db.recall.call_args.kwargs
    assert "skip_reinforce" not in kw
    assert "include_consolidated" not in kw
