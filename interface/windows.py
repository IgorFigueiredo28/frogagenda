"""Integração com o Windows: iniciar com o Windows, instância única, moldura, som e área de trabalho.

Iniciar com o Windows usa a chave Run do próprio usuário (a mesma que Discord e
Spotify usam), sem tarefa agendada nem processo escondido: o app abre direto na
bandeja, perto do relógio.
"""

from __future__ import annotations

import ctypes
import os
import sys
import tkinter as tk
from pathlib import Path

from nucleo import armazenamento

CHAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOME_NA_INICIALIZACAO = "FrogAgenda"
APP_ID = "FrogAgenda.Sapo.1"
EH_WINDOWS = os.name == "nt"

# Atributos do gerenciador de janelas (DWM). Os de número 33 a 36 existem a partir do Windows 11.
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36
CANTOS_REDONDOS = 2


def _colorref(cor: str) -> int:
    """#RRGGBB no formato do Windows (0x00BBGGRR)."""
    valor = cor.lstrip("#")
    r, g, b = int(valor[0:2], 16), int(valor[2:4], 16), int(valor[4:6], 16)
    return r | (g << 8) | (b << 16)


def pintar_moldura(
    janela: tk.Misc, *, borda: str, barra: str | None = None, texto: str | None = None, cantos: int = CANTOS_REDONDOS
) -> bool:
    """Pinta a barra de título e a borda com as cores do app e arredonda os cantos.

    Vale para a janela já mostrada (antes disso o Windows ainda não criou a
    moldura). No Windows 10 o sistema ignora as cores e os cantos; fica só o
    modo escuro da barra. Devolve True se o Windows aceitou alguma coisa.
    """
    if not EH_WINDOWS:
        return False
    try:
        hwnd = int(janela.wm_frame(), 16)
    except (ValueError, tk.TclError):
        return False
    from ctypes import wintypes

    definir = ctypes.windll.dwmapi.DwmSetWindowAttribute
    atributos = [(DWMWA_WINDOW_CORNER_PREFERENCE, cantos), (DWMWA_BORDER_COLOR, _colorref(borda))]
    if barra:
        atributos += [(DWMWA_USE_IMMERSIVE_DARK_MODE, 1), (DWMWA_CAPTION_COLOR, _colorref(barra))]
    if texto:
        atributos.append((DWMWA_TEXT_COLOR, _colorref(texto)))
    aceitou = False
    for atributo, valor in atributos:
        dado = ctypes.c_int(valor)
        resultado = definir(
            wintypes.HWND(hwnd), wintypes.DWORD(atributo), ctypes.byref(dado), wintypes.DWORD(ctypes.sizeof(dado))
        )
        aceitou = aceitou or resultado == 0
    return aceitou


def acompanhar_moldura(janela: tk.Misc, **cores) -> None:
    """Pinta a moldura agora e de novo sempre que a janela reaparecer (o Tk às vezes a recria)."""

    def ao_aparecer(evento: tk.Event) -> None:
        if evento.widget is janela:
            pintar_moldura(janela, **cores)

    janela.bind("<Map>", ao_aparecer, add="+")
    if janela.winfo_ismapped():
        pintar_moldura(janela, **cores)


class JanelaTcl:
    """Janela criada pelo próprio Tcl, sem objeto do tkinter (como a lista aberta do combobox)."""

    def __init__(self, widget: tk.Misc, caminho: str):
        self.widget = widget
        self.caminho = str(caminho)

    def wm_frame(self) -> str:
        return self.widget.tk.call("wm", "frame", self.caminho)


def arredondar_lista(combobox: tk.Misc, **cores) -> None:
    """Cantos redondos e borda na lista que abre embaixo de um combobox."""
    if not EH_WINDOWS:
        return
    caminho = combobox.tk.call("ttk::combobox::PopdownWindow", str(combobox))
    janela = JanelaTcl(combobox, caminho)
    comando = combobox.register(lambda *_: pintar_moldura(janela, **cores))
    combobox.tk.call("bind", caminho, "<Map>", "+" + comando)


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


def botao_do_mouse_apertado() -> bool:
    """Algum botão do mouse está apertado agora, em qualquer lugar da tela?

    Serve para fechar o menu da bandeja quando se clica fora dele, mesmo que o
    Windows não tenha deixado o menu ganhar o foco.
    """
    if not EH_WINDOWS:
        return False
    estado = ctypes.windll.user32.GetAsyncKeyState
    estado.restype = ctypes.c_short
    return any(estado(tecla) & 0x8000 for tecla in (0x01, 0x02, 0x04))  # esquerdo, direito e do meio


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
