"""Formas arredondadas e suaves, desenhadas em Python puro e entregues ao Tk como PNG.

O Tk só desenha retângulos. Para o FrogAgenda ficar redondo, cada forma
(a pílula dos botões, os cartões, a vitória-régia do calendário) é calculada
aqui pixel a pixel, com borda antisserrilhada e transparência, e vira uma
imagem. Botões, campos e cartões usam essas imagens em 9 fatias: os cantos
ficam fixos e o meio estica até o tamanho do widget.

As peças prontas devolvem o PNG em base64 e ficam em cache: cada janela do
Tk (e cada teste) só transforma o texto em imagem, sem desenhar de novo.
"""

from __future__ import annotations

import base64
import math
import struct
import tkinter as tk
import zlib
from functools import lru_cache
from typing import Callable

Forma = Callable[[float, float], float]
"""Distância com sinal de um ponto até a beirada da forma: negativa dentro, positiva fora."""


def rgb(cor: str) -> tuple[int, int, int]:
    valor = cor.lstrip("#")
    return int(valor[0:2], 16), int(valor[2:4], 16), int(valor[4:6], 16)


def misturar(cor_a: str, cor_b: str, quanto: float) -> str:
    """A cor entre cor_a (quanto = 0) e cor_b (quanto = 1)."""
    a, b = rgb(cor_a), rgb(cor_b)
    return "#" + "".join(f"{round(x + (y - x) * quanto):02X}" for x, y in zip(a, b))


def png(largura: int, altura: int, rgba: bytes) -> bytes:
    """Codifica pixels RGBA (linha a linha) como PNG, sem bibliotecas."""
    passo = largura * 4
    cru = b"".join(b"\x00" + rgba[y * passo : (y + 1) * passo] for y in range(altura))

    def bloco(tipo: bytes, dados: bytes) -> bytes:
        crc = zlib.crc32(tipo + dados) & 0xFFFFFFFF
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", crc)

    return (
        b"\x89PNG\r\n\x1a\n"
        + bloco(b"IHDR", struct.pack(">IIBBBBB", largura, altura, 8, 6, 0, 0, 0))
        + bloco(b"IDAT", zlib.compress(cru, 6))
        + bloco(b"IEND", b"")
    )


def imagem(mestre: tk.Misc, dados: str) -> tk.PhotoImage:
    """Transforma o PNG em base64 de uma peça pronta numa imagem do Tk."""
    return tk.PhotoImage(master=mestre, data=dados, format="png")


def _cobertura(distancia: float) -> float:
    """Quanto do pixel a forma cobre, com uma transição de 1 pixel (o antisserrilhado)."""
    if distancia >= 0.5:
        return 0.0
    if distancia <= -0.5:
        return 1.0
    return 0.5 - distancia


# --- formas (funções de distância) -----------------------------------------------


def retangulo(x0: float, y0: float, x1: float, y1: float, raio: float) -> Forma:
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    meia_largura, meia_altura = (x1 - x0) / 2 - raio, (y1 - y0) / 2 - raio

    def forma(px: float, py: float) -> float:
        qx, qy = abs(px - cx) - meia_largura, abs(py - cy) - meia_altura
        return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - raio

    return forma


def circulo(cx: float, cy: float, raio: float) -> Forma:
    return lambda px, py: math.hypot(px - cx, py - cy) - raio


def contorno(base: Forma, espessura: float) -> Forma:
    """Só a beirada da forma, com a espessura dada, por dentro."""

    def forma(px: float, py: float) -> float:
        d = base(px, py)
        return max(d, -(d + espessura))

    return forma


def encolher(base: Forma, quanto: float) -> Forma:
    return lambda px, py: base(px, py) + quanto


def menos(base: Forma, recorte: Forma) -> Forma:
    return lambda px, py: max(base(px, py), -recorte(px, py))


def uniao(*formas: Forma) -> Forma:
    return lambda px, py: min(f(px, py) for f in formas)


def cunha(cx: float, cy: float, angulo: float, abertura: float) -> Forma:
    """Fatia sem fim que sai de (cx, cy) na direção `angulo` (radianos, y para baixo)."""
    ca, sa = math.cos(angulo), math.sin(angulo)
    cb, sb = math.cos(abertura), math.sin(abertura)

    def forma(px: float, py: float) -> float:
        x, y = px - cx, py - cy
        ao_longo = x * ca + y * sa
        de_lado = abs(-x * sa + y * ca)
        if ao_longo * cb + de_lado * sb < 0:
            return math.hypot(ao_longo, de_lado)
        return de_lado * cb - ao_longo * sb

    return forma


def tracinho(ax: float, ay: float, bx: float, by: float, raio: float) -> Forma:
    """Segmento com pontas redondas (para as setinhas)."""
    vx, vy = bx - ax, by - ay
    comprimento2 = vx * vx + vy * vy

    def forma(px: float, py: float) -> float:
        t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / comprimento2))
        return math.hypot(px - ax - t * vx, py - ay - t * vy) - raio

    return forma


# --- tela ---------------------------------------------------------------------------


class Tela:
    """Imagem RGBA pequena onde as formas são pintadas umas por cima das outras."""

    def __init__(self, largura: int, altura: int):
        self.largura, self.altura = largura, altura
        total = largura * altura
        # cores pré-multiplicadas pela opacidade, para empilhar formas sem franjas
        self._r = [0.0] * total
        self._g = [0.0] * total
        self._b = [0.0] * total
        self._a = [0.0] * total

    def pintar(self, forma: Forma, cor: str) -> Tela:
        r, g, b = rgb(cor)
        largura = self.largura
        for y in range(self.altura):
            py = y + 0.5
            linha = y * largura
            for x in range(largura):
                cobre = _cobertura(forma(x + 0.5, py))
                if cobre <= 0.0:
                    continue
                i = linha + x
                resta = 1.0 - cobre
                self._r[i] = r * cobre + self._r[i] * resta
                self._g[i] = g * cobre + self._g[i] * resta
                self._b[i] = b * cobre + self._b[i] * resta
                self._a[i] = cobre + self._a[i] * resta
        return self

    def rgba(self) -> bytes:
        saida = bytearray(self.largura * self.altura * 4)
        for i, alfa in enumerate(self._a):
            if alfa <= 0.0:
                continue
            j = 4 * i
            saida[j] = min(255, round(self._r[i] / alfa))
            saida[j + 1] = min(255, round(self._g[i] / alfa))
            saida[j + 2] = min(255, round(self._b[i] / alfa))
            saida[j + 3] = min(255, round(alfa * 255))
        return bytes(saida)

    def dados(self, borda: int = 0, extra_x: int = 0, extra_y: int = 0) -> str:
        """PNG em base64. Com extra_x/extra_y, o miolo (depois de `borda` pixels) é alargado.

        O ttk não estica o miolo de uma imagem em 9 fatias: ele o repete como
        ladrilho. Um miolo de 2 pixels num cartão de 700 x 150 viraria dezenas
        de milhares de cópias a cada pintura (segundos de espera); com um miolo
        largo, bastam poucas.
        """
        largura, altura, rgba = self.largura, self.altura, self.rgba()
        if extra_x or extra_y:
            passo = largura * 4
            linhas = []
            for y in range(altura):
                linha = rgba[y * passo : (y + 1) * passo]
                coluna = linha[borda * 4 : (borda + 1) * 4]
                linhas.append(linha[: (borda + 1) * 4] + coluna * extra_x + linha[(borda + 1) * 4 :])
            linhas = linhas[: borda + 1] + [linhas[borda]] * extra_y + linhas[borda + 1 :]
            largura, altura, rgba = largura + extra_x, altura + extra_y, b"".join(linhas)
        return base64.b64encode(png(largura, altura, rgba)).decode("ascii")


# --- peças prontas (PNG em base64, em cache) --------------------------------------


@lru_cache(maxsize=None)
def bloco(
    raio: int,
    preenchimento: str | None,
    borda: str | None = None,
    espessura: float = 1.0,
    pilula: bool = False,
    extra_x: int = 0,
    extra_y: int = 0,
) -> str:
    """Retângulo de cantos redondos para esticar em 9 fatias (borda do elemento = raio).

    Com `pilula`, as pontas ficam inteiramente redondas (botões e etiquetas).
    extra_x e extra_y alargam o miolo (veja Tela.dados).
    """
    lado = 2 * raio + 2
    tela = Tela(lado, lado)
    forma = retangulo(0, 0, lado, lado, raio + 1 if pilula else raio)
    if preenchimento:
        tela.pintar(encolher(forma, espessura / 2) if borda else forma, preenchimento)
    if borda and espessura > 0:
        tela.pintar(contorno(forma, espessura), borda)
    return tela.dados(raio, extra_x, extra_y)


@lru_cache(maxsize=None)
def bolinha(diametro: int, cor: str) -> str:
    tela = Tela(diametro, diametro)
    meio = diametro / 2
    tela.pintar(circulo(meio, meio, meio - 0.5), cor)
    return tela.dados()


@lru_cache(maxsize=None)
def anel(diametro: int, cor: str, espessura: float = 2.0) -> str:
    tela = Tela(diametro, diametro)
    meio = diametro / 2
    tela.pintar(contorno(circulo(meio, meio, meio - 0.5), espessura), cor)
    return tela.dados()


@lru_cache(maxsize=None)
def vitoria_regia(diametro: int, cor: str, anel_cor: str | None = None, folga: int = 3) -> str:
    """A folha da vitória-régia, com uma fenda em V que vai da beirada até a metade do raio.

    Com `anel_cor`, ganha um contorno em volta (o dia escolhido que também é hoje).
    """
    lado = diametro + (2 * folga if anel_cor else 0)
    tela = Tela(lado, lado)
    meio = lado / 2
    raio = diametro / 2 - 0.5
    angulo = -math.pi / 4  # fenda em V para cima e para a direita, parando antes do número
    vertice_x = meio + math.cos(angulo) * raio * 0.5
    vertice_y = meio + math.sin(angulo) * raio * 0.5
    folha = menos(circulo(meio, meio, raio), cunha(vertice_x, vertice_y, angulo, math.radians(20)))
    tela.pintar(folha, cor)
    if anel_cor:
        tela.pintar(contorno(circulo(meio, meio, lado / 2 - 0.5), 2.0), anel_cor)
    return tela.dados()


@lru_cache(maxsize=None)
def interruptor(ligado: bool, trilho: str, botao: str, largura: int = 34, altura: int = 18, folga: int = 8) -> str:
    """O botão de liga e desliga (no lugar da caixinha de marcar), com folga à direita para o texto."""
    tela = Tela(largura + folga, altura)
    tela.pintar(retangulo(0, 0, largura, altura, altura / 2), trilho)
    centro_x = largura - altura / 2 if ligado else altura / 2
    tela.pintar(circulo(centro_x, altura / 2, altura / 2 - 3), botao)
    return tela.dados()


@lru_cache(maxsize=None)
def seta(direcao: str, cor: str, lado: int = 14, espessura: float = 1.0) -> str:
    """Setinha em V (baixo, esquerda ou direita), com pontas redondas."""
    tela = Tela(lado, lado)
    m, a = lado / 2, lado * 0.2
    if direcao == "baixo":
        pontos = ((m - 2 * a, m - a), (m, m + a), (m + 2 * a, m - a))
    elif direcao == "esquerda":
        pontos = ((m + a, m - 2 * a), (m - a, m), (m + a, m + 2 * a))
    else:
        pontos = ((m - a, m - 2 * a), (m + a, m), (m - a, m + 2 * a))
    (ax, ay), (bx, by), (cx, cy) = pontos
    tela.pintar(uniao(tracinho(ax, ay, bx, by, espessura), tracinho(bx, by, cx, cy, espessura)), cor)
    return tela.dados()
