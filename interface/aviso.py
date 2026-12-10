"""Aviso que aparece no canto da tela quando chega a hora de um compromisso."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from datetime import datetime, timedelta
from tkinter import ttk

from nucleo import servico
from nucleo import validacao as v

from .tema import CORES, FONTE, FONTE_SEMI

MINUTOS_ADIAR = 10


class JanelaAviso:
    def __init__(self, app, compromisso: dict):
        self.app = app
        self.c = compromisso
        self._x: int | None = None
        self._y: int | None = None

        atrasado = compromisso["status"] == "atrasado"
        falta = datetime.fromisoformat(compromisso["data_hora"]) - v.agora()
        if atrasado:
            chamada, cor = "CROAC! ISSO FICOU PARA TRÁS", CORES["atrasado"]
        elif compromisso["antecedencia_min"] and falta > timedelta(minutes=1):
            minutos = int(falta.total_seconds() // 60) + 1
            daqui_a = v.formatar_antecedencia(minutos).removesuffix(" antes").upper()
            chamada, cor = f"CROAC! É DAQUI A {daqui_a}", CORES["lima"]
        else:
            chamada, cor = "CROAC! CHEGOU A HORA", CORES["lima"]

        self.top = top = tk.Toplevel(app.root)
        top.withdraw()
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(bg=cor)  # vira a borda colorida
        corpo = tk.Frame(top, bg=CORES["painel"], padx=14, pady=12)
        corpo.pack(fill="both", expand=True, padx=2, pady=2)
        corpo.columnconfigure(1, weight=1)

        tk.Label(corpo, image=app.sapo_aviso, bg=CORES["painel"]).grid(
            row=0, column=0, rowspan=4, sticky="nw", padx=(0, 12)
        )
        tk.Label(corpo, text=chamada, font=(FONTE, 8, "bold"), fg=cor, bg=CORES["painel"]).grid(
            row=0, column=1, sticky="w"
        )
        fechar = tk.Label(
            corpo, text="✕", font=(FONTE, 11), fg=CORES["texto_suave"], bg=CORES["painel"], cursor="hand2"
        )
        fechar.grid(row=0, column=2, sticky="ne", padx=(10, 0))
        fechar.bind("<Button-1>", lambda _evento: self.fechar())

        tk.Label(
            corpo,
            text=compromisso["titulo"],
            font=(FONTE_SEMI, 13),
            fg=CORES["texto"],
            bg=CORES["painel"],
            wraplength=290,
            justify="left",
        ).grid(row=1, column=1, columnspan=2, sticky="w", pady=(2, 0))
        detalhe = compromisso["quando"].capitalize()
        if compromisso["recorrente"]:
            detalhe += f" · {compromisso['repeticao_texto']}"
        tk.Label(corpo, text=detalhe, font=(FONTE, 9), fg=CORES["texto_suave"], bg=CORES["painel"]).grid(
            row=2, column=1, columnspan=2, sticky="w"
        )
        resumo = v.remover_links(compromisso.get("descricao", "").split("\n")[0])
        if resumo:
            if len(resumo) > 110:
                resumo = resumo[:107].rstrip() + "..."
            tk.Label(
                corpo,
                text=resumo,
                font=(FONTE, 9),
                fg=CORES["texto"],
                bg=CORES["painel"],
                wraplength=290,
                justify="left",
            ).grid(row=3, column=1, columnspan=2, sticky="w", pady=(6, 0))

        botoes = tk.Frame(corpo, bg=CORES["painel"])
        botoes.grid(row=4, column=0, columnspan=3, sticky="e", pady=(12, 0))
        self.btn_link: ttk.Button | None = None
        if compromisso.get("link"):
            self.btn_link = ttk.Button(botoes, text="Abrir link", style="Sapo.TButton", command=self.abrir_link)
            self.btn_link.pack(side="left")
            ttk.Button(botoes, text="Concluir", command=self.concluir).pack(side="left", padx=(6, 0))
        else:
            ttk.Button(botoes, text="Concluir", style="Sapo.TButton", command=self.concluir).pack(side="left")
        ttk.Button(botoes, text=f"Adiar {MINUTOS_ADIAR} min", command=self.adiar).pack(side="left", padx=(6, 0))

    def tamanho(self) -> tuple[int, int]:
        self.top.update_idletasks()
        return self.top.winfo_reqwidth(), self.top.winfo_reqheight()

    def mover(self, x: int, y: int, animar: bool = False) -> None:
        primeira_vez = self._x is None
        self._x, self._y = x, y
        if primeira_vez and animar:
            self.top.geometry(f"+{x + 60}+{y}")
            self.top.deiconify()
            self._deslizar(0)
            return
        self.top.geometry(f"+{x}+{y}")
        if primeira_vez:
            self.top.deiconify()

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
