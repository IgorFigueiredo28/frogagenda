import unittest

from nucleo import recorrencia as r

from .utilitarios import L


class TestRecorrencia(unittest.TestCase):
    def test_diaria_e_semanal(self):
        self.assertEqual(r.proxima(L("2026-12-10T13:00"), "diaria"), L("2026-12-11T13:00"))
        self.assertEqual(r.proxima(L("2026-12-10T13:00"), "semanal"), L("2026-12-17T13:00"))
        self.assertIsNone(r.proxima(L("2026-12-10T13:00"), "nenhuma"))

    def test_dias_uteis_pula_o_fim_de_semana(self):
        self.assertEqual(r.proxima(L("2026-12-11T09:00"), "dias_uteis"), L("2026-12-14T09:00"))  # sexta → segunda
        self.assertEqual(r.ajustar_dia_util(L("2026-12-12T09:00")), L("2026-12-14T09:00"))  # sábado → segunda

    def test_mensal_guarda_o_dia_original(self):
        fev = r.proxima(L("2027-01-31T09:00"), "mensal", 31)
        self.assertEqual(fev, L("2027-02-28T09:00"))
        self.assertEqual(r.proxima(fev, "mensal", 31), L("2027-03-31T09:00"))

    def test_anual_em_29_de_fevereiro(self):
        seguinte = r.proxima(L("2028-02-29T10:00"), "anual", 29)
        self.assertEqual(seguinte, L("2029-02-28T10:00"))
        quatro_anos = seguinte
        for _ in range(3):
            quatro_anos = r.proxima(quatro_anos, "anual", 29)
        self.assertEqual(quatro_anos, L("2032-02-29T10:00"))

    def test_ocorrencias_num_periodo(self):
        ocorrencias = list(r.ocorrencias(L("2026-12-10T13:00"), "diaria", 10, L("2026-12-10T00:00"), L("2026-12-16T23:59")))
        self.assertEqual(len(ocorrencias), 7)
        self.assertEqual(ocorrencias[-1], L("2026-12-16T13:00"))
        unica = list(r.ocorrencias(L("2026-12-10T13:00"), "nenhuma", 10, None, None))
        self.assertEqual(unica, [L("2026-12-10T13:00")])


if __name__ == "__main__":
    unittest.main()
