from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def L(texto: str) -> datetime:
    """Data e hora local a partir de 'AAAA-MM-DDTHH:MM' (sem fuso = fuso do Windows)."""
    return datetime.fromisoformat(texto).astimezone()
