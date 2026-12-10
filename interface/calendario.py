"""Calendário do mês, desenhado num Canvas: o dia escolhido vira uma vitória-régia.

Hoje ganha um anel lima; os dias com compromissos ganham bolinhas embaixo
(lima para o que vem, âmbar para o que ficou para trás, apagada para o que
já foi feito). Dá para usar pelo teclado: setas mudam o dia, Page Up e Page
Down mudam o mês, Home volta para hoje.
"""

from __future__ import annotations

import tkinter as tk
from datetime import date, timedelta
from tkinter import ttk
from typing import Callable

from . import desenho
from .tema import CORES, F_FORTE, F_MES, F_PEQUENA, F_TEXTO, icones

MESES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)
SEMANA = ("dom", "seg", "ter", "qua", "qui", "sex", "sáb")  # a semana brasileira começa no domingo

LARGURA_DIA = 44
ALTURA_DIA = 44
ALTURA_SEMANA = 26
DIAMETRO = 32
MAX_PONTOS = 3
COR_PONTO = {"pendente": CORES["lima"], "atrasado": CORES["atrasado"], "concluido": CORES["apagado"]}

Marcas = dict[date, list[str]]


def nome_do_mes(ano: int, mes: int) -> str:
    return f"{MESES[mes - 1].capitalize()} de {ano}"


def inicio_da_grade(ano: int, mes: int) -> date:
    """O domingo que abre a grade de 6 semanas do mês."""
    primeiro = date(ano, mes, 1)
    return primeiro - timedelta(days=(primeiro.weekday() + 1) % 7)


def somar_meses(ano: int, mes: int, quantos: int) -> tuple[int, int]:
    total = ano * 12 + (mes - 1) + quantos
    return total // 12, total % 12 + 1


class Calendario:
    def __init__(
        self,
        pai: tk.Misc,
        *,
        ao_escolher: Callable[[date], None],
        buscar_marcas: Callable[[date, date], Marcas],
    ):
        self.ao_escolher = ao_escolher
        self.buscar_marcas = buscar_marcas
        self.hoje = date.today()
        self.escolhido = self.hoje
        self.ano, self.mes = self.hoje.year, self.hoje.month
        self.marcas: Marcas = {}
        fundo = CORES["painel"]

        self.quadro = ttk.Frame(pai, style="Cartao.TFrame", padding=(16, 14, 16, 12))
        topo = tk.Frame(self.quadro, bg=fundo)
        topo.pack(side="top", fill="x", pady=(0, 4))
        self.lbl_mes = tk.Label(topo, font=F_MES, fg=CORES["texto"], bg=fundo, anchor="w")
        self.lbl_mes.pack(side="left", padx=(6, 0))
        setas = icones(pai)
        self.btn_seguinte = ttk.Button(
            topo, image=setas["direita"], style="Icone.TButton", command=lambda: self.mudar_mes(1)
        )
        self.btn_seguinte.pack(side="right")
        self.btn_anterior = ttk.Button(
            topo, image=setas["esquerda"], style="Icone.TButton", command=lambda: self.mudar_mes(-1)
        )
        self.btn_anterior.pack(side="right", padx=(0, 2))
        self.btn_hoje = ttk.Button(topo, text="Hoje", style="Pequeno.TButton", command=self.ir_para_hoje)
        self.btn_hoje.pack(side="right", padx=(0, 8))

        self.canvas = c = tk.Canvas(
            self.quadro,
            width=7 * LARGURA_DIA,
            height=ALTURA_SEMANA + 6 * ALTURA_DIA,
            bg=fundo,
            highlightthickness=0,
            bd=0,
            takefocus=True,
        )
        c.pack(side="top")
        self._imagens = {
            "folha": desenho.imagem(c, desenho.vitoria_regia(DIAMETRO, CORES["sapo"])),
            "folha_hoje": desenho.imagem(c, desenho.vitoria_regia(DIAMETRO - 6, CORES["sapo"], CORES["lima"], 3)),
            "anel_hoje": desenho.imagem(c, desenho.anel(DIAMETRO, CORES["lima"], 1.6)),
            "sombra": desenho.imagem(c, desenho.bolinha(DIAMETRO, CORES["painel_claro"])),
            **{status: desenho.imagem(c, desenho.bolinha(5, cor)) for status, cor in COR_PONTO.items()},
        }
        self._sombra: int | None = None
        c.bind("<Button-1>", self._clique)
        c.bind("<Motion>", self._passar)
        c.bind("<Leave>", lambda _evento: self._esconder_sombra())
        for tecla, dias in (("<Left>", -1), ("<Right>", 1), ("<Up>", -7), ("<Down>", 7)):
            c.bind(tecla, lambda _evento, d=dias: self._andar(d))
        c.bind("<Prior>", lambda _evento: self.mudar_mes(-1))
        c.bind("<Next>", lambda _evento: self.mudar_mes(1))
        c.bind("<Home>", lambda _evento: self.ir_para_hoje())
        c.bind("<Return>", lambda _evento: self.ao_escolher(self.escolhido))

    # --- estado ------------------------------------------------------------------------

    @property
    def inicio(self) -> date:
        return inicio_da_grade(self.ano, self.mes)

    @property
    def fim(self) -> date:
        return self.inicio + timedelta(days=41)

    def atualizar(self, hoje: date | None = None) -> None:
        """Busca de novo as bolinhas do mês visível e redesenha (só se algo mudou)."""
        hoje = hoje or date.today()
        marcas = self.buscar_marcas(self.inicio, self.fim)
        estado = (hoje, self.escolhido, self.ano, self.mes, marcas)
        if estado == getattr(self, "_desenhado", None):
            return
        self.hoje, self.marcas = hoje, marcas
        self.desenhar()

    def escolher(self, dia: date, avisar: bool = True) -> None:
        self.escolhido = dia
        if (dia.year, dia.month) != (self.ano, self.mes):
            self.ano, self.mes = dia.year, dia.month
            self.marcas = self.buscar_marcas(self.inicio, self.fim)
        self.desenhar()
        if avisar:
            self.ao_escolher(dia)

    def mudar_mes(self, quantos: int) -> None:
        """Mostra outro mês sem mudar o dia escolhido (a agenda continua nele)."""
        self.ano, self.mes = somar_meses(self.ano, self.mes, quantos)
        self.marcas = self.buscar_marcas(self.inicio, self.fim)
        self.desenhar()

    def ir_para_hoje(self) -> None:
        self.escolher(date.today())

    def _andar(self, dias: int) -> str:
        self.escolher(self.escolhido + timedelta(days=dias))
        return "break"

    # --- desenho ------------------------------------------------------------------------

    def _centro(self, indice: int) -> tuple[float, float]:
        linha, coluna = divmod(indice, 7)
        return coluna * LARGURA_DIA + LARGURA_DIA / 2, ALTURA_SEMANA + linha * ALTURA_DIA + DIAMETRO / 2 + 2

    def desenhar(self) -> None:
        self._desenhado = (self.hoje, self.escolhido, self.ano, self.mes, self.marcas)
        c = self.canvas
        c.delete("all")
        self.lbl_mes.configure(text=nome_do_mes(self.ano, self.mes))
        no_mes_de_hoje = (self.ano, self.mes) == (self.hoje.year, self.hoje.month)
        self.btn_hoje.state(["disabled"] if self.escolhido == self.hoje and no_mes_de_hoje else ["!disabled"])
        for coluna, nome in enumerate(SEMANA):
            c.create_text(
                coluna * LARGURA_DIA + LARGURA_DIA / 2,
                ALTURA_SEMANA / 2 - 2,
                text=nome,
                font=F_PEQUENA,
                fill=CORES["texto_suave"],
            )
        self._sombra = c.create_image(-DIAMETRO, -DIAMETRO, image=self._imagens["sombra"], state="hidden")
        inicio = self.inicio
        for indice in range(42):
            dia = inicio + timedelta(days=indice)
            cx, cy = self._centro(indice)
            escolhido, hoje = dia == self.escolhido, dia == self.hoje
            if escolhido:
                c.create_image(cx, cy, image=self._imagens["folha_hoje" if hoje else "folha"])
            elif hoje:
                c.create_image(cx, cy, image=self._imagens["anel_hoje"])
            if escolhido:
                cor = CORES["preto"]
            elif hoje:
                cor = CORES["lima"]
            elif dia.month != self.mes:
                cor = CORES["apagado"]
            else:
                cor = CORES["texto"]
            c.create_text(
                cx, cy, text=str(dia.day), font=F_FORTE if escolhido or hoje else F_TEXTO, fill=cor, tags=("numero",)
            )
            pontos = self.marcas.get(dia, [])[:MAX_PONTOS]
            primeiro_x = cx - (len(pontos) - 1) * 4
            for k, status in enumerate(pontos):
                c.create_image(primeiro_x + 8 * k, cy + DIAMETRO / 2 + 6, image=self._imagens[status], tags=("ponto",))

    # --- mouse ---------------------------------------------------------------------------

    def _dia_em(self, x: int, y: int) -> date | None:
        if y < ALTURA_SEMANA or not 0 <= x < 7 * LARGURA_DIA:
            return None
        linha = int((y - ALTURA_SEMANA) // ALTURA_DIA)
        if not 0 <= linha < 6:
            return None
        return self.inicio + timedelta(days=linha * 7 + int(x // LARGURA_DIA))

    def _clique(self, evento: tk.Event) -> None:
        self.canvas.focus_set()
        dia = self._dia_em(evento.x, evento.y)
        if dia is not None:
            self.escolher(dia)

    def _passar(self, evento: tk.Event) -> None:
        dia = self._dia_em(evento.x, evento.y)
        if dia is None or dia == self.escolhido or self._sombra is None:
            self._esconder_sombra()
            return
        cx, cy = self._centro((dia - self.inicio).days)
        self.canvas.coords(self._sombra, cx, cy)
        self.canvas.itemconfigure(self._sombra, state="normal")
        self.canvas.configure(cursor="hand2")

    def _esconder_sombra(self) -> None:
        if self._sombra is not None:
            self.canvas.itemconfigure(self._sombra, state="hidden")
        self.canvas.configure(cursor="")
