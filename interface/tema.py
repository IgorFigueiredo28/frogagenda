"""Tema de sapo do FrogAgenda: cores da lagoa, fontes, o sapinho em pixel art e o estilo ttk arredondado.

Os cantos redondos vêm de imagens (veja desenho.py): cada botão, campo,
etiqueta e cartão do ttk usa uma pílula ou um retângulo arredondado
esticado em 9 fatias. A hierarquia dos raios é de propósito: cartões grandes
com cantos largos, cartões de compromisso um pouco menores, campos com cantos
discretos e botões e etiquetas totalmente redondos.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from . import desenho
from .desenho import misturar

CORES = {
    "fundo": "#0F2419",  # lagoa à noite
    "painel": "#163323",
    "painel_claro": "#1E4430",
    "borda": "#2C5E40",
    "texto": "#E9F7E4",
    "texto_suave": "#9CC3A6",
    "sapo": "#6CC24A",
    "sapo_escuro": "#2E7D32",
    "lima": "#B5E655",
    "atrasado": "#F4B942",
    "perigo": "#E5604F",
    "perigo_escuro": "#7A2E26",
    "branco": "#FFFFFF",
    "preto": "#10140F",
}
CORES["painel_medio"] = misturar(CORES["painel"], CORES["painel_claro"], 0.5)
CORES["apagado"] = misturar(CORES["texto_suave"], CORES["painel"], 0.45)  # dias de outro mês, itens feitos

# barra de título e borda das janelas (veja windows.pintar_moldura)
MOLDURA = {"barra": CORES["fundo"], "texto": CORES["texto"], "borda": CORES["borda"]}

# Fontes com nome do Tk (criadas por aplicar_estilo): os widgets usam só o nome.
F_TEXTO = "FrogTexto"
F_PEQUENA = "FrogPequena"
F_FORTE = "FrogForte"
F_BOTAO = "FrogBotao"
F_BOTAO_PEQUENO = "FrogBotaoPequeno"
F_ITEM = "FrogItem"
F_HORA = "FrogHora"
F_MES = "FrogMes"
F_DIA = "FrogDia"
F_MARCA = "FrogMarca"
F_RELOGIO = "FrogRelogio"

# A Segoe UI Variable é a fonte do Windows 11; no Windows 10 fica a Segoe UI.
_FAMILIAS = {
    "texto": ("Segoe UI Variable Text", "Segoe UI"),
    "texto_semi": ("Segoe UI Variable Text Semibold", "Segoe UI Semibold"),
    "titulo": ("Segoe UI Variable Display Semib", "Segoe UI Semibold"),
    "leve": ("Segoe UI Variable Display Light", "Segoe UI Light"),
}
_FONTES = {
    F_TEXTO: ("texto", 10),
    F_PEQUENA: ("texto", 9),
    F_FORTE: ("texto_semi", 10),
    F_BOTAO: ("texto_semi", 10),
    F_BOTAO_PEQUENO: ("texto_semi", 9),
    F_ITEM: ("texto_semi", 12),
    F_HORA: ("titulo", 16),
    F_MES: ("titulo", 13),
    F_DIA: ("titulo", 22),
    F_MARCA: ("titulo", 18),
    F_RELOGIO: ("leve", 20),
}

RAIO_CARTAO = 18
RAIO_ITEM = 14
RAIO_CAMPO = 10
# miolo das imagens em 9 fatias, em pixels (o ttk repete o miolo como ladrilho; largo = poucas cópias)
MIOLO_PILULA = 240
MIOLO_CARTAO_X, MIOLO_CARTAO_Y = 360, 220
MIOLO_CAMPO_X, MIOLO_CAMPO_Y = 300, 80

# O sapinho, 16 x 16. d = contorno, g = pele, w = olho, k = pupila e boca, p = bochecha.
SAPO = (
    "................",
    "................",
    "..ddd......ddd..",
    ".dwwwd....dwwwd.",
    ".dwkwd....dwkwd.",
    ".dwwwdggggdwwwd.",
    ".dggggggggggggd.",
    "dggggggggggggggd",
    "dgpggggggggggpgd",
    "dgggkggggggkgggd",
    "dggggkkkkkkggggd",
    ".dggggggggggggd.",
    "..dggggggggggd..",
    "...dddddddddd...",
    "................",
    "................",
)

PALETA_PIXELS = {
    "d": "#2E7D32",
    "g": "#6CC24A",
    "w": "#FFFFFF",
    "k": "#1B1B1B",
    "p": "#F29CA8",
}


def imagem_sapo(mestre: tk.Misc, escala: int = 3) -> tk.PhotoImage:
    """O sapinho como imagem do Tk, ampliado sem borrar (pixel art)."""
    base = tk.PhotoImage(master=mestre, width=16, height=16)
    for y, linha in enumerate(SAPO):
        for x, letra in enumerate(linha):
            cor = PALETA_PIXELS.get(letra)
            if cor:
                base.put(cor, (x, y))
    return base.zoom(escala) if escala > 1 else base


def altura_da_linha(widget: tk.Misc, fonte: str) -> int:
    return int(widget.tk.call("font", "metrics", fonte, "-linespace"))


def icones(widget: tk.Misc) -> dict[str, tk.PhotoImage]:
    """Imagens avulsas do tema (setas), criadas por aplicar_estilo na janela principal."""
    return widget._root()._frog_icones  # type: ignore[attr-defined]


def _criar_fontes(root: tk.Tk) -> None:
    disponiveis = set(tkfont.families(root))
    familia = {chave: next((n for n in nomes if n in disponiveis), nomes[-1]) for chave, nomes in _FAMILIAS.items()}
    existentes = set(root.tk.splitlist(root.tk.call("font", "names")))
    for nome, (chave, tamanho) in _FONTES.items():
        acao = "configure" if nome in existentes else "create"
        root.tk.call("font", acao, nome, "-family", familia[chave], "-size", tamanho)


class _Construtor:
    """Cria imagens e elementos do ttk guardando as imagens (sem referência, o Tk as apaga)."""

    def __init__(self, root: tk.Tk, estilo: ttk.Style):
        self.root = root
        self.estilo = estilo
        self.guardadas: list[tk.PhotoImage] = []

    def img(self, dados: str) -> tk.PhotoImage:
        imagem = desenho.imagem(self.root, dados)
        self.guardadas.append(imagem)
        return imagem

    def pilula(self, raio: int, cor: str, anel: str | None = None) -> tk.PhotoImage:
        return self.img(desenho.bloco(raio, cor, anel, 1.5 if anel else 1.0, True, MIOLO_PILULA, 4))

    def elemento(
        self, nome: str, padrao: tk.PhotoImage, *estados, borda: int, sticky: str = "nsew", minimo: int | None = None
    ) -> None:
        """Elemento de imagem. `minimo` é o menor tamanho pedido: a imagem tem miolo largo para
        pintar rápido, mas o widget deve ter o tamanho do conteúdo, não o da imagem."""
        opcoes = {"border": borda, "padding": 0, "sticky": sticky}
        if minimo is not None:
            opcoes.update(width=minimo, height=minimo)
        self.estilo.element_create(nome, "image", padrao, *estados, **opcoes)

    def _layout_de_botao(self, estilo_nome: str, elemento: str) -> None:
        self.estilo.layout(
            estilo_nome,
            [
                (
                    elemento,
                    {
                        "sticky": "nsew",
                        "children": [
                            ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})
                        ],
                    },
                )
            ],
        )

    def botao(self, estilo_nome: str, raio: int, padding, fonte: str, c: dict[str, str], superficie: str) -> None:
        """Botão em pílula. `superficie` é a cor de onde ele fica: o ttk pinta os cantos com ela."""
        elemento = estilo_nome.replace(".TButton", "") + ".fundo"
        self.elemento(
            elemento,
            self.pilula(raio, c["normal"]),
            ("disabled", self.pilula(raio, c["desligado"])),
            ("pressed", self.pilula(raio, c["pressionado"])),
            ("active", self.pilula(raio, c["ativo"])),
            ("focus", self.pilula(raio, c["normal"], c["foco"])),
            borda=raio,
            minimo=2 * raio,
        )
        self._layout_de_botao(estilo_nome, elemento)
        self.estilo.configure(
            estilo_nome, padding=padding, font=fonte, foreground=c["texto"], background=superficie, anchor="center"
        )
        self.estilo.map(
            estilo_nome,
            foreground=[("disabled", c["texto_desligado"]), ("active", c["texto_ativo"])],
            background=[],  # o clam clareia o fundo ao desligar e ao passar o mouse
        )

    def item_de_menu(self, estilo_nome: str, raio: int, superficie: str, destaque: str, apertado: str) -> None:
        """Linha de menu: some no fundo e ganha um retângulo arredondado sob o mouse ou o teclado."""
        elemento = estilo_nome.replace(".TButton", "") + ".fundo"

        def fundo(cor: str) -> tk.PhotoImage:
            return self.img(desenho.bloco(raio, cor, None, 1.0, False, MIOLO_PILULA, 24))

        self.elemento(
            elemento,
            fundo(superficie),
            ("pressed", fundo(apertado)),
            ("active", fundo(destaque)),
            ("focus", fundo(destaque)),
            borda=raio,
            minimo=2 * raio,
        )
        self._layout_de_botao(estilo_nome, elemento)
        self.estilo.configure(
            estilo_nome,
            padding=(14, 7, 28, 7),
            font=F_TEXTO,
            foreground=CORES["texto"],
            background=superficie,
            anchor="w",
            width=0,
        )
        self.estilo.map(estilo_nome, foreground=[("active", CORES["branco"])], background=[])

    def etiqueta(self, estilo_nome: str, raio: int, fundo: str, texto: str) -> None:
        """Etiqueta em pílula; só aparece dentro de cartões, então os cantos levam a cor do painel."""
        elemento = estilo_nome.replace(".TLabel", "") + ".fundo"
        self.elemento(elemento, self.pilula(raio, fundo), borda=raio, minimo=2 * raio)
        self.estilo.layout(
            estilo_nome,
            [
                (
                    elemento,
                    {
                        "sticky": "nsew",
                        "children": [
                            ("Label.padding", {"sticky": "nsew", "children": [("Label.label", {"sticky": "nsew"})]})
                        ],
                    },
                )
            ],
        )
        self.estilo.configure(
            estilo_nome, padding=(9, 2), font=F_PEQUENA, foreground=texto, background=CORES["painel"], anchor="center"
        )

    def quadro(self, estilo_nome: str, raio: int, fundo: str, borda: str | None) -> None:
        elemento = estilo_nome.replace(".TFrame", "") + ".fundo"
        imagem = self.img(desenho.bloco(raio, fundo, borda, 1.0, False, MIOLO_CARTAO_X, MIOLO_CARTAO_Y))
        self.elemento(elemento, imagem, borda=raio, minimo=2 * raio)
        self.estilo.layout(estilo_nome, [(elemento, {"sticky": "nsew"})])


def aplicar_estilo(root: tk.Tk) -> ttk.Style:
    estilo = ttk.Style(root)
    if getattr(root, "_frog_imagens", None) is not None:
        return estilo  # já aplicado nesta janela
    root.configure(bg=CORES["fundo"])
    estilo.theme_use("clam")
    _criar_fontes(root)
    c = CORES
    estilo.configure(
        ".",
        background=c["fundo"],
        foreground=c["texto"],
        fieldbackground=c["painel_claro"],
        bordercolor=c["borda"],
        lightcolor=c["painel"],
        darkcolor=c["painel"],
        troughcolor=c["fundo"],
        focuscolor=c["lima"],
        selectbackground=c["sapo_escuro"],
        selectforeground=c["branco"],
        insertcolor=c["lima"],
        font=F_TEXTO,
    )
    # o clam troca o fundo dos widgets ao passar o mouse e ao desligar; aqui o fundo é sempre o da
    # superfície (é ele que aparece nos cantos transparentes das pílulas)
    estilo.map(".", background=[])
    estilo.configure("TFrame", background=c["fundo"])
    estilo.configure("TLabel", background=c["fundo"], foreground=c["texto"])
    feito = _Construtor(root, estilo)

    # botões em pílula: o tamanho da fonte decide o raio, para a pílula ficar redonda nas pontas
    raio = (altura_da_linha(root, F_BOTAO) + 14) // 2
    raio_pequeno = (altura_da_linha(root, F_BOTAO_PEQUENO) + 8) // 2
    neutro = {
        "normal": c["painel_claro"],
        "ativo": c["borda"],
        "pressionado": misturar(c["borda"], c["sapo_escuro"], 0.6),
        "desligado": c["painel_medio"],
        "foco": c["lima"],
        "texto": c["texto"],
        "texto_ativo": c["branco"],
        "texto_desligado": c["borda"],
    }
    sapo = {
        "normal": c["sapo"],
        "ativo": c["lima"],
        "pressionado": misturar(c["sapo"], c["sapo_escuro"], 0.5),
        "desligado": c["painel_medio"],
        "foco": c["branco"],
        "texto": c["preto"],
        "texto_ativo": c["preto"],
        "texto_desligado": c["borda"],
    }
    perigo = {
        **neutro,
        "ativo": c["perigo_escuro"],
        "pressionado": misturar(c["perigo_escuro"], c["perigo"], 0.35),
        "foco": c["perigo"],
        "texto": c["perigo"],
    }
    # tamanho normal: no fundo da janela e dos diálogos; pequenos: dentro dos cartões e do aviso
    for nome, cores in (("TButton", neutro), ("Sapo.TButton", sapo), ("Perigo.TButton", perigo)):
        feito.botao(nome, raio, (16, 7), F_BOTAO, cores, c["fundo"])
    for nome, cores in (("Pequeno.TButton", neutro), ("PequenoSapo.TButton", sapo), ("PequenoPerigo.TButton", perigo)):
        feito.botao(nome, raio_pequeno, (14, 4), F_BOTAO_PEQUENO, cores, c["painel"])
        estilo.configure(nome, width=0)  # do tamanho do texto (o clam impõe no mínimo 9 letras)
    estilo.configure("Fundo.Pequeno.TButton", background=c["fundo"])  # Hoje e Amanhã do formulário
    # botão redondo só com ícone (setas do calendário): some no cartão até o mouse passar
    feito.botao(
        "Icone.TButton",
        14,
        (7, 7),
        F_BOTAO,
        {**neutro, "normal": c["painel"], "ativo": c["painel_claro"], "pressionado": c["borda"], "desligado": c["painel"]},
        c["painel"],
    )
    # itens do menu do sapinho na bandeja
    feito.item_de_menu("Menu.TButton", 6, c["painel"], c["painel_claro"], c["borda"])

    # etiquetas (repetição, aviso, situação)
    raio_etiqueta = (altura_da_linha(root, F_PEQUENA) + 4) // 2
    feito.etiqueta("Chip.TLabel", raio_etiqueta, c["painel_claro"], c["texto_suave"])
    feito.etiqueta("ChipAtrasado.TLabel", raio_etiqueta, misturar(c["painel"], c["atrasado"], 0.18), c["atrasado"])
    feito.etiqueta("ChipFeito.TLabel", raio_etiqueta, misturar(c["painel"], c["sapo"], 0.16), c["sapo"])

    # cartões
    feito.quadro("Cartao.TFrame", RAIO_CARTAO, c["painel"], c["borda"])
    feito.quadro("Item.TFrame", RAIO_ITEM, c["painel"], c["borda"])
    feito.quadro("ItemAtrasado.TFrame", RAIO_ITEM, c["painel"], misturar(c["borda"], c["atrasado"], 0.55))
    feito.quadro("ItemFeito.TFrame", RAIO_ITEM, c["painel"], c["painel_claro"])

    # campos de texto e listas de escolha
    def campo_img(fundo: str, borda: str, espessura: float = 1.0) -> tk.PhotoImage:
        return feito.img(desenho.bloco(RAIO_CAMPO, fundo, borda, espessura, False, MIOLO_CAMPO_X, MIOLO_CAMPO_Y))

    campo = campo_img(c["painel_claro"], c["borda"])
    campo_foco = campo_img(c["painel_claro"], c["sapo"], 1.5)
    campo_desligado = campo_img(c["painel"], c["painel_claro"])
    minimo_campo = 2 * RAIO_CAMPO
    feito.elemento(
        "Campo.fundo",
        campo,
        ("disabled", campo_desligado),
        ("focus", campo_foco),
        borda=RAIO_CAMPO,
        minimo=minimo_campo,
    )
    feito.elemento("CampoQuadro.fundo", campo, borda=RAIO_CAMPO, minimo=minimo_campo)
    feito.elemento("CampoQuadroFoco.fundo", campo_foco, borda=RAIO_CAMPO, minimo=minimo_campo)
    estilo.layout("Campo.TFrame", [("CampoQuadro.fundo", {"sticky": "nsew"})])
    estilo.layout("CampoFoco.TFrame", [("CampoQuadroFoco.fundo", {"sticky": "nsew"})])
    estilo.layout(
        "TEntry",
        [
            (
                "Campo.fundo",
                {
                    "sticky": "nsew",
                    "children": [
                        ("Entry.padding", {"sticky": "nsew", "children": [("Entry.textarea", {"sticky": "nsew"})]})
                    ],
                },
            )
        ],
    )
    estilo.configure("TEntry", padding=(10, 6), foreground=c["texto"], insertcolor=c["lima"])
    estilo.map("TEntry", background=[])
    feito.elemento(
        "Combobox.seta",
        feito.img(desenho.seta("baixo", c["texto_suave"])),
        ("active", feito.img(desenho.seta("baixo", c["lima"]))),
        borda=0,
        sticky="",
    )
    estilo.layout(
        "TCombobox",
        [
            (
                "Campo.fundo",
                {
                    "sticky": "nsew",
                    "children": [
                        (
                            "Combobox.padding",
                            {
                                "sticky": "nsew",
                                "children": [
                                    ("Combobox.seta", {"side": "right", "sticky": ""}),
                                    ("Combobox.textarea", {"sticky": "nsew"}),
                                ],
                            },
                        )
                    ],
                },
            )
        ],
    )
    estilo.configure("TCombobox", padding=(10, 6, 8, 6), foreground=c["texto"], insertcolor=c["lima"])
    estilo.map(
        "TCombobox",
        background=[],
        foreground=[("readonly", c["texto"])],
        selectbackground=[("readonly", c["painel_claro"])],
        selectforeground=[("readonly", c["texto"])],
    )
    estilo.configure("ComboboxPopdownFrame", background=c["painel_claro"], relief="flat", borderwidth=0)
    root.option_add("*TCombobox*Listbox.background", c["painel_claro"])
    root.option_add("*TCombobox*Listbox.foreground", c["texto"])
    root.option_add("*TCombobox*Listbox.selectBackground", c["sapo_escuro"])
    root.option_add("*TCombobox*Listbox.selectForeground", c["branco"])
    root.option_add("*TCombobox*Listbox.font", F_TEXTO)
    root.option_add("*TCombobox*Listbox.borderWidth", 6)
    root.option_add("*TCombobox*Listbox.relief", "flat")
    root.option_add("*TCombobox*Listbox.highlightThickness", 0)
    root.option_add("*TCombobox*Listbox.selectBorderWidth", 0)
    root.option_add("*TCombobox*Listbox.activeStyle", "none")

    # interruptor no lugar da caixinha de marcar
    def chave(ligado: bool, trilho: str) -> tk.PhotoImage:
        return feito.img(desenho.interruptor(ligado, trilho, c["texto"]))

    ligado, ligado_ativo = chave(True, c["sapo"]), chave(True, c["lima"])
    feito.elemento(
        "Interruptor.indicador",
        chave(False, c["borda"]),
        ("selected", "disabled", chave(True, c["painel_claro"])),
        ("disabled", chave(False, c["painel_claro"])),
        ("selected", "active", ligado_ativo),
        ("selected", "focus", ligado_ativo),
        ("selected", ligado),
        ("active", chave(False, misturar(c["borda"], c["sapo"], 0.35))),
        ("focus", chave(False, misturar(c["borda"], c["sapo"], 0.35))),
        borda=0,
        sticky="",
    )
    estilo.layout(
        "TCheckbutton",
        [
            (
                "Checkbutton.padding",
                {
                    "sticky": "nsew",
                    "children": [
                        ("Interruptor.indicador", {"side": "left", "sticky": ""}),
                        ("Checkbutton.label", {"side": "left", "sticky": "nsew"}),
                    ],
                },
            )
        ],
    )
    estilo.configure("TCheckbutton", background=c["fundo"], foreground=c["texto_suave"], padding=(0, 4))
    estilo.map("TCheckbutton", background=[("active", c["fundo"])], foreground=[("active", c["texto"])])

    # barra de rolagem fina, com o polegar em pílula
    def polegar(cor: str) -> tk.PhotoImage:
        return feito.img(desenho.bloco(4, cor, None, 1.0, True, 0, MIOLO_CARTAO_Y))

    feito.estilo.element_create(
        "Vertical.Scrollbar.thumb",
        "image",
        polegar(c["borda"]),
        ("pressed", polegar(c["sapo"])),
        ("active", polegar(misturar(c["borda"], c["sapo"], 0.45))),
        border=4,
        padding=0,
        sticky="nswe",
        width=10,
        height=16,
    )
    estilo.layout(
        "Vertical.TScrollbar",
        [
            (
                "Vertical.Scrollbar.trough",
                {"sticky": "ns", "children": [("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]},
            )
        ],
    )
    estilo.configure(
        "Vertical.TScrollbar",
        troughcolor=c["fundo"],
        bordercolor=c["fundo"],
        lightcolor=c["fundo"],
        darkcolor=c["fundo"],
        gripcount=0,
    )

    root._frog_icones = {  # type: ignore[attr-defined]
        "esquerda": feito.img(desenho.seta("esquerda", c["texto"])),
        "direita": feito.img(desenho.seta("direita", c["texto"])),
    }
    root._frog_imagens = feito.guardadas  # type: ignore[attr-defined]
    return estilo
