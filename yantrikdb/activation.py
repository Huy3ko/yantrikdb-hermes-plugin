"""Sichtbarkeits- und Rangregel fuer den Zielbestand.

Zwei getrennte Entscheidungen, bewusst nicht vermischt:

1. **Sichtbarkeit** — was ein Standard-Recall zeigen darf. Quarantaene ist
   unbedingt gesperrt: sie oeffnet sich auch mit `include_suppressed` nicht.
   Alles andere Unterdrueckte ist mit ausdruecklichem Opt-in erreichbar.
2. **Rang** — wie kontextvollstaendige Erinnerungen gegenueber isolierten
   Extraktionssplittern bevorzugt werden. Der Rang wird nur *gewichtet*, nie
   gefiltert: eine kurze, aber hochrelevante Erinnerung bleibt auffindbar,
   weil die Similaritaet staerker wiegt als der Kontextbonus.

Die Regel sitzt im Konsumenten (Provider). Die Engine kennt weder
Aktivierungsklasse noch Kontextlaenge.
"""
from __future__ import annotations

# Unbedingt gesperrt, auch mit include_suppressed.
QUARANTINE: frozenset[str] = frozenset({"quarantine"})

# Nur mit ausdruecklichem Opt-in sichtbar.
SUPPRESSED: frozenset[str] = frozenset({
    "runtime_noise",          # Prozess-/Systembenachrichtigung
    "quarantine",             # vom Quellbestand abgesondert (zusaetzlich hart)
    "transcript_raw",         # Rohprotokoll ohne kuratierte Aussage
    "inactive_instruction",   # Instruktion, die die Quelle deaktiviert hat
    "expired_fact",           # kanonischer Fakt ausserhalb seiner Gueltigkeit
    "derived_consolidation",  # abgeleitete Zusammenfassung, kein Primaerbeleg
})

# Sichtbar, aber als historisch markiert.
FLAGGED: frozenset[str] = frozenset({
    "historical_reference",
    "historical_instruction",
    "review_pending",
})

# Historische Instruktionen sind Information ueber eine fruehere Anweisung —
# niemals eine aktuell gueltige Anweisung.
HISTORICAL_INSTRUCTION: frozenset[str] = frozenset({"historical_instruction"})

# Rang: Bonus fuer Kontextlaenge, gedeckelt. 240 Zeichen gilt als
# kontextvollstaendig; darunter waechst der Bonus linear.
RERANK_ALPHA = 0.10
RERANK_CHARS = 240.0


def activation_class(hit: dict) -> str | None:
    md = hit.get("metadata") or {}
    imp = md.get("_import") or {}
    act = imp.get("activation_class")
    return act if isinstance(act, str) else None


def is_visible(hit: dict, *, include_suppressed: bool = False) -> bool:
    act = activation_class(hit)
    if act in QUARANTINE:
        return False
    if include_suppressed:
        return True
    return act not in SUPPRESSED


def annotate(hit: dict) -> dict:
    act = activation_class(hit)
    if act:
        hit["activation_class"] = act
    if act in FLAGGED:
        hit["historical"] = True
    if act in HISTORICAL_INSTRUCTION:
        hit["instruction_status"] = "historical"
        hit["current_instruction"] = False
    if act in SUPPRESSED:
        hit["suppressed_class"] = act
    return hit


def context_factor(text: str) -> float:
    return min(1.0, len(text or "") / RERANK_CHARS)


def adjusted_score(hit: dict, *, alpha: float = RERANK_ALPHA) -> float:
    try:
        base = float(hit.get("score") or 0.0)
    except (TypeError, ValueError):
        base = 0.0
    return base * (1.0 + alpha * context_factor(hit.get("text") or ""))


def rerank(hits: list[dict], *, alpha: float = RERANK_ALPHA) -> list[dict]:
    """Stabile Neusortierung; der Engine-Score bleibt unveraendert sichtbar."""
    decorated = [(adjusted_score(h, alpha=alpha), i, h) for i, h in enumerate(hits)]
    decorated.sort(key=lambda t: (t[0], -t[1]), reverse=True)
    out = []
    for adj, _i, h in decorated:
        h["rank_adjust"] = round(adj, 6)
        out.append(h)
    return out


def select(hits: list[dict], *, limit: int, include_suppressed: bool = False,
           rerank_hits: bool = True) -> list[dict]:
    """Filter -> Rang -> Schnitt. Der Schnitt passiert NACH Filter und Rang."""
    kept = [h for h in hits if is_visible(h, include_suppressed=include_suppressed)]
    if rerank_hits:
        kept = rerank(kept)
    return [annotate(h) for h in kept[:limit]]


def filter_hits(hits: list[dict], *, limit: int,
                include_suppressed: bool = False) -> list[dict]:
    """Rueckwaertskompatibler Name (ohne Rangkorrektur)."""
    return select(hits, limit=limit, include_suppressed=include_suppressed,
                  rerank_hits=False)
