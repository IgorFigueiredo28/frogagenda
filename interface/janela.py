"""Janela principal do FrogAgenda: o calendário do mês e a agenda do dia escolhido."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import tkinter as tk
import webbrowser
from dataclasses import dataclass, field
from datetime import date, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tkinter import messagebox, ttk

from nucleo import __version__, armazenamento, servico
from nucleo import validacao as v
from nucleo.erros import ErroFrogAgenda

from . import dialogo
from . import windows as win
from .aviso import JanelaAviso
from .bandeja import Bandeja, Recado
from .calendario import MESES, Calendario, Marcas
from .formulario import Formulario
from .icone import ICONE, gerar_ico
from .tema import (
    CORES,
    F_DIA,
    F_FORTE,
    F_HORA,
    F_ITEM,
    F_MARCA,
    F_PEQUENA,
    F_RELOGIO,
    F_TEXTO,
    MOLDURA,
    aplicar_estilo,
    imagem_sapo,
)

log = logging.getLogger("frogagenda.app")

SCRIPT_APP = Path(__file__).resolve().parents[1] / "app.pyw"
MAX_AVISOS_NA_TELA = 4
MAX_PROXIMOS = 5
LIMITE_DO_APP = 5000  # o calendário lista um mês inteiro de repetições
DICA_VAZIO = "Clique em “Novo compromisso” ou peça ao Claude:\n“me lembra dia 12 às 9h de ligar para o dentista”."
RECADO_BANDEJA = (
    "O FrogAgenda segue rodando na bandeja, perto do relógio (às vezes dentro da setinha ^). "
    "Clique no sapinho para abrir de novo."
)


def dia_de(item: dict) -> date:
    return datetime.fromisoformat(item["data_hora"]).date()


def dica_da_bandeja(todos: list[dict]) -> str:
    """O texto que aparece ao parar o mouse no sapinho da bandeja."""
    proximo = next((item for item in todos if item["status"] == "pendente"), None)
    linhas = ["FrogAgenda", f"Próximo: {proximo['quando']}, {proximo['titulo']}" if proximo else "Nada pela frente"]
    atrasados = sum(item["status"] == "atrasado" for item in todos)
    if atrasados:
        linhas.append("1 ficou para trás" if atrasados == 1 else f"{atrasados} ficaram para trás")
    return "\n".join(linhas)


def titulo_do_dia(dia: date, hoje: date) -> str:
    texto = f"{v.DIAS_SEMANA[dia.weekday()]}, {dia.day} de {MESES[dia.month - 1]}"
    if dia.year != hoje.year:
        texto += f" de {dia.year}"
    return texto[0].upper() + texto[1:]


def resumo_do_dia(dia: date, hoje: date, quantos: int, para_tras: int = 0) -> str:
    """'Hoje, com 2 compromissos', 'Amanhã, sem compromissos', 'Há 3 dias, com 1 compromisso'..."""
    diferenca = (dia - hoje).days
    if diferenca == 0:
        quando = "Hoje"
    elif diferenca == 1:
        quando = "Amanhã"
    elif diferenca == -1:
        quando = "Ontem"
    elif diferenca > 1:
        quando = f"Daqui a {diferenca} dias"
    else:
        quando = f"Há {-diferenca} dias"
    texto = f"{quando}, sem compromissos" if quantos == 0 else f"{quando}, com {quantos} compromisso{'s' * (quantos > 1)}"
    if para_tras:
        texto += f" e {para_tras} que ficou para trás" if para_tras == 1 else f" e {para_tras} que ficaram para trás"
    return texto


def dia_curto(dia: date, hoje: date) -> str:
    diferenca = (hoje - dia).days
    if diferenca == 1:
        return "ontem"
    if diferenca == 2:
        return "anteontem"
    return f"{v.DIAS_CURTOS[dia.weekday()]}, {dia:%d/%m}"


@dataclass
class Cartao:
    """Um compromisso desenhado na agenda do dia."""

    item: dict
    quadro: ttk.Frame
    botoes: dict[str, ttk.Button] = field(default_factory=dict)


class AppFrogAgenda:
    def __init__(
        self,
        root: tk.Tk,
        caminho: str | Path | None = None,
        *,
        minimizado: bool = False,
        instancia: win.InstanciaUnica | None = None,
        timers: bool = True,
        bandeja: bool = True,
    ):
        self.root = root
        self.caminho = Path(caminho) if caminho else armazenamento.caminho_padrao()
        self.instancia = instancia
        self.config = armazenamento.ler_config(self.caminho)
        self.silencio = os.environ.get("FROGAGENDA_SILENCIO") == "1"
        self.todos: list[dict] = []  # cada compromisso uma vez, na ocorrência atual
        self.atual: dict[str, str] = {}  # id -> data_hora da ocorrência atual (a que o Concluir marca)
        self.itens_do_dia: list[dict] = []
        self.para_tras: list[dict] = []  # atrasados de dias anteriores, mostrados no dia de hoje
        self.cartoes: list[Cartao] = []
        self.avisos_abertos: list[JanelaAviso] = []
        self.fila_avisos: list[dict] = []
        self._assinatura = None
        self._mensagem_id: str | None = None
        self._desenhado: tuple | None = None  # o que a agenda mostra agora, para não redesenhar à toa
        self.hoje = date.today()
        self.dia = self.hoje

        # a janela nasce invisível: assim a barra de título já aparece pintada, sem piscar branco
        sem_piscar = root.state() == "normal" and not root.winfo_ismapped()
        if sem_piscar:
            root.attributes("-alpha", 0.0)
        root.title("FrogAgenda")
        root.geometry("1100x730")
        root.minsize(940, 660)
        aplicar_estilo(root)
        self.sapo_titulo = imagem_sapo(root, 3)
        self.sapo_aviso = imagem_sapo(root, 3)
        self.sapo_pequeno = imagem_sapo(root, 2)
        self.sapo_vazio = imagem_sapo(root, 5)
        self._definir_icone()

        self.var_inicio = tk.BooleanVar(value=win.inicia_com_windows())
        self.var_som = tk.BooleanVar(value=bool(self.config.get("som", True)))
        self._montar()
        # o sapinho perto do relógio: com a janela fechada, o app continua de olho nos avisos
        self.bandeja: Bandeja | None = None
        if bandeja:
            self.bandeja = Bandeja(
                root,
                ao_clicar=self.mostrar,
                itens=[
                    ("Abrir o FrogAgenda", self.mostrar),
                    ("Novo compromisso", self._novo_pela_bandeja),
                    None,
                    ("Sair", self.sair),
                ],
            )

        root.protocol("WM_DELETE_WINDOW", self.ao_fechar)
        root.report_callback_exception = self._erro_inesperado
        self.recarregar()
        win.acompanhar_moldura(root, **MOLDURA)
        if sem_piscar:
            root.update_idletasks()
            win.pintar_moldura(root, **MOLDURA)
            if minimizado:
                self._esconder()
            root.attributes("-alpha", 1.0)
        elif minimizado:
            self._esconder()
        if timers:
            root.after(1500, self._vigiar_arquivo)
            root.after(800, self._verificar_avisos)
            root.after(30_000, self._a_cada_meio_minuto)

    # --- montagem ------------------------------------------------------------------

    def _definir_icone(self) -> None:
        try:
            if not ICONE.exists():
                gerar_ico(ICONE)
            self.root.iconbitmap(default=str(ICONE))
        except (tk.TclError, OSError):
            self.root.iconphoto(True, self.sapo_pequeno)

    def _montar(self) -> None:
        root = self.root
        fundo, painel = CORES["fundo"], CORES["painel"]

        topo = tk.Frame(root, bg=fundo, padx=26, pady=14)
        topo.pack(side="top", fill="x")
        tk.Label(topo, image=self.sapo_titulo, bg=fundo).pack(side="left")
        marca = tk.Frame(topo, bg=fundo)
        marca.pack(side="left", padx=14)
        tk.Label(marca, text="FrogAgenda", font=F_MARCA, fg=CORES["lima"], bg=fundo).pack(anchor="w")
        tk.Label(
            marca, text="Croac! Seus compromissos, sem perder nenhum pulo.", font=F_TEXTO, fg=CORES["texto_suave"], bg=fundo
        ).pack(anchor="w")
        relogio = tk.Frame(topo, bg=fundo)
        relogio.pack(side="right")
        self.lbl_relogio = tk.Label(relogio, font=F_RELOGIO, fg=CORES["texto"], bg=fundo)
        self.lbl_relogio.pack(anchor="e")
        self.lbl_data_hoje = tk.Label(relogio, font=F_PEQUENA, fg=CORES["texto_suave"], bg=fundo)
        self.lbl_data_hoje.pack(anchor="e")

        rodape = tk.Frame(root, bg=fundo, padx=26, pady=12)
        rodape.pack(side="bottom", fill="x")
        # os controles da direita entram primeiro, para o texto de status nunca espremê-los
        ttk.Button(rodape, text="Sair", command=self.sair).pack(side="right")
        ttk.Checkbutton(rodape, text="Som nos avisos", variable=self.var_som, command=self._alternar_som).pack(
            side="right", padx=(0, 22)
        )
        ttk.Checkbutton(
            rodape, text="Iniciar com o Windows", variable=self.var_inicio, command=self._alternar_inicio
        ).pack(side="right", padx=(0, 18))
        self.lbl_status = tk.Label(rodape, font=F_PEQUENA, fg=CORES["texto_suave"], bg=fundo, anchor="w")
        self.lbl_status.pack(side="left", fill="x", expand=True, padx=(0, 12))

        corpo = tk.Frame(root, bg=fundo, padx=26)
        corpo.pack(side="top", fill="both", expand=True, pady=(2, 0))
        corpo.rowconfigure(0, weight=1)
        corpo.columnconfigure(1, weight=1)

        # esquerda: o mês e os próximos compromissos
        esquerda = tk.Frame(corpo, bg=fundo)
        esquerda.grid(row=0, column=0, sticky="ns", padx=(0, 26))
        self.calendario = Calendario(esquerda, ao_escolher=self.escolher_dia, buscar_marcas=self._marcas)
        self.calendario.quadro.pack(side="top", fill="x")
        proximos = ttk.Frame(esquerda, style="Cartao.TFrame", padding=(22, 16, 22, 10))
        proximos.pack(side="top", fill="both", expand=True, pady=(14, 0))
        tk.Label(proximos, text="Próximos", font=F_FORTE, fg=CORES["texto"], bg=painel).pack(anchor="w")
        self.lista_proximos = tk.Frame(proximos, bg=painel)
        self.lista_proximos.pack(side="top", fill="both", expand=True, pady=(10, 0))

        # direita: a agenda do dia escolhido
        direita = tk.Frame(corpo, bg=fundo)
        direita.grid(row=0, column=1, sticky="nsew")
        cabecalho = tk.Frame(direita, bg=fundo)
        cabecalho.pack(side="top", fill="x", pady=(0, 14))
        ttk.Button(cabecalho, text="+  Novo compromisso", style="Sapo.TButton", command=self.novo).pack(
            side="right", anchor="n", pady=(6, 0)
        )
        self.lbl_dia = tk.Label(cabecalho, font=F_DIA, fg=CORES["texto"], bg=fundo, anchor="w")
        self.lbl_dia.pack(anchor="w")
        self.lbl_resumo = tk.Label(cabecalho, font=F_TEXTO, fg=CORES["texto_suave"], bg=fundo, anchor="w")
        self.lbl_resumo.pack(anchor="w")

        area = tk.Frame(direita, bg=fundo)
        area.pack(side="top", fill="both", expand=True)
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)
        self.rolagem = tk.Canvas(area, bg=fundo, highlightthickness=0, bd=0, yscrollincrement=12)
        self.rolagem.grid(row=0, column=0, sticky="nsew")
        barra = ttk.Scrollbar(area, orient="vertical", command=self.rolagem.yview)
        barra.grid(row=0, column=1, sticky="ns", padx=(10, 0))
        barra.grid_remove()

        def rolar(primeiro: str, ultimo: str) -> None:
            # a barra só aparece quando há mais compromissos do que cabem
            if float(primeiro) <= 0.0 and float(ultimo) >= 1.0:
                barra.grid_remove()
            else:
                barra.grid()
            barra.set(primeiro, ultimo)

        self.rolagem.configure(yscrollcommand=rolar)
        self.lista = tk.Frame(self.rolagem, bg=fundo)
        janela_lista = self.rolagem.create_window(0, 0, window=self.lista, anchor="nw")
        self.lista.bind("<Configure>", lambda _evento: self._ajustar_rolagem())
        self.rolagem.bind(
            "<Configure>", lambda evento: (self.rolagem.itemconfigure(janela_lista, width=evento.width), self._ajustar_rolagem())
        )
        root.bind_all("<MouseWheel>", self._rodinha)

        self.vazio = tk.Frame(area, bg=fundo)
        tk.Label(self.vazio, image=self.sapo_vazio, bg=fundo).pack()
        self.lbl_vazio = tk.Label(self.vazio, font=F_TEXTO, fg=CORES["texto_suave"], bg=fundo, justify="center")
        self.lbl_vazio.pack(pady=(12, 0))

        root.bind("<Control-n>", lambda _evento: self.novo())
        root.bind("<Control-N>", lambda _evento: self.novo())

    # --- dados -------------------------------------------------------------------------

    def recarregar(self, selecionar: date | None = None) -> None:
        self._assinatura = armazenamento.assinatura(self.caminho)
        try:
            resultado = servico.listar(status="todos", caminho=self.caminho, limite=LIMITE_DO_APP)
        except ErroFrogAgenda as erro:
            self._status(str(erro), erro=True, fixo=True)
            return
        self.todos = resultado["compromissos"]
        self.atual = {item["id"]: item["data_hora"] for item in self.todos}
        self.hoje = date.today()
        if selecionar is not None:
            self.dia = selecionar
        self.calendario.escolhido = self.dia
        if selecionar is not None:
            self.calendario.ano, self.calendario.mes = self.dia.year, self.dia.month
        self.calendario.atualizar(self.hoje)
        self._preencher_dia()
        self._preencher_proximos()
        if self.bandeja is not None:
            self.bandeja.dica(dica_da_bandeja(self.todos))
        self._atualizar_relogio()
        if self._mensagem_id is None:
            self._status_padrao()

    def _marcas(self, inicio: date, fim: date) -> Marcas:
        """As bolinhas do calendário: a situação de cada compromisso, dia a dia."""
        try:
            resultado = servico.listar(
                inicio=inicio.isoformat(), fim=fim.isoformat(), status="todos", caminho=self.caminho, limite=LIMITE_DO_APP
            )
        except ErroFrogAgenda as erro:
            log.warning("Não deu para marcar o calendário: %s", erro)
            return {}
        marcas: Marcas = {}
        for item in resultado["compromissos"]:
            marcas.setdefault(dia_de(item), []).append(item["status"])
        return marcas

    def escolher_dia(self, dia: date) -> None:
        self.dia = dia
        if self.calendario.escolhido != dia:
            self.calendario.escolher(dia, avisar=False)
        self._preencher_dia()

    def _pode_concluir(self, item: dict) -> bool:
        """Só a ocorrência atual de uma repetição pode ser concluída (é ela que o núcleo marca)."""
        return item["status"] != "concluido" and self.atual.get(item["id"]) == item["data_hora"]

    # --- agenda do dia -------------------------------------------------------------------

    def _preencher_dia(self) -> None:
        dia, hoje = self.dia, self.hoje
        try:
            resultado = servico.listar(
                inicio=dia.isoformat(), fim=dia.isoformat(), status="todos", caminho=self.caminho, limite=LIMITE_DO_APP
            )
        except ErroFrogAgenda as erro:
            self._status(str(erro), erro=True)
            return
        self.itens_do_dia = resultado["compromissos"]
        self.para_tras = [i for i in self.todos if dia == hoje and i["status"] == "atrasado" and dia_de(i) < dia]
        self.lbl_dia.configure(text=titulo_do_dia(dia, hoje))
        self.lbl_resumo.configure(text=resumo_do_dia(dia, hoje, len(self.itens_do_dia), len(self.para_tras)))

        def chave(item: dict) -> tuple:
            return tuple(item.get(campo) for campo in ("id", "data_hora", "status", "titulo", "descricao", "aviso", "repeticao")) + (
                self._pode_concluir(item),
            )

        desenho = (dia, hoje, tuple(map(chave, self.para_tras)), tuple(map(chave, self.itens_do_dia)))
        if desenho == self._desenhado:
            return  # nada mudou: não refaz os cartões (um clique no meio não se perde)
        self._desenhado = desenho

        for filho in self.lista.winfo_children():
            filho.destroy()
        self.cartoes = []
        fundo = CORES["fundo"]
        if self.para_tras:
            tk.Label(self.lista, text="Ficou para trás", font=F_FORTE, fg=CORES["atrasado"], bg=fundo).pack(
                anchor="w", pady=(0, 8)
            )
            for item in self.para_tras:
                self._novo_cartao(item, mostrar_dia=True)
            tk.Label(self.lista, text="Hoje", font=F_FORTE, fg=CORES["texto"], bg=fundo).pack(anchor="w", pady=(8, 8))
            if not self.itens_do_dia:
                tk.Label(
                    self.lista, text="Nada mais marcado para hoje.", font=F_TEXTO, fg=CORES["texto_suave"], bg=fundo
                ).pack(anchor="w")
        for item in self.itens_do_dia:
            self._novo_cartao(item)

        if self.itens_do_dia or self.para_tras:
            self.vazio.place_forget()
        else:
            texto = "Nenhum compromisso neste dia."
            if dia >= hoje:
                texto += "\n" + DICA_VAZIO
            self.lbl_vazio.configure(text=texto)
            self.vazio.place(relx=0.5, rely=0.42, anchor="center")
        self.rolagem.yview_moveto(0)

    def _novo_cartao(self, item: dict, mostrar_dia: bool = False) -> Cartao:
        fundo = CORES["painel"]
        feito = item["status"] == "concluido"
        atrasado = item["status"] == "atrasado"
        estilo = "ItemFeito.TFrame" if feito else "ItemAtrasado.TFrame" if atrasado else "Item.TFrame"
        quadro = ttk.Frame(self.lista, style=estilo, padding=(20, 16, 20, 16))
        quadro.pack(fill="x", pady=(0, 10))
        quadro.columnconfigure(1, weight=1)
        cartao = Cartao(item, quadro)
        momento = datetime.fromisoformat(item["data_hora"])

        coluna = tk.Frame(quadro, bg=fundo)
        coluna.grid(row=0, column=0, rowspan=4, sticky="nw", padx=(0, 20))
        cor_hora = CORES["apagado"] if feito else CORES["atrasado"] if atrasado else CORES["lima"]
        tk.Label(coluna, text=f"{momento:%H:%M}", font=F_HORA, fg=cor_hora, bg=fundo).pack(anchor="w")
        if mostrar_dia:
            tk.Label(coluna, text=dia_curto(momento.date(), self.hoje), font=F_PEQUENA, fg=CORES["texto_suave"], bg=fundo).pack(
                anchor="w"
            )

        titulo = tk.Label(
            quadro,
            text=item["titulo"],
            font=F_ITEM,
            fg=CORES["texto_suave"] if feito else CORES["texto"],
            bg=fundo,
            anchor="w",
            justify="left",
        )
        titulo.grid(row=0, column=1, sticky="w", pady=(2, 0))
        etiquetas = tk.Frame(quadro, bg=fundo)
        etiquetas.grid(row=1, column=1, sticky="w", pady=(6, 0))
        chips = []
        if feito:
            chips.append(("concluído", "ChipFeito.TLabel"))
        elif atrasado:
            chips.append(("atrasado", "ChipAtrasado.TLabel"))
        if item["recorrente"]:
            chips.append((item["repeticao_texto"], "Chip.TLabel"))
        chips.append((f"aviso {item['aviso']}", "Chip.TLabel"))
        for texto, estilo_chip in chips:
            ttk.Label(etiquetas, text=texto, style=estilo_chip).pack(side="left", padx=(0, 6))

        textos = [titulo]
        descricao = v.remover_links(item.get("descricao", ""))
        if descricao:
            if len(descricao) > 240:
                descricao = descricao[:237].rstrip() + "..."
            rotulo = tk.Label(
                quadro, text=descricao, font=F_TEXTO, fg=CORES["texto_suave"], bg=fundo, anchor="w", justify="left"
            )
            rotulo.grid(row=2, column=1, sticky="w", pady=(10, 0))
            textos.append(rotulo)

        acoes = tk.Frame(quadro, bg=fundo)
        acoes.grid(row=3, column=1, sticky="w", pady=(14, 0))

        def botao(texto: str, estilo_botao: str, comando) -> None:
            cartao.botoes[texto] = ttk.Button(acoes, text=texto, style=estilo_botao, command=comando)
            cartao.botoes[texto].pack(side="left", padx=(0, 6))

        if item.get("link"):
            botao("Abrir link", "PequenoSapo.TButton", lambda: webbrowser.open(item["link"]))
        if self._pode_concluir(item):
            botao("Concluir", "Pequeno.TButton" if item.get("link") else "PequenoSapo.TButton", lambda: self.concluir(item))
        botao("Editar", "Pequeno.TButton", lambda: self.editar(item))
        botao("Excluir", "PequenoPerigo.TButton", lambda: self.excluir(item))

        def acompanhar_largura(evento: tk.Event) -> None:
            largura = max(180, evento.width - coluna.winfo_reqwidth() - 62)
            for rotulo_texto in textos:
                rotulo_texto.configure(wraplength=largura)

        quadro.bind("<Configure>", acompanhar_largura)
        for alvo in (quadro, coluna, titulo, *coluna.winfo_children()):
            alvo.bind("<Double-Button-1>", lambda _evento: self.editar(item))
        self.cartoes.append(cartao)
        return cartao

    def _preencher_proximos(self) -> None:
        proximos = [item for item in self.todos if item["status"] != "concluido"][:MAX_PROXIMOS]
        desenho = tuple((i["id"], i["quando"], i["status"], i["titulo"]) for i in proximos)
        if desenho == getattr(self, "_proximos_desenhados", None):
            return
        self._proximos_desenhados = desenho
        for filho in self.lista_proximos.winfo_children():
            filho.destroy()
        painel = CORES["painel"]
        if not proximos:
            tk.Label(
                self.lista_proximos,
                text="Nada pela frente.\nA lagoa está calma.",
                font=F_TEXTO,
                fg=CORES["texto_suave"],
                bg=painel,
                justify="left",
            ).pack(anchor="w")
            return
        for item in proximos:
            linha = tk.Frame(self.lista_proximos, bg=painel, cursor="hand2")
            linha.pack(fill="x", pady=(0, 10))
            cor_quando = CORES["atrasado"] if item["status"] == "atrasado" else CORES["texto_suave"]
            quando = tk.Label(linha, text=item["quando"].capitalize(), font=F_PEQUENA, fg=cor_quando, bg=painel, anchor="w")
            quando.pack(anchor="w")
            titulo = tk.Label(
                linha, text=item["titulo"], font=F_TEXTO, fg=CORES["texto"], bg=painel, anchor="w", justify="left", wraplength=270
            )
            titulo.pack(anchor="w")
            for alvo in (linha, quando, titulo):
                alvo.bind("<Button-1>", lambda _evento, d=dia_de(item): self.escolher_dia(d))
                alvo.bind("<Enter>", lambda _evento, t=titulo: t.configure(fg=CORES["lima"]))
                alvo.bind("<Leave>", lambda _evento, t=titulo: t.configure(fg=CORES["texto"]))

    def _ajustar_rolagem(self) -> None:
        self.rolagem.configure(scrollregion=(0, 0, self.rolagem.winfo_width(), self.lista.winfo_reqheight()))

    def _rodinha(self, evento: tk.Event) -> None:
        """A roda do mouse rola a agenda quando o ponteiro está sobre ela (cartões incluídos)."""
        alvo, agenda = str(self.root.tk.call("winfo", "containing", evento.x_root, evento.y_root)), str(self.rolagem)
        if alvo != agenda and not alvo.startswith(agenda + "."):
            return
        if self.lista.winfo_reqheight() > self.rolagem.winfo_height():
            self.rolagem.yview_scroll(-round(evento.delta / 40), "units")

    # --- ações -------------------------------------------------------------------------

    def novo(self) -> None:
        Formulario(self)

    def editar(self, item: dict) -> None:
        # uma repetição é editada a partir da ocorrência atual: editar vale para a série toda
        atual = next((i for i in self.todos if i["id"] == item["id"]), item)
        Formulario(self, atual)

    def concluir(self, item: dict) -> None:
        if self._pode_concluir(item):
            self.executar(lambda: servico.concluir(item["id"], caminho=self.caminho))

    def excluir(self, item: dict) -> None:
        serie = " Isso apaga todas as repetições." if item["recorrente"] else ""
        confirmado = dialogo.confirmar(
            self.root,
            f"Excluir “{item['titulo']}”?",
            f"{item['quando'].capitalize()}.{serie} Não dá para desfazer.",
            sim="Excluir",
            perigo=True,
            imagem=self.sapo_pequeno,
        )
        if confirmado:
            self.executar(lambda: servico.excluir(item["id"], caminho=self.caminho))

    def executar(self, acao) -> dict | None:
        try:
            resultado = acao()
        except ErroFrogAgenda as erro:
            self.recarregar()
            self._status(str(erro), erro=True)
            return None
        self.recarregar()
        self._status(resultado.get("mensagem", "Pronto."))
        return resultado

    def depois_de_salvar(self, resultado: dict) -> None:
        self.recarregar(selecionar=dia_de(resultado["compromisso"]))
        self._status(resultado["mensagem"])
        if resultado.get("avisos"):
            dialogo.informar(
                self.root, "Croac! Fique de olho", "\n\n".join(resultado["avisos"]), imagem=self.sapo_pequeno
            )

    # --- avisos ----------------------------------------------------------------------

    def mostrar_aviso(self, compromisso: dict) -> None:
        if any(aviso.c["id"] == compromisso["id"] for aviso in self.avisos_abertos):
            return
        if len(self.avisos_abertos) >= MAX_AVISOS_NA_TELA:
            self.fila_avisos.append(compromisso)
            return
        aviso = JanelaAviso(self, compromisso)
        self.avisos_abertos.append(aviso)
        self.reposicionar_avisos(novo=aviso)
        if not self.silencio and self.var_som.get():
            win.tocar_som()

    def aviso_fechado(self, aviso: JanelaAviso) -> None:
        if aviso in self.avisos_abertos:
            self.avisos_abertos.remove(aviso)
        self.reposicionar_avisos()
        if self.fila_avisos and len(self.avisos_abertos) < MAX_AVISOS_NA_TELA:
            self.mostrar_aviso(self.fila_avisos.pop(0))

    def reposicionar_avisos(self, novo: JanelaAviso | None = None) -> None:
        _esquerda, _topo, direita, baixo = win.area_de_trabalho(self.root)
        y = baixo - 16
        for aviso in self.avisos_abertos:
            largura, altura = aviso.tamanho()
            y -= altura
            aviso.mover(direita - largura - 16, y, animar=aviso is novo)
            y -= 10

    # --- relógios ---------------------------------------------------------------------

    def checar_arquivo(self) -> None:
        """Recarrega se o arquivo mudou (por exemplo, o Claude criou algo pelo MCP)."""
        if armazenamento.assinatura(self.caminho) != self._assinatura:
            self.recarregar()
        if self.instancia and self.instancia.foi_pedido_mostrar():
            self.mostrar()

    def _vigiar_arquivo(self) -> None:
        try:
            self.checar_arquivo()
        except Exception:
            log.exception("Falha ao vigiar o arquivo")
        finally:
            self.root.after(1500, self._vigiar_arquivo)

    def _verificar_avisos(self) -> None:
        try:
            self._atualizar_relogio()
            for compromisso in servico.verificar_avisos(caminho=self.caminho):
                self.mostrar_aviso(compromisso)
        except ErroFrogAgenda as erro:
            log.warning("Não deu para verificar os avisos: %s", erro)
        except Exception:
            log.exception("Falha ao verificar os avisos")
        finally:
            self.root.after(5000, self._verificar_avisos)

    def _a_cada_meio_minuto(self) -> None:
        try:
            hoje = date.today()
            if hoje != self.hoje and self.dia == self.hoje:
                self.recarregar(selecionar=hoje)  # passou da meia-noite: a agenda acompanha o novo hoje
            else:
                self.recarregar()  # atualiza quem ficou atrasado e o "hoje" do calendário
        finally:
            self.root.after(30_000, self._a_cada_meio_minuto)

    def _atualizar_relogio(self) -> None:
        agora = datetime.now()
        self.lbl_relogio.configure(text=f"{agora:%H:%M}")
        self.lbl_data_hoje.configure(text=f"{v.DIAS_SEMANA[agora.weekday()]}, {agora.day} de {MESES[agora.month - 1]}")

    # --- barra de status e preferências --------------------------------------------

    def _status(self, texto: str, erro: bool = False, fixo: bool = False) -> None:
        self.lbl_status.configure(text=texto, fg=CORES["perigo"] if erro else CORES["lima"])
        if self._mensagem_id is not None:
            self.root.after_cancel(self._mensagem_id)
            self._mensagem_id = None
        if not fixo:
            self._mensagem_id = self.root.after(7000, self._fim_da_mensagem)

    def _fim_da_mensagem(self) -> None:
        self._mensagem_id = None
        self._status_padrao()

    def _status_padrao(self) -> None:
        self.lbl_status.configure(text=f"Dados em {self._caminho_curto()}", fg=CORES["texto_suave"])

    def _caminho_curto(self) -> str:
        try:
            return str(Path("Documentos") / self.caminho.relative_to(armazenamento.pasta_documentos()))
        except ValueError:
            texto = str(self.caminho)
            return texto if len(texto) <= 60 else "..." + texto[-57:]

    def _alternar_inicio(self) -> None:
        ativo = self.var_inicio.get()
        try:
            win.definir_inicio_com_windows(ativo, SCRIPT_APP)
        except OSError as erro:
            self.var_inicio.set(win.inicia_com_windows())
            self._status(f"Não consegui mudar a inicialização: {erro}", erro=True)
            return
        if ativo:
            self._status("Pronto: quando o Windows iniciar, o FrogAgenda abre direto na bandeja, perto do relógio.")
        else:
            self._status("O FrogAgenda não abre mais junto com o Windows.")

    def _alternar_som(self) -> None:
        self.config["som"] = bool(self.var_som.get())
        armazenamento.gravar_config(self.config, self.caminho)

    # --- janela ------------------------------------------------------------------------

    @property
    def na_bandeja(self) -> bool:
        return self.bandeja is not None and self.bandeja.ativa

    def mostrar(self) -> None:
        self.root.deiconify()  # vale para a janela escondida na bandeja e para a minimizada
        self.root.lift()
        self.root.focus_force()

    def _esconder(self) -> None:
        if self.na_bandeja:
            self.root.withdraw()  # sai da barra de tarefas; o sapinho da bandeja traz de volta
        else:
            self.root.iconify()  # sem bandeja, minimizar é o jeito de não sumir de vez

    def ao_fechar(self) -> None:
        """O X fecha a janela, mas o app continua rodando na bandeja para avisar dos compromissos."""
        self._esconder()
        if self.na_bandeja and not self.config.get("avisou_bandeja"):
            self.config["avisou_bandeja"] = True
            armazenamento.gravar_config(self.config, self.caminho)
            Recado(self.root, "O sapo continua de olho", RECADO_BANDEJA, imagem=self.sapo_aviso)

    def _novo_pela_bandeja(self) -> None:
        self.mostrar()
        self.root.update_idletasks()  # o formulário se centraliza na janela já visível
        self.novo()

    def sair(self) -> None:
        confirmado = dialogo.confirmar(
            self.root,
            "Sair do FrogAgenda?",
            "Com o app fechado, os avisos não aparecem. O Claude continua podendo ver e criar compromissos.",
            sim="Sair",
            nao="Continuar aberto",
            imagem=self.sapo_pequeno,
        )
        if confirmado:
            if self.bandeja is not None:
                self.bandeja.remover()
            self.root.destroy()

    def _erro_inesperado(self, tipo, valor, rastro) -> None:
        log.error("Erro inesperado na interface", exc_info=(tipo, valor, rastro))
        messagebox.showerror(
            "Ops, o sapo escorregou",
            f"{valor}\n\nOs detalhes ficaram em {self.caminho.parent / 'logs' / 'app.log'}.",
            parent=self.root,
        )


def _configurar_log(pasta: Path) -> None:
    pasta_logs = pasta / "logs"
    pasta_logs.mkdir(parents=True, exist_ok=True)
    manipuladores: list[logging.Handler] = [
        RotatingFileHandler(pasta_logs / "app.log", maxBytes=512_000, backupCount=2, encoding="utf-8")
    ]
    if sys.stderr is not None:  # o pythonw não tem console
        manipuladores.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=manipuladores,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FrogAgenda: compromissos com avisos no Windows.")
    parser.add_argument(
        "--minimizado", action="store_true", help="abre escondido na bandeja (ao iniciar com o Windows)"
    )
    parser.add_argument("--arquivo", help="usa outro arquivo de compromissos (para testes)")
    args = parser.parse_args(argv)

    caminho = Path(args.arquivo).resolve() if args.arquivo else armazenamento.caminho_padrao()
    _configurar_log(caminho.parent)
    win.preparar_processo()
    instancia = win.InstanciaUnica(caminho.parent)
    if not instancia.adquirir():
        instancia.pedir_para_mostrar()
        log.info("Já havia um FrogAgenda aberto; pedi para ele aparecer.")
        return 0
    root = tk.Tk()
    AppFrogAgenda(root, caminho, minimizado=args.minimizado, instancia=instancia)
    log.info("FrogAgenda %s aberto; arquivo %s", __version__, caminho)
    root.mainloop()
    return 0
