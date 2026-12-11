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
