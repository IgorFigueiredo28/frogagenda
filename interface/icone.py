"""Gera o ícone .ico do sapinho a partir da pixel art do tema, sem bibliotecas externas.

Uso: python -m interface.icone   (grava interface/frogagenda.ico)
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

from .tema import PALETA_PIXELS, SAPO

ICONE = Path(__file__).resolve().with_name("frogagenda.ico")


def _rgba(cor_hex: str) -> bytes:
    cor = cor_hex.lstrip("#")
    return bytes(int(cor[i : i + 2], 16) for i in (0, 2, 4)) + b"\xff"


def _png(escala: int) -> bytes:
    lado = 16 * escala
    linhas = []
    for y in range(lado):
        linha = bytearray(b"\x00")  # filtro "nenhum" da linha
        for x in range(lado):
            cor = PALETA_PIXELS.get(SAPO[y // escala][x // escala])
            linha += _rgba(cor) if cor else b"\x00\x00\x00\x00"
        linhas.append(bytes(linha))

    def bloco(tipo: bytes, dados: bytes) -> bytes:
        crc = zlib.crc32(tipo + dados) & 0xFFFFFFFF
        return struct.pack(">I", len(dados)) + tipo + dados + struct.pack(">I", crc)

    cabecalho = struct.pack(">IIBBBBB", lado, lado, 8, 6, 0, 0, 0)  # RGBA de 8 bits
    return (
        b"\x89PNG\r\n\x1a\n"
        + bloco(b"IHDR", cabecalho)
        + bloco(b"IDAT", zlib.compress(b"".join(linhas), 9))
        + bloco(b"IEND", b"")
    )


def gerar_ico(destino: Path = ICONE, escalas: tuple[int, ...] = (1, 2, 3, 4, 8, 16)) -> Path:
    imagens = [(16 * escala, _png(escala)) for escala in escalas]
    entradas = b""
    corpo = b""
    inicio = 6 + 16 * len(imagens)
    for lado, png in imagens:
        entradas += struct.pack(
            "<BBBBHHII", lado % 256, lado % 256, 0, 0, 1, 32, len(png), inicio + len(corpo)
        )
        corpo += png
    destino.write_bytes(struct.pack("<HHH", 0, 1, len(imagens)) + entradas + corpo)
    return destino


if __name__ == "__main__":
    print(gerar_ico())
