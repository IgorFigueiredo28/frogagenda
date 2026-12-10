"""Formulário para criar ou editar um compromisso."""

from __future__ import annotations

import re
import tkinter as tk
from datetime import date, datetime, time, timedelta
from tkinter import ttk

from nucleo import servico
from nucleo import validacao as v
from nucleo.erros import ErroFrogAgenda

from . import windows as win
from .tema import CORES, F_MES, F_PEQUENA, F_TEXTO, MOLDURA

ROTULOS_REPETICAO = [v.ROTULO_REPETICAO[r] for r in v.REPETICOES]
REPETICAO_POR_ROTULO = {v.ROTULO_REPETICAO[r]: r for r in v.REPETICOES}
ANTECEDENCIAS = (0, 5, 10, 15, 30, 60, 120, 1440)
_DIGITADO = re.compile(r"(\d+)\s*(min|minutos?|h|horas?|dias?)?(\s+antes)?", re.IGNORECASE)


def minutos_digitados(texto: str):
    """'45', '45 min', '2 h' ou '1 dia' em minutos; o resto vai como veio, para a validação explicar."""
    achado = _DIGITADO.fullmatch(texto.strip())
    if not achado:
        return texto
    numero, unidade = int(achado.group(1)), (achado.group(2) or "min").lower()
    if unidade.startswith("h"):
        return numero * 60
    if unidade.startswith("d"):
        return numero * 1440
    return numero


class Formulario:
    def __init__(self, app, compromisso: dict | None = None):
        self.app = app
        self.c = compromisso
        titulo_janela = "Editar compromisso" if compromisso else "Novo compromisso"
        fundo = CORES["fundo"]
        self._antecedencias = {v.formatar_antecedencia(m): m for m in ANTECEDENCIAS}

        self.top = top = tk.Toplevel(app.root)
        top.attributes("-alpha", 0.0)  # só aparece depois de pintar a moldura e centralizar
        top.title(titulo_janela)
        top.configure(bg=fundo)
        top.resizable(False, False)
        top.transient(app.root)

        corpo = tk.Frame(top, bg=fundo, padx=26, pady=20)
        corpo.pack(fill="both", expand=True)
        corpo.columnconfigure(1, weight=1)

        cabecalho = tk.Frame(corpo, bg=fundo)
        cabecalho.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 16))
        tk.Label(cabecalho, image=app.sapo_pequeno, bg=fundo).pack(side="left")
        tk.Label(cabecalho, text=titulo_janela, font=F_MES, fg=CORES["lima"], bg=fundo).pack(side="left", padx=10)

        self.var_titulo = tk.StringVar()
        self.var_data = tk.StringVar()
        self.var_hora = tk.StringVar()
        self.var_antecedencia = tk.StringVar()
        self.var_repeticao = tk.StringVar(value=ROTULOS_REPETICAO[0])

        def rotulo(texto: str, linha: int, topo: bool = False) -> None:
            tk.Label(corpo, text=texto, font=F_TEXTO, fg=CORES["texto_suave"], bg=fundo).grid(
                row=linha, column=0, sticky="nw" if topo else "w", pady=(10 if topo else 5, 5), padx=(0, 16)
            )

        def dica(pai: tk.Misc, texto: str) -> None:
            tk.Label(pai, text=texto, font=F_PEQUENA, fg=CORES["texto_suave"], bg=fundo).pack(side="left", padx=(10, 0))

        rotulo("Título", 1)
        self.ent_titulo = ttk.Entry(corpo, textvariable=self.var_titulo, width=42)
        self.ent_titulo.grid(row=1, column=1, sticky="we", pady=5)

        rotulo("Data", 2)
        linha_data = tk.Frame(corpo, bg=fundo)
        linha_data.grid(row=2, column=1, sticky="w", pady=5)
        self.ent_data = ttk.Entry(linha_data, textvariable=self.var_data, width=11)
        self.ent_data.pack(side="left")
        ttk.Button(linha_data, text="Hoje", style="Fundo.Pequeno.TButton", command=lambda: self._definir_data(0)).pack(
            side="left", padx=(10, 0)
        )
        ttk.Button(
            linha_data, text="Amanhã", style="Fundo.Pequeno.TButton", command=lambda: self._definir_data(1)
        ).pack(side="left", padx=(6, 0))
        dica(linha_data, "dd/mm/aaaa")

        rotulo("Hora", 3)
        linha_hora = tk.Frame(corpo, bg=fundo)
        linha_hora.grid(row=3, column=1, sticky="w", pady=5)
        self.ent_hora = ttk.Entry(linha_hora, textvariable=self.var_hora, width=7)
        self.ent_hora.pack(side="left")
        dica(linha_hora, "HH:MM")

        rotulo("Avisar", 4)
        linha_aviso = tk.Frame(corpo, bg=fundo)
        linha_aviso.grid(row=4, column=1, sticky="w", pady=5)
        self.cmb_antecedencia = ttk.Combobox(
            linha_aviso, textvariable=self.var_antecedencia, values=list(self._antecedencias), width=16
        )
        self.cmb_antecedencia.pack(side="left")
        dica(linha_aviso, "ou digite os minutos")

        rotulo("Repete", 5)
        self.cmb_repeticao = ttk.Combobox(
            corpo, textvariable=self.var_repeticao, values=ROTULOS_REPETICAO, state="readonly", width=24
        )
        self.cmb_repeticao.grid(row=5, column=1, sticky="w", pady=5)
        for lista in (self.cmb_antecedencia, self.cmb_repeticao):
            win.arredondar_lista(lista, borda=CORES["borda"])

        rotulo("Descrição", 6, topo=True)
        self.moldura_descricao = ttk.Frame(corpo, style="Campo.TFrame", padding=(10, 7))
        self.moldura_descricao.grid(row=6, column=1, sticky="we", pady=5)
        self.txt_descricao = tk.Text(
            self.moldura_descricao,
            width=42,
            height=4,
            wrap="word",
            font=F_TEXTO,
            bg=CORES["painel_claro"],
            fg=CORES["texto"],
            insertbackground=CORES["lima"],
            selectbackground=CORES["sapo_escuro"],
            selectforeground=CORES["branco"],
            relief="flat",
            bd=0,
            highlightthickness=0,
        )
        self.txt_descricao.pack(fill="both", expand=True)
        self.txt_descricao.bind("<FocusIn>", lambda _e: self.moldura_descricao.configure(style="CampoFoco.TFrame"))
        self.txt_descricao.bind("<FocusOut>", lambda _e: self.moldura_descricao.configure(style="Campo.TFrame"))
        self.txt_descricao.bind("<Tab>", self._proximo_campo)  # Tab passa de campo, como nos outros
        tk.Label(
            corpo,
            text="Dica: um link aqui vira o botão “Abrir link” no aviso.",
            font=F_PEQUENA,
            fg=CORES["texto_suave"],
            bg=fundo,
        ).grid(row=7, column=1, sticky="w")

        self.lbl_erro = tk.Label(
            corpo, text="", font=F_TEXTO, fg=CORES["perigo"], bg=fundo, wraplength=440, justify="left"
        )
        self.lbl_erro.grid(row=8, column=0, columnspan=2, sticky="w", pady=(10, 0))

        botoes = tk.Frame(corpo, bg=fundo)
        botoes.grid(row=9, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(botoes, text="Cancelar", command=top.destroy).pack(side="left")
        ttk.Button(botoes, text="Salvar", style="Sapo.TButton", command=self.salvar).pack(side="left", padx=(8, 0))

        self._preencher()
        top.bind("<Escape>", lambda _evento: top.destroy())
        for campo in (self.ent_titulo, self.ent_data, self.ent_hora, self.cmb_antecedencia):
            campo.bind("<Return>", lambda _evento: self.salvar())
        top.update_idletasks()  # a janela passa a existir (ainda invisível) e a moldura já sai pintada
        win.acompanhar_moldura(top, **MOLDURA)
        self._centralizar()
        top.attributes("-alpha", 1.0)
        try:
            top.grab_set()
        except tk.TclError:
            pass
        self.ent_titulo.focus_set()

    def _preencher(self) -> None:
        if self.c:
            quando = datetime.fromisoformat(self.c["data_hora"])
            minutos = self.c["antecedencia_min"]
            self.var_titulo.set(self.c["titulo"])
            self.var_repeticao.set(v.ROTULO_REPETICAO[self.c["repeticao"]])
            self.txt_descricao.insert("1.0", self.c.get("descricao", ""))
        else:
            # o dia escolhido no calendário (um dia que já passou vira hoje)
            hoje = date.today()
            dia = max(getattr(self.app, "dia", hoje), hoje)
            if dia == hoje:
                quando = (datetime.now() + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
            else:
                quando = datetime.combine(dia, time(9, 0))
            minutos = 0
        rotulo = v.formatar_antecedencia(minutos)
        if rotulo not in self._antecedencias:  # um valor que veio do Claude, como 45 min
            self._antecedencias[rotulo] = minutos
            ordem = sorted(self._antecedencias.items(), key=lambda par: par[1])
            self._antecedencias = dict(ordem)
            self.cmb_antecedencia.configure(values=list(self._antecedencias))
        self.var_antecedencia.set(rotulo)
        self.var_data.set(quando.strftime("%d/%m/%Y"))
        self.var_hora.set(quando.strftime("%H:%M"))

    def _definir_data(self, dias: int) -> None:
        self.var_data.set((datetime.now() + timedelta(days=dias)).strftime("%d/%m/%Y"))

    def _proximo_campo(self, evento: tk.Event) -> str:
        evento.widget.tk_focusNext().focus_set()
        return "break"

    def _centralizar(self) -> None:
        raiz = self.app.root
        largura, altura = self.top.winfo_reqwidth(), self.top.winfo_reqheight()
        if raiz.winfo_viewable():
            x = raiz.winfo_rootx() + (raiz.winfo_width() - largura) // 2
            y = raiz.winfo_rooty() + (raiz.winfo_height() - altura) // 3
        else:
            x = (self.top.winfo_screenwidth() - largura) // 2
            y = (self.top.winfo_screenheight() - altura) // 3
        self.top.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    def _campos(self) -> dict:
        aviso = self.var_antecedencia.get().strip()
        return {
            "titulo": self.var_titulo.get(),
            "data_hora": v.montar_data_hora_br(self.var_data.get(), self.var_hora.get()),
            "descricao": self.txt_descricao.get("1.0", "end"),
            "antecedencia_min": self._antecedencias[aviso] if aviso in self._antecedencias else minutos_digitados(aviso),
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
