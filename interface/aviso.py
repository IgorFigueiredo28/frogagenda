"""Aviso que aparece no canto da tela quando chega a hora de um compromisso."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from datetime import datetime, timedelta
from tkinter import ttk

from nucleo import servico
from nucleo import validacao as v

from . import windows as win
from .tema import CORES, F_FORTE, F_ITEM, F_PEQUENA, F_TEXTO

MINUTOS_ADIAR = 10


def chamada(compromisso: dict) -> tuple[str, str]:
    """O texto do topo do aviso e a cor de destaque."""
    if compromisso["status"] == "atrasado":
        return "Croac! Isso ficou para trás", CORES["atrasado"]
    falta = datetime.fromisoformat(compromisso["data_hora"]) - v.agora()
    if compromisso["antecedencia_min"] and falta > timedelta(minutes=1):
        minutos = int(falta.total_seconds() // 60) + 1
        return f"Croac! É daqui a {v.formatar_antecedencia(minutos).removesuffix(' antes')}", CORES["lima"]
    return "Croac! Chegou a hora", CORES["lima"]


class JanelaAviso:
    def __init__(self, app, compromisso: dict):
        self.app = app
        self.c = compromisso
        self._x: int | None = None
        self._y: int | None = None
        texto_chamada, self.cor = chamada(compromisso)
        fundo = CORES["painel"]

        self.top = top = tk.Toplevel(app.root)
        top.withdraw()
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(bg=fundo)
        self.corpo = corpo = tk.Frame(top, bg=fundo, padx=18, pady=16)
        corpo.pack(fill="both", expand=True)
        corpo.columnconfigure(1, weight=1)

        tk.Label(corpo, image=app.sapo_aviso, bg=fundo).grid(row=0, column=0, rowspan=4, sticky="nw", padx=(0, 14))
        tk.Label(corpo, text=texto_chamada, font=F_FORTE, fg=self.cor, bg=fundo).grid(row=0, column=1, sticky="w")
        fechar = tk.Label(corpo, text="✕", font=F_TEXTO, fg=CORES["texto_suave"], bg=fundo, cursor="hand2")
        fechar.grid(row=0, column=2, sticky="ne", padx=(12, 0))
        fechar.bind("<Button-1>", lambda _evento: self.fechar())
        fechar.bind("<Enter>", lambda _evento: fechar.configure(fg=CORES["texto"]))
        fechar.bind("<Leave>", lambda _evento: fechar.configure(fg=CORES["texto_suave"]))

        tk.Label(
            corpo,
            text=compromisso["titulo"],
            font=F_ITEM,
            fg=CORES["texto"],
            bg=fundo,
            wraplength=290,
            justify="left",
        ).grid(row=1, column=1, columnspan=2, sticky="w", pady=(2, 0))
        detalhe = compromisso["quando"].capitalize()
        if compromisso["recorrente"]:
            detalhe += f", {compromisso['repeticao_texto']}"
        tk.Label(corpo, text=detalhe, font=F_PEQUENA, fg=CORES["texto_suave"], bg=fundo).grid(
            row=2, column=1, columnspan=2, sticky="w"
        )
        resumo = v.remover_links(compromisso.get("descricao", "").split("\n")[0])
        if resumo:
            if len(resumo) > 110:
                resumo = resumo[:107].rstrip() + "..."
            tk.Label(
                corpo,
                text=resumo,
                font=F_TEXTO,
                fg=CORES["texto"],
                bg=fundo,
                wraplength=290,
                justify="left",
            ).grid(row=3, column=1, columnspan=2, sticky="w", pady=(6, 0))

        botoes = tk.Frame(corpo, bg=fundo)
        botoes.grid(row=4, column=0, columnspan=3, sticky="e", pady=(14, 0))
        self.btn_link: ttk.Button | None = None
        if compromisso.get("link"):
            self.btn_link = ttk.Button(botoes, text="Abrir link", style="PequenoSapo.TButton", command=self.abrir_link)
            self.btn_link.pack(side="left")
            ttk.Button(botoes, text="Concluir", style="Pequeno.TButton", command=self.concluir).pack(
                side="left", padx=(6, 0)
            )
        else:
            ttk.Button(botoes, text="Concluir", style="PequenoSapo.TButton", command=self.concluir).pack(side="left")
        ttk.Button(botoes, text=f"Adiar {MINUTOS_ADIAR} min", style="Pequeno.TButton", command=self.adiar).pack(
            side="left", padx=(6, 0)
        )

    def tamanho(self) -> tuple[int, int]:
        self.top.update_idletasks()
        return self.top.winfo_reqwidth(), self.top.winfo_reqheight()

    def mover(self, x: int, y: int, animar: bool = False) -> None:
        primeira_vez = self._x is None
        self._x, self._y = x, y
        if not primeira_vez:
            self.top.geometry(f"+{x}+{y}")
            return
        # aparece invisível, ganha cantos redondos e a borda colorida, e só então surge
        self.top.geometry(f"+{x + 60 if animar else x}+{y}")
        self.top.attributes("-alpha", 0.0)
        self.top.deiconify()
        self.top.update_idletasks()
        if not win.pintar_moldura(self.top, borda=self.cor):
            # Windows 10: sem cantos redondos do sistema, a borda fica por conta do Tk
            self.corpo.configure(highlightthickness=2, highlightbackground=self.cor)
        self.top.attributes("-alpha", 1.0)
        if animar:
            self._deslizar(0)

    def _deslizar(self, passo: int, passos: int = 8) -> None:
        """Um pulinho de entrada (uma vez só; nada fica animando depois)."""
        if not self.top.winfo_exists():
            return
        falta = 1 - passo / passos
        self.top.geometry(f"+{self._x + int(60 * falta * falta)}+{self._y}")
        if passo < passos:
            # agendado na janela principal: se o aviso fechar no meio, o passo seguinte só não faz nada
            self.app.root.after(16, self._deslizar, passo + 1, passos)

    def abrir_link(self) -> None:
        webbrowser.open(self.c["link"])
        if self.btn_link is not None:
            self.btn_link.configure(text="Link aberto ✓")

    def concluir(self) -> None:
        self.app.executar(lambda: servico.concluir(self.c["id"], caminho=self.app.caminho))
        self.fechar()

    def adiar(self) -> None:
        self.app.executar(lambda: servico.adiar(self.c["id"], MINUTOS_ADIAR, caminho=self.app.caminho))
        self.fechar()

    def fechar(self) -> None:
        if self.top.winfo_exists():
            self.top.destroy()
        self.app.aviso_fechado(self)
