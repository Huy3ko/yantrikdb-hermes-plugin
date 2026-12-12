"""Ein Ort fuer die Frage "ist die native Engine importierbar?".

Sie taucht in mehreren Testmodulen auf, und jede Kopie hatte denselben Fehler:
`importlib.util.find_spec("yantrikdb._yantrikdb_rust")` beantwortet die Frage gegen
das **bereits importierte** Paket. Der Plugin-Baum heisst wie die Engine, also
meldete die Probe "nicht installiert", sobald das Plugin importiert war — und das
hing an der Sammelreihenfolge. Am 12.12.2026 ergab derselbe Commit 754 passed /
6 skipped bzw. 726 passed / 34 skipped, je nach Aufrufweg.

Diese Probe laeuft in einem eigenen Prozess mit `-I`: dort ist weder PYTHONPATH
noch der Arbeitsbaum auf `sys.path`.
"""
from __future__ import annotations

import subprocess
import sys
from functools import lru_cache


@lru_cache(maxsize=1)
def engine_available() -> bool:
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-c", "import yantrikdb._yantrikdb_rust"],
            capture_output=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return p.returncode == 0
