"""Janela principal do FrogAgenda (tkinter, tema de sapo)."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import tkinter as tk
import webbrowser
from datetime import date, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tkinter import messagebox, ttk

from nucleo import __version__, armazenamento, servico
from nucleo import validacao as v
from nucleo.erros import ErroFrogAgenda

from . import windows as win
from .aviso import JanelaAviso
from .formulario import Formulario
from .icone import ICONE, gerar_ico
from .tema import CORES, FONTE, FONTE_SEMI, aplicar_estilo, imagem_sapo

log = logging.getLogger("frogagenda.app")

SCRIPT_APP = Path(__file__).resolve().parents[1] / "app.pyw"
MAX_AVISOS_NA_TELA = 4
FILTROS = (
    ("pendente", "Pendentes"),
    ("atrasado", "Atrasados"),
    ("concluido", "Concluídos"),
    ("todos", "Todos"),
)
ROTULO_STATUS = {"pendente": "pendente", "atrasado": "atrasado", "concluido": "concluído"}
VAZIO_POR_FILTRO = {
    "pendente": "Nada pendente. A lagoa está calma.\nClique em “+ Novo” ou peça ao Claude:\n“me lembra amanhã às 9h de ligar para o dentista”.",
    "atrasado": "Nenhum atraso. Croac!",
    "concluido": "Nada concluído ainda.",
    "todos": "Nenhum compromisso ainda.\nClique em “+ Novo” ou peça ao Claude.",
}


class AppFrogAgenda:
    def __init__(
        self,
        root: tk.Tk,
        caminho: str | Path | None = None,
        *,
        minimizado: bool = False,
        instancia: win.InstanciaUnica | None = None,
        timers: bool = True,
    ):
        self.root = root
        self.caminho = Path(caminho) if caminho else armazenamento.caminho_padrao()
        self.instancia = instancia
        self.config = armazenamento.ler_config(self.caminho)
        self.silencio = os.environ.get("FROGAGENDA_SILENCIO") == "1"
        self.itens: dict[str, dict] = {}
        self.todos: list[dict] = []
        self.avisos_abertos: list[JanelaAviso] = []
        self.fila_avisos: list[dict] = []
        self._assinatura = None
        self._mensagem_id: str | None = None

        root.title("FrogAgenda")
        root.geometry("960x620")
        root.minsize(780, 500)
        aplicar_estilo(root)
        self.sapo_titulo = imagem_sapo(root, 3)
        self.sapo_aviso = imagem_sapo(root, 3)
        self.sapo_pequeno = imagem_sapo(root, 2)
        self.sapo_vazio = imagem_sapo(root, 5)
        self._definir_icone()

        self.filtro = tk.StringVar(value="pendente")
        self.var_inicio = tk.BooleanVar(value=win.inicia_com_windows())
        self.var_som = tk.BooleanVar(value=bool(self.config.get("som", True)))
        self._montar()

        root.protocol("WM_DELETE_WINDOW", self.ao_fechar)
        root.report_callback_exception = self._erro_inesperado
        self.recarregar()
        if minimizado:
            root.iconify()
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

        topo = tk.Frame(root, bg=CORES["fundo"], padx=22, pady=16)
        topo.pack(side="top", fill="x")
        tk.Label(topo, image=self.sapo_titulo, bg=CORES["fundo"]).pack(side="left")
        textos = tk.Frame(topo, bg=CORES["fundo"])
        textos.pack(side="left", padx=14)
        tk.Label(textos, text="FrogAgenda", font=(FONTE_SEMI, 20), fg=CORES["lima"], bg=CORES["fundo"]).pack(
            anchor="w"
        )
        tk.Label(
            textos,
            text="Croac! Seus compromissos, sem perder nenhum pulo.",
            font=(FONTE, 10),
            fg=CORES["texto_suave"],
            bg=CORES["fundo"],
        ).pack(anchor="w")
        self.lbl_relogio = tk.Label(topo, font=(FONTE, 10), fg=CORES["texto_suave"], bg=CORES["fundo"])
        self.lbl_relogio.pack(side="right", anchor="n")

        barra = tk.Frame(root, bg=CORES["fundo"], padx=22)
        barra.pack(side="top", fill="x", pady=(0, 12))
        ttk.Button(barra, text="+  Novo", style="Sapo.TButton", command=self.novo).pack(side="left")
        self.btn_editar = ttk.Button(barra, text="Editar", command=self.editar)
        self.btn_editar.pack(side="left", padx=(8, 0))
        self.btn_concluir = ttk.Button(barra, text="Concluir", command=self.concluir)
        self.btn_concluir.pack(side="left", padx=(8, 0))
        self.btn_excluir = ttk.Button(barra, text="Excluir", style="Perigo.TButton", command=self.excluir)
        self.btn_excluir.pack(side="left", padx=(8, 0))

        filtros = tk.Frame(barra, bg=CORES["painel"], highlightthickness=1, highlightbackground=CORES["borda"])
        filtros.pack(side="right")
        self.botoes_filtro: dict[str, tuple[tk.Radiobutton, str]] = {}
        for valor, rotulo in FILTROS:
            botao = tk.Radiobutton(
                filtros,
                text=rotulo,
                value=valor,
                variable=self.filtro,
                indicatoron=False,
                command=self._preencher_lista,
                font=(FONTE, 10),
                bg=CORES["painel"],
                fg=CORES["texto"],
                selectcolor=CORES["sapo_escuro"],
                activebackground=CORES["borda"],
                activeforeground=CORES["branco"],
                relief="flat",
                offrelief="flat",
                bd=0,
                highlightthickness=0,
                padx=12,
                pady=5,
                cursor="hand2",
            )
            botao.pack(side="left")
            self.botoes_filtro[valor] = (botao, rotulo)

        rodape = tk.Frame(root, bg=CORES["fundo"], padx=22, pady=12)
        rodape.pack(side="bottom", fill="x")
        # os controles da direita entram primeiro, para o texto de status nunca espremê-los
        ttk.Button(rodape, text="Sair", command=self.sair).pack(side="right")
        ttk.Checkbutton(rodape, text="Som nos avisos", variable=self.var_som, command=self._alternar_som).pack(
            side="right", padx=12
        )
        ttk.Checkbutton(
            rodape, text="Iniciar com o Windows", variable=self.var_inicio, command=self._alternar_inicio
        ).pack(side="right")
        self.lbl_status = tk.Label(rodape, font=(FONTE, 9), fg=CORES["texto_suave"], bg=CORES["fundo"], anchor="w")
        self.lbl_status.pack(side="left", fill="x", expand=True, padx=(0, 12))

        self.detalhes = tk.Frame(
            root, bg=CORES["painel"], padx=16, pady=12, highlightthickness=1, highlightbackground=CORES["borda"]
        )
        self.detalhes.pack(side="bottom", fill="x", padx=22, pady=(12, 0))
        self.detalhes.columnconfigure(0, weight=1)
        self.lbl_det_titulo = tk.Label(
            self.detalhes, font=(FONTE_SEMI, 12), fg=CORES["texto"], bg=CORES["painel"], anchor="w", justify="left"
        )
        self.lbl_det_titulo.grid(row=0, column=0, sticky="w")
        self.lbl_det_info = tk.Label(
            self.detalhes, font=(FONTE, 9), fg=CORES["texto_suave"], bg=CORES["painel"], anchor="w", justify="left"
        )
        self.lbl_det_info.grid(row=1, column=0, sticky="w")
        self.lbl_det_desc = tk.Label(
            self.detalhes,
            font=(FONTE, 10),
            fg=CORES["texto"],
            bg=CORES["painel"],
            anchor="w",
            justify="left",
            wraplength=760,
        )
        self.lbl_det_desc.grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.btn_link = ttk.Button(self.detalhes, text="Abrir link", style="Sapo.TButton", command=self.abrir_link)
        self.btn_link.grid(row=0, column=1, rowspan=2, sticky="e")

        meio = tk.Frame(root, bg=CORES["fundo"], padx=22)
        meio.pack(side="top", fill="both", expand=True)
        meio.rowconfigure(0, weight=1)
        meio.columnconfigure(0, weight=1)
        colunas = ("quando", "titulo", "repeticao", "aviso", "status")
        self.tree = ttk.Treeview(meio, columns=colunas, show="headings", selectmode="browse")
        for coluna, texto, largura, estica in (
            ("quando", "Quando", 200, False),
            ("titulo", "Compromisso", 300, True),
            ("repeticao", "Repete", 170, False),
            ("aviso", "Aviso", 120, False),
            ("status", "Status", 100, False),
        ):
            self.tree.heading(coluna, text=texto, anchor="w")
            self.tree.column(coluna, width=largura, minwidth=80, stretch=estica, anchor="w")
        rolagem = ttk.Scrollbar(meio, orient="vertical", command=self.tree.yview)

        def rolar(primeiro: str, ultimo: str) -> None:
            # a barra só aparece quando há mais compromissos do que cabem
            if float(primeiro) <= 0.0 and float(ultimo) >= 1.0:
                rolagem.grid_remove()
            else:
                rolagem.grid()
            rolagem.set(primeiro, ultimo)

        self.tree.configure(yscrollcommand=rolar)
        self.tree.grid(row=0, column=0, sticky="nsew")
        rolagem.grid(row=0, column=1, sticky="ns")
        rolagem.grid_remove()
        self.tree.tag_configure("atrasado", foreground=CORES["atrasado"])
        self.tree.tag_configure("concluido", foreground=CORES["texto_suave"])
        self.tree.tag_configure("hoje", font=(FONTE, 10, "bold"))
        self.tree.bind("<<TreeviewSelect>>", lambda _evento: self._mostrar_detalhes())
        self.tree.bind("<Double-1>", lambda _evento: self.editar())
        self.tree.bind("<Return>", lambda _evento: self.editar())
        self.tree.bind("<Delete>", lambda _evento: self.excluir())

        self.lbl_vazio = tk.Label(
            meio,
            image=self.sapo_vazio,
            compound="top",
            font=(FONTE, 11),
            fg=CORES["texto_suave"],
            bg=CORES["painel"],
            justify="center",
            pady=12,
        )

    # --- dados -------------------------------------------------------------------------

    def recarregar(self, selecionar: str | None = None) -> None:
        selecionado = selecionar or self._selecionado_id()
        self._assinatura = armazenamento.assinatura(self.caminho)
        try:
            resultado = servico.listar(status="todos", caminho=self.caminho)
        except ErroFrogAgenda as erro:
            self._status(str(erro), erro=True, fixo=True)
            return
        self.todos = resultado["compromissos"]
        contagem = {"pendente": 0, "atrasado": 0, "concluido": 0}
        for item in self.todos:
            contagem[item["status"]] += 1
        totais = {
            "pendente": contagem["pendente"] + contagem["atrasado"],
            "atrasado": contagem["atrasado"],
            "concluido": contagem["concluido"],
            "todos": len(self.todos),
        }
        for valor, (botao, rotulo) in self.botoes_filtro.items():
            botao.configure(text=f"{rotulo} ({totais[valor]})")
        self._preencher_lista(selecionado)
        self._atualizar_relogio()
        if self._mensagem_id is None:
            self._status_padrao()

    def _preencher_lista(self, selecionado: str | None = None) -> None:
        selecionado = selecionado or self._selecionado_id()
        filtro = self.filtro.get()
        visiveis = [
            item
            for item in self.todos
            if filtro == "todos"
            or item["status"] == filtro
            or (filtro == "pendente" and item["status"] == "atrasado")
        ]
        self.itens = {item["id"]: item for item in visiveis}
        self.tree.delete(*self.tree.get_children())
        hoje = date.today()
        for item in visiveis:
            etiquetas = [item["status"]]
            if item["status"] != "concluido" and datetime.fromisoformat(item["data_hora"]).date() == hoje:
                etiquetas.append("hoje")
            titulo = item["titulo"] + ("   ↗ link" if item.get("link") else "")
            self.tree.insert(
                "",
                "end",
                iid=item["id"],
                values=(
                    item["quando"].capitalize(),
                    titulo,
                    item["repeticao_texto"] if item["recorrente"] else "—",
                    item["aviso"],
                    ROTULO_STATUS[item["status"]],
                ),
                tags=etiquetas,
            )
        if selecionado in self.itens:
            self.tree.selection_set(selecionado)
            self.tree.see(selecionado)
        if visiveis:
            self.lbl_vazio.place_forget()
        else:
            self.lbl_vazio.configure(text=VAZIO_POR_FILTRO[filtro])
            self.lbl_vazio.place(relx=0.5, rely=0.55, anchor="center")
        self._mostrar_detalhes()

    def _selecionado_id(self) -> str | None:
        selecao = self.tree.selection() if hasattr(self, "tree") else ()
        return selecao[0] if selecao else None

    def _item_selecionado(self) -> dict | None:
        return self.itens.get(self._selecionado_id())

    def _mostrar_detalhes(self) -> None:
        item = self._item_selecionado()
        for botao in (self.btn_editar, self.btn_concluir, self.btn_excluir):
            botao.state(["!disabled"] if item else ["disabled"])
        if item and item["status"] == "concluido":
            self.btn_concluir.state(["disabled"])
        if not item:
            self.lbl_det_titulo.configure(text="Nenhum compromisso selecionado")
            self.lbl_det_info.configure(text="Clique num compromisso para ver os detalhes.")
            self.lbl_det_desc.configure(text="")
            self.btn_link.grid_remove()
            return
        info = (
            f"{item['quando'].capitalize()} · {item['repeticao_texto']} · "
            f"aviso {item['aviso']} · {ROTULO_STATUS[item['status']]}"
        )
        self.lbl_det_titulo.configure(text=item["titulo"])
        self.lbl_det_info.configure(text=info)
        self.lbl_det_desc.configure(text=item["descricao"] or "Sem descrição.")
        if item.get("link"):
            self.btn_link.grid()
        else:
            self.btn_link.grid_remove()

    # --- ações -------------------------------------------------------------------------

    def novo(self) -> None:
        Formulario(self)

    def editar(self) -> None:
        item = self._item_selecionado()
        if item:
            Formulario(self, item)

    def concluir(self) -> None:
        item = self._item_selecionado()
        if item and item["status"] != "concluido":
            self.executar(lambda: servico.concluir(item["id"], caminho=self.caminho))

    def excluir(self) -> None:
        item = self._item_selecionado()
        if not item:
            return
        serie = "\n\nIsso apaga todas as repetições." if item["recorrente"] else ""
        confirmado = messagebox.askyesno(
            "Excluir compromisso",
            f"Excluir “{item['titulo']}” ({item['quando']})?{serie}\n\nNão dá para desfazer.",
            icon="warning",
            parent=self.root,
        )
        if confirmado:
            self.executar(lambda: servico.excluir(item["id"], caminho=self.caminho))

    def abrir_link(self) -> None:
        item = self._item_selecionado()
        if item and item.get("link"):
            webbrowser.open(item["link"])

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
        self.recarregar(selecionar=resultado["compromisso"]["id"])
        self._status(resultado["mensagem"])
        if resultado.get("avisos"):
            messagebox.showinfo("Croac! Fique de olho", "\n\n".join(resultado["avisos"]), parent=self.root)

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
        """Recarrega a lista se o arquivo mudou (por exemplo, o Claude criou algo pelo MCP)."""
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
            self.recarregar()  # atualiza "hoje/amanhã" e quem ficou atrasado
        finally:
            self.root.after(30_000, self._a_cada_meio_minuto)

    def _atualizar_relogio(self) -> None:
        agora = datetime.now()
        self.lbl_relogio.configure(text=f"{v.DIAS_SEMANA[agora.weekday()]}, {agora:%d/%m} · {agora:%H:%M}")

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
            self._status("Pronto: o FrogAgenda vai abrir minimizado quando o Windows iniciar.")
        else:
            self._status("O FrogAgenda não abre mais junto com o Windows.")

    def _alternar_som(self) -> None:
        self.config["som"] = bool(self.var_som.get())
        armazenamento.gravar_config(self.config, self.caminho)

    # --- janela ------------------------------------------------------------------------

    def mostrar(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def ao_fechar(self) -> None:
        if not self.config.get("avisou_minimizar"):
            messagebox.showinfo(
                "O sapo continua de olho",
                "O FrogAgenda vai ficar minimizado na barra de tarefas para te avisar dos compromissos.\n\n"
                "Para fechar de vez, use o botão Sair.",
                parent=self.root,
            )
            self.config["avisou_minimizar"] = True
            armazenamento.gravar_config(self.config, self.caminho)
        self.root.iconify()

    def sair(self) -> None:
        confirmado = messagebox.askyesno(
            "Sair do FrogAgenda",
            "Sair de vez? Com o app fechado, os avisos não aparecem "
            "(o Claude continua podendo ver e criar compromissos).",
            parent=self.root,
        )
        if confirmado:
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
    parser.add_argument("--minimizado", action="store_true", help="abre minimizado (ao iniciar com o Windows)")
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
