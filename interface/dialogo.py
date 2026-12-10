"""Perguntas e recados no tema do sapo, no lugar das caixas de mensagem brancas do Windows."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from . import windows as win
from .tema import CORES, F_ITEM, F_TEXTO, MOLDURA


class Dialogo:
    """Janela pequena e modal: o sapinho, um título, o texto e os botões (o da direita é o principal)."""

    def __init__(
        self,
        pai: tk.Misc,
        titulo: str,
        texto: str,
        botoes: list[tuple[str, object, str]],
        *,
        imagem: tk.PhotoImage | None = None,
        cancelar: object = None,
    ):
        self.resultado = cancelar
        fundo = CORES["fundo"]
        self.top = top = tk.Toplevel(pai)
        top.attributes("-alpha", 0.0)  # só aparece depois de pintar a moldura e centralizar
        top.title(titulo)
        top.configure(bg=fundo)
        top.resizable(False, False)
        janela_pai = pai.winfo_toplevel()
        if janela_pai.winfo_viewable():
            top.transient(janela_pai)

        corpo = tk.Frame(top, bg=fundo, padx=24, pady=20)
        corpo.pack(fill="both", expand=True)
        corpo.columnconfigure(1, weight=1)
        if imagem is not None:
            tk.Label(corpo, image=imagem, bg=fundo).grid(row=0, column=0, rowspan=2, sticky="nw", padx=(0, 16))
        tk.Label(corpo, text=titulo, font=F_ITEM, fg=CORES["texto"], bg=fundo, justify="left", wraplength=380).grid(
            row=0, column=1, sticky="w"
        )
        tk.Label(
            corpo, text=texto, font=F_TEXTO, fg=CORES["texto_suave"], bg=fundo, justify="left", wraplength=380
        ).grid(row=1, column=1, sticky="w", pady=(6, 0))

        linha = tk.Frame(corpo, bg=fundo)
        linha.grid(row=2, column=0, columnspan=2, sticky="e", pady=(20, 0))
        self.botoes: dict[str, ttk.Button] = {}
        for rotulo, valor, estilo in botoes:
            botao = ttk.Button(linha, text=rotulo, style=estilo, command=lambda v=valor: self.fechar(v))
            botao.pack(side="left", padx=(8, 0))
            self.botoes[rotulo] = botao
        principal = self.botoes[botoes[-1][0]]

        top.protocol("WM_DELETE_WINDOW", lambda: self.fechar(cancelar))
        top.bind("<Escape>", lambda _evento: self.fechar(cancelar))
        top.bind("<Return>", lambda _evento: principal.invoke())

        top.update_idletasks()  # a janela passa a existir (ainda invisível) e a moldura já sai pintada
        win.acompanhar_moldura(top, **MOLDURA)
        largura, altura = top.winfo_reqwidth(), top.winfo_reqheight()
        if janela_pai.winfo_viewable():
            x = janela_pai.winfo_rootx() + (janela_pai.winfo_width() - largura) // 2
            y = janela_pai.winfo_rooty() + (janela_pai.winfo_height() - altura) // 3
        else:
            x = (top.winfo_screenwidth() - largura) // 2
            y = (top.winfo_screenheight() - altura) // 3
        top.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        top.attributes("-alpha", 1.0)
        principal.focus_set()
        try:
            top.grab_set()
        except tk.TclError:
            pass

    def fechar(self, valor: object) -> None:
        self.resultado = valor
        if self.top.winfo_exists():
            self.top.grab_release()
            self.top.destroy()

    def esperar(self) -> object:
        self.top.wait_window()
        return self.resultado


def confirmar(
    pai: tk.Misc,
    titulo: str,
    texto: str,
    *,
    sim: str,
    nao: str = "Cancelar",
    perigo: bool = False,
    imagem: tk.PhotoImage | None = None,
) -> bool:
    estilo = "Perigo.TButton" if perigo else "Sapo.TButton"
    dialogo = Dialogo(pai, titulo, texto, [(nao, False, "TButton"), (sim, True, estilo)], imagem=imagem, cancelar=False)
    return bool(dialogo.esperar())


def informar(
    pai: tk.Misc, titulo: str, texto: str, *, botao: str = "Entendi", imagem: tk.PhotoImage | None = None
) -> None:
    Dialogo(pai, titulo, texto, [(botao, True, "Sapo.TButton")], imagem=imagem, cancelar=True).esperar()
