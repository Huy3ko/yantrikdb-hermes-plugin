"""Canary: heartbeat outcome text must be scrubbed before it is stored.

The secret scrubber covers the normal write paths; the heartbeat-outcome bridge
is a local path that builds text from pulse-DB titles. This test puts a synthetic
secret into a title and asserts the stored text is redacted, without touching any
historical memory.
"""
from __future__ import annotations

import sqlite3
import sys
import time
from unittest.mock import MagicMock


def test_heartbeat_outcome_is_scrubbed_before_store(plugin, tmp_path):
    provider_module, client_module = plugin
    p = object.__new__(provider_module.YantrikDBMemoryProvider)
    p._client = MagicMock()
    p._client.recall.return_value = {"results": []}
    p._namespace = "ns"
    p._hermes_home = tmp_path
    p._config = client_module.YantrikDBConfig()
    p._breaker_open = lambda: False
    p._record_success = lambda: None
    p._record_failure = lambda: None

    pulse_dir = tmp_path / "plugin-data" / "heartbeat2"
    pulse_dir.mkdir(parents=True)
    con = sqlite3.connect(pulse_dir / "pulse.db")
    con.execute(
        "create table wakes (id integer, title text, kind text, engaged integer, "
        "ignored_streak integer, fires integer, last_fired_at real, delivered integer)"
    )
    con.execute("create table occurrences (wake_id integer, outcome text, ended_at real)")
    token = "ghp_" + "a" * 36
    con.execute(
        "insert into wakes values (1, ?, 'at', 1, 0, 1, ?, 1)",
        ("Synthetic canary " + token, time.time() - 3600),
    )
    con.commit()
    con.close()

    p._sync_heartbeat_outcomes()

    assert p._client.remember.called
    text = p._client.remember.call_args.args[0]
    assert token not in text
    assert "[REDACTED:" in text
