"""Erkennung reiner Prozess-/Systembenachrichtigungen im User-Kanal.

Hermes stellt Hintergrundereignisse (abgeschlossene Jobs, Watchdogs,
Delegations-Batches) als User-Nachricht zu. Ohne Erkenner landen sie als
gewöhnliche User-Aussage im Gedächtnis, werden extrahiert und konkurrieren
im Recall mit dem, was der Mensch tatsächlich gesagt hat.

Zwei Regeln tragen die Entscheidung:

1. **Nur der Anfang entscheidet.** Ein Gesprächstranskript, das einen
   Marker zitiert („... die Meldung `[IMPORTANT:` stand im Log ..."), ist
   keine Benachrichtigung. Deshalb wird ein Umschlag (`[conversation]`,
   `[USER]`, `[SYSTEM]`) abgestreift und danach nur der Textanfang geprüft.
2. **Die Nachricht bleibt erhalten.** Klassifiziert heißt nicht gelöscht:
   Betriebsereignisse werden als `domain="runtime"` mit niedriger
   Wichtigkeit gespeichert und aus dem Standard-Recall ausgeschlossen.

Der Erkenner ist absichtlich konservativ: ein unbekannter Marker führt zu
`runtime=False`, also zur bisherigen Behandlung.
"""
from __future__ import annotations

import json
from typing import Any

RUNTIME_MARKERS: tuple[str, ...] = (
    "[IMPORTANT:",
    "[INTERNAL NOTIFICATION",
    "[ASYNC DELEGATION",
    "[SYSTEM NOTIFICATION",
    "[BACKGROUND PROCESS",
    "Gateway message origin",
    "Background process completed",
)

_ENVELOPE_PREFIXES: tuple[str, ...] = ("[conversation]", "[USER]", "[SYSTEM]")

# Marker, die auch nach einem kurzen Vorspann (z. B. "@Vela") zählen.
_HEAD_WINDOW = 200


def strip_envelope(text: str) -> str:
    """Entfernt führende Transkript-Umschläge (mehrfach, in beliebiger Folge)."""
    t = (text or "").strip()
    changed = True
    while changed:
        changed = False
        for prefix in _ENVELOPE_PREFIXES:
            if t.startswith(prefix):
                t = t[len(prefix):].lstrip(" :\n\t")
                changed = True
    return t


def classify_runtime(text: str) -> dict:
    """-> {"runtime": bool, "marker": str|None, "chars": int}."""
    stripped = strip_envelope(text)
    for marker in RUNTIME_MARKERS:
        if stripped.startswith(marker):
            return {"runtime": True, "marker": marker, "chars": len(text or "")}
    # Nur dieser eine Marker steht auch nach einem kurzen Vorspann
    # ("@Vela Gateway message origin: ...") am Kopf.
    if "Gateway message origin" in stripped[:_HEAD_WINDOW]:
        return {"runtime": True, "marker": "Gateway message origin",
                "chars": len(text or "")}
    return {"runtime": False, "marker": None, "chars": len(text or "")}


# ---------------------------------------------------------------------------
# Herkunft statt Textmarker
# ---------------------------------------------------------------------------
# HeartBeat-Pulse (und andere Plugin-Injektionen) tragen im Text keinen der
# Marker oben — ihr Text ist der Pulse-Auftrag selbst. Der Host stempelt aber
# die Herkunft an den Turn: plugin-injizierte Nachrichten bekommen eine
# `platform_message_id` der Form ["plugin", <plugin_id>, <session_key>, <uuid>]
# (gateway/run_plugin_injection.py); interne Host-Mitteilungen tragen
# `display_kind == "internal_notification"`. Diese Felder stehen an der
# User-Zeile des Transkripts, das `sync_turn(messages=...)` erhält.

_PLUGIN_PRODUCER = "plugin"
_INTERNAL_NOTIFICATION = "internal_notification"


def parse_plugin_provenance(platform_message_id: Any) -> str | None:
    """Plugin-ID aus der Herkunfts-Kennung des Gateways — oder ``None``.

    Die Kennung ist eine JSON-Liste ``["plugin", "<plugin_id>", ...]``. Eine
    gewöhnliche numerische Nachrichten-ID ist keine Herkunft und ergibt ``None``.
    """
    if isinstance(platform_message_id, (list, tuple)):
        parsed = list(platform_message_id)
    elif isinstance(platform_message_id, str):
        s = platform_message_id.strip()
        if not s.startswith("["):
            return None
        try:
            parsed = json.loads(s)
        except (ValueError, TypeError):
            return None
    else:
        return None
    if (
        isinstance(parsed, list)
        and len(parsed) >= 2
        and parsed[0] == _PLUGIN_PRODUCER
        and isinstance(parsed[1], str)
        and parsed[1]
    ):
        return parsed[1]
    return None


def classify_origin(message: Any, *, text: str = "") -> dict:
    """-> {"runtime": bool, "marker": str|None, "chars": int}

    Herkunfts-Regel: ein Turn, den der Host (nicht ein Mensch) in den Chat
    injiziert hat, ist ein Runtime-Ereignis — unabhängig vom Text. Prüft in
    dieser Reihenfolge:

    1. ``platform_message_id`` = ``["plugin", <plugin_id>, …]`` (Plugin-Injection)
    2. ``display_metadata.hermes_plugin_injection`` / ``hermes_plugin_id``
    3. ``display_kind`` == ``internal_notification`` (interne Host-Mitteilung)
    """
    chars = len(text or "")
    if not isinstance(message, dict):
        return {"runtime": False, "marker": None, "chars": chars}
    plugin_id = parse_plugin_provenance(message.get("platform_message_id"))
    if plugin_id:
        return {"runtime": True, "marker": f"origin:plugin:{plugin_id}", "chars": chars}
    md = message.get("display_metadata")
    if isinstance(md, dict):
        pid = md.get("hermes_plugin_id")
        if isinstance(pid, str) and pid:
            return {"runtime": True, "marker": f"origin:plugin:{pid}", "chars": chars}
        if md.get("hermes_plugin_injection") is True:
            return {"runtime": True, "marker": "origin:plugin", "chars": chars}
    if message.get("display_kind") == _INTERNAL_NOTIFICATION:
        return {"runtime": True, "marker": "origin:internal_notification", "chars": chars}
    return {"runtime": False, "marker": None, "chars": chars}
