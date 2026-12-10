"""FrogAgenda: abre o app de compromissos (sem janela de console)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from interface.janela import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
