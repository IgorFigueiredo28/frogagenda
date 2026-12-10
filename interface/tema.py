"""Tema de sapo do FrogAgenda: cores da lagoa, fontes, o sapinho em pixel art e o estilo ttk."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

FONTE = "Segoe UI"
FONTE_SEMI = "Segoe UI Semibold"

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


def aplicar_estilo(root: tk.Tk) -> ttk.Style:
    root.configure(bg=CORES["fundo"])
    estilo = ttk.Style(root)
    estilo.theme_use("clam")
    estilo.configure(
        ".",
        background=CORES["fundo"],
        foreground=CORES["texto"],
        fieldbackground=CORES["painel_claro"],
        bordercolor=CORES["borda"],
        lightcolor=CORES["painel"],
        darkcolor=CORES["painel"],
        troughcolor=CORES["fundo"],
        focuscolor=CORES["lima"],
        font=(FONTE, 10),
    )
    estilo.configure(
        "Treeview",
        background=CORES["painel"],
        fieldbackground=CORES["painel"],
        foreground=CORES["texto"],
        rowheight=32,
        borderwidth=0,
    )
    estilo.map(
        "Treeview",
        background=[("selected", CORES["sapo_escuro"])],
        foreground=[("selected", CORES["branco"])],
    )
    estilo.configure(
        "Treeview.Heading",
        background=CORES["painel_claro"],
        foreground=CORES["lima"],
        font=(FONTE, 10, "bold"),
        relief="flat",
        padding=(8, 6),
    )
    estilo.map("Treeview.Heading", background=[("active", CORES["borda"])])

    estilo.configure(
        "TButton",
        background=CORES["painel_claro"],
        foreground=CORES["texto"],
        padding=(14, 6),
        borderwidth=0,
        focusthickness=0,
    )
    estilo.map(
        "TButton",
        background=[("disabled", CORES["painel"]), ("active", CORES["borda"])],
        foreground=[("disabled", CORES["borda"])],
    )
    estilo.configure("Sapo.TButton", background=CORES["sapo"], foreground=CORES["preto"], font=(FONTE, 10, "bold"))
    estilo.map(
        "Sapo.TButton",
        background=[("disabled", CORES["painel"]), ("active", CORES["lima"])],
        foreground=[("disabled", CORES["borda"])],
    )
    estilo.configure("Perigo.TButton", background=CORES["painel_claro"], foreground=CORES["perigo"])
    estilo.map(
        "Perigo.TButton",
        background=[("disabled", CORES["painel"]), ("active", CORES["perigo_escuro"])],
        foreground=[("disabled", CORES["borda"]), ("active", CORES["branco"])],
    )

    estilo.configure("TCheckbutton", background=CORES["fundo"], foreground=CORES["texto_suave"])
    estilo.map(
        "TCheckbutton",
        background=[("active", CORES["fundo"])],
        foreground=[("active", CORES["texto"])],
        indicatorcolor=[("selected", CORES["sapo"]), ("!selected", CORES["painel_claro"])],
    )
    estilo.configure(
        "TEntry",
        fieldbackground=CORES["painel_claro"],
        foreground=CORES["texto"],
        insertcolor=CORES["lima"],
        padding=6,
    )
    estilo.configure(
        "TSpinbox",
        fieldbackground=CORES["painel_claro"],
        foreground=CORES["texto"],
        arrowcolor=CORES["lima"],
        insertcolor=CORES["lima"],
        padding=5,
    )
    estilo.configure(
        "TCombobox",
        fieldbackground=CORES["painel_claro"],
        background=CORES["painel_claro"],
        foreground=CORES["texto"],
        arrowcolor=CORES["lima"],
        padding=5,
    )
    estilo.map(
        "TCombobox",
        fieldbackground=[("readonly", CORES["painel_claro"])],
        foreground=[("readonly", CORES["texto"])],
        selectbackground=[("readonly", CORES["painel_claro"])],
        selectforeground=[("readonly", CORES["texto"])],
    )
    estilo.configure(
        "Vertical.TScrollbar",
        background=CORES["borda"],
        troughcolor=CORES["painel"],
        bordercolor=CORES["painel"],
        lightcolor=CORES["borda"],
        darkcolor=CORES["borda"],
        arrowcolor=CORES["lima"],
        gripcount=0,
    )
    estilo.map(
        "Vertical.TScrollbar",
        background=[("pressed", CORES["sapo"]), ("active", CORES["sapo_escuro"])],
    )
    root.option_add("*TCombobox*Listbox.background", CORES["painel_claro"])
    root.option_add("*TCombobox*Listbox.foreground", CORES["texto"])
    root.option_add("*TCombobox*Listbox.selectBackground", CORES["sapo_escuro"])
    root.option_add("*TCombobox*Listbox.selectForeground", CORES["branco"])
    root.option_add("*TCombobox*Listbox.font", (FONTE, 10))
    return estilo
