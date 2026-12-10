"""Formulário para criar ou editar um compromisso."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime, timedelta
from tkinter import ttk

from nucleo import servico
from nucleo import validacao as v
from nucleo.erros import ErroFrogAgenda

from .tema import CORES, FONTE, FONTE_SEMI

ROTULOS_REPETICAO = [v.ROTULO_REPETICAO[r] for r in v.REPETICOES]
REPETICAO_POR_ROTULO = {v.ROTULO_REPETICAO[r]: r for r in v.REPETICOES}


class Formulario:
    def __init__(self, app, compromisso: dict | None = None):
        self.app = app
        self.c = compromisso
        titulo_janela = "Editar compromisso" if compromisso else "Novo compromisso"

        self.top = top = tk.Toplevel(app.root)
        top.title(titulo_janela)
        top.configure(bg=CORES["fundo"])
        top.resizable(False, False)
        top.transient(app.root)

        corpo = tk.Frame(top, bg=CORES["fundo"], padx=22, pady=18)
        corpo.pack(fill="both", expand=True)
        corpo.columnconfigure(1, weight=1)

        cabecalho = tk.Frame(corpo, bg=CORES["fundo"])
        cabecalho.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 14))
        tk.Label(cabecalho, image=app.sapo_pequeno, bg=CORES["fundo"]).pack(side="left")
        tk.Label(cabecalho, text=titulo_janela, font=(FONTE_SEMI, 15), fg=CORES["lima"], bg=CORES["fundo"]).pack(
            side="left", padx=10
        )

        self.var_titulo = tk.StringVar()
        self.var_data = tk.StringVar()
        self.var_hora = tk.StringVar()
        self.var_antecedencia = tk.StringVar(value="0")
        self.var_repeticao = tk.StringVar(value=ROTULOS_REPETICAO[0])

        def rotulo(texto: str, linha: int, topo: bool = False) -> None:
            tk.Label(corpo, text=texto, font=(FONTE, 10), fg=CORES["texto_suave"], bg=CORES["fundo"]).grid(
                row=linha, column=0, sticky="nw" if topo else "w", pady=5, padx=(0, 14)
            )

        def dica(pai: tk.Misc, texto: str) -> None:
            tk.Label(pai, text=texto, font=(FONTE, 9), fg=CORES["texto_suave"], bg=CORES["fundo"]).pack(
                side="left", padx=(8, 0)
            )

        rotulo("Título", 1)
        self.ent_titulo = ttk.Entry(corpo, textvariable=self.var_titulo, width=44)
        self.ent_titulo.grid(row=1, column=1, sticky="we", pady=5)

        rotulo("Data", 2)
        linha_data = tk.Frame(corpo, bg=CORES["fundo"])
        linha_data.grid(row=2, column=1, sticky="w", pady=5)
        self.ent_data = ttk.Entry(linha_data, textvariable=self.var_data, width=12)
        self.ent_data.pack(side="left")
        ttk.Button(linha_data, text="Hoje", command=lambda: self._definir_data(0)).pack(side="left", padx=(8, 0))
        ttk.Button(linha_data, text="Amanhã", command=lambda: self._definir_data(1)).pack(side="left", padx=(6, 0))
        dica(linha_data, "dd/mm/aaaa")

        rotulo("Hora", 3)
        linha_hora = tk.Frame(corpo, bg=CORES["fundo"])
        linha_hora.grid(row=3, column=1, sticky="w", pady=5)
        self.ent_hora = ttk.Entry(linha_hora, textvariable=self.var_hora, width=8)
        self.ent_hora.pack(side="left")
        dica(linha_hora, "HH:MM")

        rotulo("Avisar", 4)
        linha_aviso = tk.Frame(corpo, bg=CORES["fundo"])
        linha_aviso.grid(row=4, column=1, sticky="w", pady=5)
        self.spin_antecedencia = ttk.Spinbox(
            linha_aviso, from_=0, to=v.ANTECEDENCIA_MAX, increment=5, textvariable=self.var_antecedencia, width=7
        )
        self.spin_antecedencia.pack(side="left")
        dica(linha_aviso, "minutos antes (0 = na hora)")

        rotulo("Repete", 5)
        ttk.Combobox(
            corpo, textvariable=self.var_repeticao, values=ROTULOS_REPETICAO, state="readonly", width=26
        ).grid(row=5, column=1, sticky="w", pady=5)

        rotulo("Descrição", 6, topo=True)
        self.txt_descricao = tk.Text(
            corpo,
            width=44,
            height=4,
            wrap="word",
            font=(FONTE, 10),
            bg=CORES["painel_claro"],
            fg=CORES["texto"],
            insertbackground=CORES["lima"],
            relief="flat",
            padx=8,
            pady=6,
            highlightthickness=1,
            highlightbackground=CORES["borda"],
            highlightcolor=CORES["sapo"],
        )
        self.txt_descricao.grid(row=6, column=1, sticky="we", pady=5)
        tk.Label(
            corpo,
            text="Dica: um link aqui vira o botão “Abrir link” no aviso.",
            font=(FONTE, 9),
            fg=CORES["texto_suave"],
            bg=CORES["fundo"],
        ).grid(row=7, column=1, sticky="w")

        self.lbl_erro = tk.Label(
            corpo, text="", font=(FONTE, 9), fg=CORES["perigo"], bg=CORES["fundo"], wraplength=430, justify="left"
        )
        self.lbl_erro.grid(row=8, column=0, columnspan=2, sticky="w", pady=(8, 0))

        botoes = tk.Frame(corpo, bg=CORES["fundo"])
        botoes.grid(row=9, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(botoes, text="Cancelar", command=top.destroy).pack(side="left")
        ttk.Button(botoes, text="Salvar", style="Sapo.TButton", command=self.salvar).pack(side="left", padx=(8, 0))

        self._preencher()
        top.bind("<Escape>", lambda _evento: top.destroy())
        for campo in (self.ent_titulo, self.ent_data, self.ent_hora, self.spin_antecedencia):
            campo.bind("<Return>", lambda _evento: self.salvar())
        self._centralizar()
        try:
            top.grab_set()
        except tk.TclError:
            pass
        self.ent_titulo.focus_set()

    def _preencher(self) -> None:
        if self.c:
            quando = datetime.fromisoformat(self.c["data_hora"])
            self.var_titulo.set(self.c["titulo"])
            self.var_antecedencia.set(str(self.c["antecedencia_min"]))
            self.var_repeticao.set(v.ROTULO_REPETICAO[self.c["repeticao"]])
            self.txt_descricao.insert("1.0", self.c.get("descricao", ""))
        else:
            quando = (datetime.now() + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        self.var_data.set(quando.strftime("%d/%m/%Y"))
        self.var_hora.set(quando.strftime("%H:%M"))

    def _definir_data(self, dias: int) -> None:
        self.var_data.set((datetime.now() + timedelta(days=dias)).strftime("%d/%m/%Y"))

    def _centralizar(self) -> None:
        self.top.update_idletasks()
        raiz = self.app.root
        x = raiz.winfo_rootx() + (raiz.winfo_width() - self.top.winfo_reqwidth()) // 2
        y = raiz.winfo_rooty() + (raiz.winfo_height() - self.top.winfo_reqheight()) // 3
        self.top.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    def _campos(self) -> dict:
        return {
            "titulo": self.var_titulo.get(),
            "data_hora": v.montar_data_hora_br(self.var_data.get(), self.var_hora.get()),
            "descricao": self.txt_descricao.get("1.0", "end"),
            "antecedencia_min": self.var_antecedencia.get(),
            "repeticao": REPETICAO_POR_ROTULO[self.var_repeticao.get()],
        }

    def _mudancas(self, campos: dict) -> dict:
        """Na edição, manda só o que mudou (assim um aviso já dado não é repetido à toa)."""
        mudou = {}
        if v.validar_titulo(campos["titulo"]) != self.c["titulo"]:
            mudou["titulo"] = campos["titulo"]
        if v.iso(v.interpretar_data_hora(campos["data_hora"])) != self.c["data_hora"]:
            mudou["data_hora"] = campos["data_hora"]
        if v.validar_descricao(campos["descricao"]) != self.c.get("descricao", ""):
            mudou["descricao"] = campos["descricao"]
        if v.validar_antecedencia(campos["antecedencia_min"]) != self.c["antecedencia_min"]:
            mudou["antecedencia_min"] = campos["antecedencia_min"]
        if campos["repeticao"] != self.c["repeticao"]:
            mudou["repeticao"] = campos["repeticao"]
        return mudou

    def salvar(self) -> None:
        try:
            campos = self._campos()
            if self.c:
                mudancas = self._mudancas(campos)
                if not mudancas:
                    self.top.destroy()
                    return
                resultado = servico.editar(self.c["id"], mudancas, caminho=self.app.caminho)
            else:
                resultado = servico.criar(**campos, caminho=self.app.caminho)
        except ErroFrogAgenda as erro:
            self.lbl_erro.configure(text=str(erro))
            return
        self.top.destroy()
        self.app.depois_de_salvar(resultado)
