"""Integração com o Windows: iniciar com o Windows, instância única, ícone, som e área de trabalho.

Iniciar com o Windows usa a chave Run do próprio usuário (a mesma que Discord e
Spotify usam), sem tarefa agendada nem processo escondido: o app abre
minimizado e fica visível na barra de tarefas.
"""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

from nucleo import armazenamento

CHAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOME_NA_INICIALIZACAO = "FrogAgenda"
APP_ID = "FrogAgenda.Sapo.1"
EH_WINDOWS = os.name == "nt"


def preparar_processo() -> None:
    """Texto nítido em telas com escala (como o IDLE faz) e ícone próprio na barra de tarefas."""
    if not EH_WINDOWS:
        return
    try:
        ctypes.OleDLL("shcore").SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (AttributeError, OSError):
        pass


def comando_inicializacao(script: Path) -> str:
    executavel = Path(sys.executable)
    sem_console = executavel.with_name("pythonw.exe")
    if sem_console.exists():
        executavel = sem_console
    return f'"{executavel}" "{Path(script).resolve()}" --minimizado'


def inicia_com_windows() -> bool:
    if not EH_WINDOWS:
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_RUN) as chave:
            winreg.QueryValueEx(chave, NOME_NA_INICIALIZACAO)
            return True
    except FileNotFoundError:
        return False


def definir_inicio_com_windows(ativo: bool, script: Path) -> None:
    import winreg

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, CHAVE_RUN, 0, winreg.KEY_SET_VALUE) as chave:
        if ativo:
            winreg.SetValueEx(chave, NOME_NA_INICIALIZACAO, 0, winreg.REG_SZ, comando_inicializacao(script))
        else:
            try:
                winreg.DeleteValue(chave, NOME_NA_INICIALIZACAO)
            except FileNotFoundError:
                pass


class InstanciaUnica:
    """Garante um app só; um segundo clique no atalho só traz o primeiro para a frente."""

    def __init__(self, pasta: Path):
        self.trava = pasta / "app.lock"
        self.pedido = pasta / "mostrar.pedido"
        self._fd: int | None = None

    def adquirir(self) -> bool:
        self.trava.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.trava, os.O_RDWR | os.O_CREAT, 0o666)
        try:
            armazenamento.tentar_travar(fd)
        except OSError:
            os.close(fd)
            return False
        self._fd = fd
        return True

    def pedir_para_mostrar(self) -> None:
        self.pedido.write_text("1", encoding="utf-8")

    def foi_pedido_mostrar(self) -> bool:
        try:
            self.pedido.unlink()
            return True
        except OSError:
            return False


def area_de_trabalho(widget) -> tuple[int, int, int, int]:
    """Retângulo da tela sem a barra de tarefas: (esquerda, topo, direita, baixo)."""
    if EH_WINDOWS:
        try:
            from ctypes import wintypes

            retangulo = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(retangulo), 0):
                return retangulo.left, retangulo.top, retangulo.right, retangulo.bottom
        except (AttributeError, OSError):
            pass
    return 0, 0, widget.winfo_screenwidth(), widget.winfo_screenheight() - 48


def tocar_som() -> None:
    if not EH_WINDOWS:
        return
    import winsound

    try:
        winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except RuntimeError:
        try:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except RuntimeError:
            pass
