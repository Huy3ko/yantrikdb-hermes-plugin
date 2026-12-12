"""Die Outcome-Bruecke laeuft im Wartungszyklus, nicht in einem Cron.

Vorgeschichte: ein Cron schrieb dieselben Records korrekt, danach sah die Engine
im laufenden Gateway "database disk image is malformed" — ein zweiter Prozess
hatte in die WAL geschrieben. Der Bestand war gesund, die Dauerprozess-Verbindung
nicht. Deshalb liegt der Schritt jetzt im Prozess, unter dem Maintenance-Lock.

Diese Tests pinnen drei Eigenschaften: nur aufgeloeste Zustellungen, keine
Dubletten beim zweiten Lauf, und ein Fehler in der Bruecke darf die Wartung nicht
kippen.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest


@pytest.fixture
def provider_module(plugin):
    return plugin[0]


def _pulse_db(path: Path, rows: list[tuple]) -> None:
    con = sqlite3.connect(path)
    con.execute(
        "create table wakes (id text, title text, kind text, delivered int, engaged int, "
        "ignored_streak int, fires int, last_fired_at real)"
    )
    con.execute(
        "create table occurrences (wake_id text, outcome text, ended_at real)"
    )
    con.executemany(
        "insert into wakes values (?,?,?,?,?,?,?,?)", rows,
    )
    con.commit()
    con.close()


def _provider(provider_module, monkeypatch, pulse: Path):
    p = provider_module.YantrikDBMemoryProvider()
    p._config = MagicMock()
    p._config.auto_gap_tasks = False
    p._config.auto_acknowledge_triggers = False
    p._namespace = "ns"
    p._client = MagicMock()
    p._client.recall.return_value = {"results": []}
    # HERMES_HOME muss so gesetzt sein, dass home/plugin-data/heartbeat2/pulse.db
    # genau auf die Testdatei zeigt: pulse = home/plugin-data/heartbeat2/pulse.db
    monkeypatch.setenv("HERMES_HOME", str(pulse.parents[2]))
    return p


def test_resolved_delivery_is_written_once(provider_module, monkeypatch, tmp_path):
    pulse = tmp_path / "plugin-data" / "heartbeat2" / "pulse.db"
    pulse.parent.mkdir(parents=True)
    import time
    now = time.time()
    # engaged → aufgeloest; nicht zugestellt → ignoriert
    _pulse_db(pulse, [
        ("w1", "Own time", "self", 1, 1, 0, 3, now - 60),
        ("w2", "nie raus", "at", 0, 0, 0, 0, now - 60),
    ])
    p = _provider(provider_module, monkeypatch, pulse)

    p._sync_heartbeat_outcomes()
    assert p._client.remember.call_count == 1
    text = p._client.remember.call_args.args[0]
    assert "engaged" in text and "Own time" in text
    meta = p._client.remember.call_args.kwargs["metadata"]
    assert meta["signal_class"] == "outcome"
    assert meta["delivered"] is True and meta["reaction"] == "engaged"
    assert meta["verifiable_result"] is None


def test_second_run_writes_nothing(provider_module, monkeypatch, tmp_path):
    pulse = tmp_path / "plugin-data" / "heartbeat2" / "pulse.db"
    pulse.parent.mkdir(parents=True)
    import time
    _pulse_db(pulse, [("w1", "Own time", "self", 1, 1, 0, 1, time.time() - 60)])
    p = _provider(provider_module, monkeypatch, pulse)

    p._sync_heartbeat_outcomes()
    first = p._client.remember.call_args.args[0]
    # Der Record existiert jetzt — die Bruecke muss ihn wiedererkennen.
    p._client.recall.return_value = {"results": [{"text": first}]}
    p._client.remember.reset_mock()
    p._sync_heartbeat_outcomes()
    assert p._client.remember.call_count == 0


def test_open_delivery_is_not_written(provider_module, monkeypatch, tmp_path):
    pulse = tmp_path / "plugin-data" / "heartbeat2" / "pulse.db"
    pulse.parent.mkdir(parents=True)
    import time
    # zugestellt, kein Engagement, Fenster (6 h) noch nicht abgelaufen
    _pulse_db(pulse, [("w1", "frisch", "at", 1, 0, 0, 1, time.time() - 600)])
    p = _provider(provider_module, monkeypatch, pulse)
    p._sync_heartbeat_outcomes()
    assert p._client.remember.call_count == 0


def test_a_broken_bridge_does_not_raise(provider_module, monkeypatch, tmp_path):
    pulse = tmp_path / "plugin-data" / "heartbeat2" / "pulse.db"
    pulse.parent.mkdir(parents=True)
    pulse.write_text("kein sqlite")          # kaputte Datei
    p = _provider(provider_module, monkeypatch, pulse)
    p._sync_heartbeat_outcomes()             # darf nicht werfen
    assert p._client.remember.call_count == 0
