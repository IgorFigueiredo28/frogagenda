"""As formas arredondadas (PNG feito à mão) e as contas do calendário."""

import base64
import struct
import unittest
import zlib
from datetime import date

from interface import desenho
from interface.calendario import inicio_da_grade, nome_do_mes, somar_meses
from interface.formulario import minutos_digitados


def pixels(dados: str) -> tuple[int, int, list[bytes]]:
    """Largura, altura e as linhas RGBA de um PNG gerado por desenho.png (sem filtro nas linhas)."""
    png = base64.b64decode(dados)
    largura, altura = struct.unpack(">II", png[16:24])
    pos, idat = 8, b""
    while pos < len(png):
        tamanho = struct.unpack(">I", png[pos : pos + 4])[0]
        if png[pos + 4 : pos + 8] == b"IDAT":
            idat += png[pos + 8 : pos + 8 + tamanho]
        pos += 12 + tamanho
    cru = zlib.decompress(idat)
    passo = largura * 4 + 1
    return largura, altura, [cru[y * passo + 1 : (y + 1) * passo] for y in range(altura)]


def alfa(linhas: list[bytes], x: int, y: int) -> int:
    return linhas[y][4 * x + 3]


class TestDesenho(unittest.TestCase):
    def test_misturar(self):
        self.assertEqual(desenho.misturar("#000000", "#FFFFFF", 0.5), "#808080")
        self.assertEqual(desenho.misturar("#0F2419", "#0F2419", 0.3), "#0F2419")

    def test_bloco_tem_cantos_transparentes_e_miolo_largo(self):
        largura, altura, linhas = pixels(desenho.bloco(10, "#6CC24A", extra_x=30, extra_y=6))
        self.assertEqual((largura, altura), (22 + 30, 22 + 6))
        self.assertEqual(alfa(linhas, 0, 0), 0)  # canto de fora: transparente
        self.assertEqual(alfa(linhas, largura - 1, altura - 1), 0)
        self.assertEqual(alfa(linhas, largura // 2, altura // 2), 255)  # miolo: cheio
        self.assertEqual(linhas[altura // 2][4 * (largura // 2) : 4 * (largura // 2) + 3], bytes((0x6C, 0xC2, 0x4A)))
        borda = [alfa(linhas, x, 0) for x in range(largura)]
        self.assertTrue(any(0 < a < 255 for a in borda), "a curva deveria ser suavizada")

    def test_vitoria_regia_tem_a_fenda(self):
        lado, _, linhas = pixels(desenho.vitoria_regia(32, "#6CC24A"))
        self.assertEqual(lado, 32)
        self.assertEqual(alfa(linhas, 16, 16), 255)  # o meio da folha
        self.assertEqual(alfa(linhas, 26, 6), 0)  # a fenda, no alto à direita
        self.assertEqual(alfa(linhas, 6, 26), 255)  # o lado oposto é folha

    def test_pecas_ficam_em_cache(self):
        self.assertIs(desenho.bolinha(5, "#B5E655"), desenho.bolinha(5, "#B5E655"))


class TestCalendario(unittest.TestCase):
    def test_grade_comeca_no_domingo(self):
        self.assertEqual(inicio_da_grade(2026, 12), date(2026, 11, 29))  # 1/12/2026 é uma terça
        self.assertEqual(inicio_da_grade(2026, 11), date(2026, 11, 1))  # 1/11/2026 é um domingo
        self.assertEqual(inicio_da_grade(2027, 1).weekday(), 6)

    def test_somar_meses_e_nome(self):
        self.assertEqual(somar_meses(2026, 12, 1), (2027, 1))
        self.assertEqual(somar_meses(2027, 1, -1), (2026, 12))
        self.assertEqual(somar_meses(2026, 3, -14), (2025, 1))
        self.assertEqual(nome_do_mes(2027, 3), "Março de 2027")


class TestAvisarDigitado(unittest.TestCase):
    def test_minutos_digitados(self):
        self.assertEqual(minutos_digitados("45"), 45)
        self.assertEqual(minutos_digitados("45 min"), 45)
        self.assertEqual(minutos_digitados("2 h"), 120)
        self.assertEqual(minutos_digitados("1 dia antes"), 1440)
        self.assertEqual(minutos_digitados("amanhã"), "amanhã")  # a validação explica o erro


if __name__ == "__main__":
    unittest.main()
