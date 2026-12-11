"""O sapinho na bandeja do Windows, perto do relógio: com a janela fechada, o app continua de olho.

Usa o `tk systray` que vem no Tk 9 (sem biblioteca extra). Um clique no sapinho abre o app; o botão
direito abre um menu no tema da lagoa (o menu nativo do Windows sairia branco). O Tk avisa o clique
assim que o botão desce, e o menu fecha ao escolher, com Esc ou com um clique fora dele.
"""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from . import windows as win
from .tema import CORES, F_FORTE, F_TEXTO, imagem_sapo

log = logging.getLogger("frogagenda.bandeja")

Acao = Callable[[], object]
ItemDeMenu = tuple[str, Acao] | None  # None vira uma linha separando os itens
LIMITE_DICA = 120  # o Windows corta a dica do ícone em 127 letras
LARGURA_MENU = 200
VIGIA_MS = 50  # de quanto em quanto tempo o menu confere se houve clique fora dele
DURACAO_RECADO_MS = 12_000


def posicao_do_menu(
    ponteiro: tuple[int, int], tamanho: tuple[int, int], area: tuple[int, int, int, int], folga: int = 8
) -> tuple[int, int]:
    """Canto do menu: acima do ponteiro e à esquerda dele (a bandeja costuma ficar embaixo, à direita),
    sem sair da área de trabalho. Com a barra de tarefas no alto, o menu desce."""
    px, py = ponteiro
    largura, altura = tamanho
    esquerda, topo, direita, baixo = area
    x = px - largura + 16
    y = py - altura - folga
    if y < topo + folga:
        y = py + folga
    x = min(max(x, esquerda + folga), direita - largura - folga)
    y = min(max(y, topo + folga), baixo - altura - folga)
    return x, y


class Bandeja:
    """O ícone do FrogAgenda na bandeja. `ativa` diz se o Windows aceitou o ícone."""

    def __init__(self, root: tk.Tk, *, ao_clicar: Acao, itens: list[ItemDeMenu], dica: str = "FrogAgenda"):
        self.root = root
        self.itens = itens
        self.menu: MenuBandeja | None = None
        self.imagem = imagem_sapo(root, 1)  # 16 x 16: o tamanho do ícone da bandeja
        self.texto = dica
        self.ativa = False
        try:
            root.tk.call(
                "tk", "systray", "create",
                "-image", self.imagem,
                "-text", dica,
                "-button1", root.register(ao_clicar),
                "-button3", root.register(self.abrir_menu),
            )  # fmt: skip
        except tk.TclError as erro:  # Tk sem bandeja ou Windows recusou: o app minimiza como antes
            log.warning("Sem ícone na bandeja: %s", erro)
            return
        self.ativa = True
        # o ícone sai junto com a janela principal, por qualquer caminho que ela feche
        sentinela = tk.Frame(root)
        sentinela.bind("<Destroy>", lambda _evento: self.remover())

    def dica(self, texto: str) -> None:
        """O texto que aparece ao parar o mouse no sapinho."""
        if len(texto) > LIMITE_DICA:
            texto = texto[: LIMITE_DICA - 1].rstrip() + "…"
        if not self.ativa or texto == self.texto:
            return
        try:
            self.root.tk.call("tk", "systray", "configure", "-text", texto)
            self.texto = texto
        except tk.TclError as erro:
            log.warning("Não deu para mudar a dica da bandeja: %s", erro)

    def abrir_menu(self) -> None:
        if self.menu is not None:
            self.menu.fechar()
        self.menu = MenuBandeja(self.root, self.itens, self.root.winfo_pointerxy(), self._menu_fechou)

    def _menu_fechou(self, menu: MenuBandeja) -> None:
        if self.menu is menu:
            self.menu = None

    def remover(self) -> None:
        if self.menu is not None:
            self.menu.fechar()
        if not self.ativa:
            return
        self.ativa = False
        try:
            self.root.tk.call("tk", "systray", "destroy")
        except tk.TclError as erro:
            log.warning("Não deu para tirar o ícone da bandeja: %s", erro)


class MenuBandeja:
    """Menu do botão direito no sapinho: no tema do app e com cantos redondos."""

    def __init__(
        self,
        root: tk.Tk,
        itens: list[ItemDeMenu],
        ponteiro: tuple[int, int],
        ao_fechar: Callable[[MenuBandeja], None],
    ):
        self.root = root
        self.ao_fechar = ao_fechar
        self._vigia: str | None = None
        self._soltou = False  # o botão que abriu o menu ainda pode estar apertado
        self._fechado = False
        fundo = CORES["painel"]
        self.top = top = tk.Toplevel(root)
        top.withdraw()
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(bg=fundo)
        self.corpo = corpo = tk.Frame(top, bg=fundo, padx=6, pady=6)
        corpo.pack(fill="both", expand=True)
        corpo.columnconfigure(0, minsize=LARGURA_MENU)
        self.botoes: dict[str, ttk.Button] = {}
        for linha, item in enumerate(itens):
            if item is None:
                tk.Frame(corpo, bg=CORES["borda"], height=1).grid(row=linha, column=0, sticky="ew", padx=10, pady=5)
                continue
            texto, acao = item
            botao = ttk.Button(corpo, text=texto, style="Menu.TButton", command=lambda a=acao: self.escolher(a))
            botao.grid(row=linha, column=0, sticky="ew")
            self.botoes[texto] = botao
        top.bind("<Escape>", lambda _evento: self.fechar())
        top.bind("<Down>", lambda _evento: self._andar(1))
        top.bind("<Up>", lambda _evento: self._andar(-1))
        top.bind("<Return>", lambda _evento: self._invocar())
        top.bind("<FocusOut>", lambda _evento: self.root.after(60, self._conferir_foco))
        self._aparecer(*ponteiro)

    def _aparecer(self, x: int, y: int) -> None:
        top = self.top
        top.update_idletasks()
        tamanho = (top.winfo_reqwidth(), top.winfo_reqheight())
        top.geometry("+{}+{}".format(*posicao_do_menu((x, y), tamanho, win.area_de_trabalho(top))))
        top.attributes("-alpha", 0.0)  # surge já com os cantos redondos
        top.deiconify()
        top.update_idletasks()
        if not win.pintar_moldura(top, borda=CORES["borda"]):
            self.corpo.configure(highlightthickness=1, highlightbackground=CORES["borda"], highlightcolor=CORES["borda"])
        top.attributes("-alpha", 1.0)
        top.lift()
        top.focus_force()  # logo depois de um clique na bandeja o Windows deixa o menu ganhar o foco
        self._vigiar()

    def escolher(self, acao: Acao) -> None:
        self.fechar()
        self.root.after_idle(acao)  # o menu some antes (a ação pode abrir uma janela ou perguntar algo)

    def fechar(self) -> None:
        if self._fechado:
            return
        self._fechado = True
        if self._vigia is not None:
            self.root.after_cancel(self._vigia)
            self._vigia = None
        if self.top.winfo_exists():
            self.top.destroy()
        self.ao_fechar(self)

    def _vigiar(self) -> None:
        """Fecha com um clique fora do menu (um clique novo: o que abriu o menu não conta)."""
        self._vigia = None
        if self._fechado:
            return
        if not win.botao_do_mouse_apertado():
            self._soltou = True
        elif self._soltou and not self._ponteiro_dentro():
            self.fechar()
            return
        self._vigia = self.root.after(VIGIA_MS, self._vigiar)

    def _ponteiro_dentro(self) -> bool:
        x, y = self.top.winfo_pointerxy()
        esquerda, topo = self.top.winfo_rootx(), self.top.winfo_rooty()
        return esquerda <= x < esquerda + self.top.winfo_width() and topo <= y < topo + self.top.winfo_height()

    def _conferir_foco(self) -> None:
        """O foco foi para outro programa ou para a janela principal: o menu fecha."""
        if self._fechado:
            return
        try:
            foco = self.top.focus_get()
        except (KeyError, tk.TclError):
            foco = None
        if foco is None or foco.winfo_toplevel() is not self.top:
            self.fechar()

    def _andar(self, passo: int) -> str:
        botoes = list(self.botoes.values())
        try:
            atual = botoes.index(self.top.focus_get())
        except (ValueError, KeyError, tk.TclError):
            atual = -1 if passo > 0 else 0
        botoes[(atual + passo) % len(botoes)].focus_set()
        return "break"

    def _invocar(self) -> None:
        try:
            foco = self.top.focus_get()
        except (KeyError, tk.TclError):
            return
        if foco in self.botoes.values():
            foco.invoke()


class Recado:
    """Recadinho no canto da tela, que some sozinho: no primeiro X, conta onde o app foi parar."""

    def __init__(self, root: tk.Tk, titulo: str, texto: str, *, imagem: tk.PhotoImage | None = None):
        self.root = root
        self._some: str | None = None
        fundo = CORES["painel"]
        self.top = top = tk.Toplevel(root)
        top.withdraw()
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(bg=fundo)
        self.corpo = corpo = tk.Frame(top, bg=fundo, padx=18, pady=16, cursor="hand2")
        corpo.pack(fill="both", expand=True)
        if imagem is not None:
            tk.Label(corpo, image=imagem, bg=fundo).grid(row=0, column=0, rowspan=2, sticky="nw", padx=(0, 14))
        tk.Label(corpo, text=titulo, font=F_FORTE, fg=CORES["lima"], bg=fundo).grid(row=0, column=1, sticky="w")
        self.lbl_texto = tk.Label(
            corpo, text=texto, font=F_TEXTO, fg=CORES["texto"], bg=fundo, wraplength=290, justify="left"
        )
        self.lbl_texto.grid(row=1, column=1, sticky="w", pady=(4, 0))
        for alvo in (corpo, *corpo.winfo_children()):
            alvo.bind("<Button-1>", lambda _evento: self.fechar())  # um clique e ele some
        self._aparecer()

    def _aparecer(self) -> None:
        top = self.top
        top.update_idletasks()
        _esquerda, _topo, direita, baixo = win.area_de_trabalho(top)
        top.geometry(f"+{direita - top.winfo_reqwidth() - 16}+{baixo - top.winfo_reqheight() - 16}")
        top.attributes("-alpha", 0.0)
        top.deiconify()
        top.update_idletasks()
        if not win.pintar_moldura(top, borda=CORES["lima"]):
            self.corpo.configure(highlightthickness=2, highlightbackground=CORES["lima"])
        top.attributes("-alpha", 1.0)
        self._some = self.root.after(DURACAO_RECADO_MS, self._sumir)

    def _sumir(self) -> None:
        self._some = None
        self.fechar()

    def fechar(self) -> None:
        if self._some is not None:
            self.root.after_cancel(self._some)
            self._some = None
        if self.top.winfo_exists():
            self.top.destroy()
