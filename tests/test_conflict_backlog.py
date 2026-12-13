"""The maintenance pass must report the conflict backlog, not only what it found.

Auto-resolve is deliberately off (`burn_down_conflicts=False`), so
`think_conflicts_found` can read "0" while a backlog of high-priority conflicts
waits for a human who does not know it exists. These tests pin the split the
owner asked for: new / open / routed / resolved.
"""
from __future__ import annotations

from unittest.mock import MagicMock


def _provider(module, conflicts):
    p = module.YantrikDBMemoryProvider()
    p._client = MagicMock()
    p._client.conflicts.return_value = {"conflicts": conflicts}
    return p


def test_backlog_splits_by_who_has_to_act(provider_module):
    p = _provider(provider_module, [
        {"status": "open", "priority": "high"},
        {"status": "open", "priority": "low"},
        {"status": "resolved", "priority": "high"},
    ])
    p._maintenance_conflicts = {"open": 5}
    backlog = p._conflict_backlog(found=2)
    assert backlog == {"new": 2, "open": 2, "routed": 1, "resolved": 3}, backlog


def test_backlog_survives_an_unreadable_engine(provider_module):
    p = module_provider = _provider(provider_module, [])
    p._client.conflicts.side_effect = RuntimeError("engine down")
    p._maintenance_conflicts = {"open": 4}
    assert p._conflict_backlog(found=1) == {"new": 1, "open": 4, "routed": 0, "resolved": 0}


def test_an_empty_backlog_is_quiet(provider_module):
    p = _provider(provider_module, [])
    assert p._conflict_backlog(found=0) == {"new": 0, "open": 0, "routed": 0, "resolved": 0}
