"""Coach IA pour League of Legends."""

from __future__ import annotations

import io
import sys


def safe_console_output() -> None:
    """Sortie des commandes qui ne plante plus sur un caractère inconnu de la console.

    Sous Windows, une sortie redirigée vers un fichier ou un autre programme est en cp1252 :
    « ✓ », « → », un emoji ou un pseudo coréen y levaient UnicodeEncodeError et arrêtaient la
    commande au milieu. L'encodage reste le même (ce qui lit la sortie n'a rien à changer) :
    seul un caractère impossible à écrire devient « ? »."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
