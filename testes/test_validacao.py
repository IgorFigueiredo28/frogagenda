import unittest
from datetime import date, datetime

from nucleo import validacao as v
from nucleo.erros import ErroValidacao

from .utilitarios import L


class TestDataHora(unittest.TestCase):
    def test_com_fuso_vira_o_mesmo_instante_no_fuso_local(self):
        dt = v.interpretar_data_hora("2026-12-11T16:00:00+00:00")
        self.assertEqual(dt, datetime.fromisoformat("2026-12-11T16:00:00+00:00"))
        self.assertEqual(dt.utcoffset(), dt.astimezone().utcoffset())

    def test_sem_fuso_e_hora_local(self):
        dt = v.interpretar_data_hora("2026-12-11T13:00")
        self.assertEqual((dt.day, dt.hour, dt.minute), (11, 13, 0))
        self.assertIsNotNone(dt.tzinfo)

    def test_aceita_z_e_espaco(self):
        self.assertEqual(v.interpretar_data_hora("2026-12-11T16:00Z"), datetime.fromisoformat("2026-12-11T16:00+00:00"))
        self.assertEqual(v.interpretar_data_hora("2026-12-11 13:00"), L("2026-12-11T13:00"))

    def test_zera_segundos(self):
        self.assertEqual(v.interpretar_data_hora("2026-12-11T13:00:45").second, 0)

    def test_so_a_data_pede_a_hora(self):
        with self.assertRaisesRegex(ErroValidacao, "Falta a hora"):
            v.interpretar_data_hora("2026-12-11")

    def test_so_a_hora_pede_a_data(self):
        with self.assertRaisesRegex(ErroValidacao, "Falta a data"):
            v.interpretar_data_hora("13:00")

    def test_vazio_pede_data_e_hora(self):
        with self.assertRaisesRegex(ErroValidacao, "Falta a data e a hora"):
            v.interpretar_data_hora("  ")

    def test_texto_invalido(self):
        for texto in ("amanhã às 3", "2026-02-30T10:00", "11/12/2026 13:00"):
            with self.subTest(texto=texto), self.assertRaisesRegex(ErroValidacao, "Não entendi"):
                v.interpretar_data_hora(texto)

    def test_limites_so_com_data_pegam_o_dia_inteiro(self):
        inicio = v.interpretar_limite("2026-12-11", fim=False, campo="inicio")
        fim = v.interpretar_limite("2026-12-11", fim=True, campo="fim")
        self.assertEqual((inicio.hour, inicio.minute), (0, 0))
        self.assertEqual((fim.hour, fim.minute, fim.second), (23, 59, 59))
        self.assertIsNone(v.interpretar_limite(None, fim=False, campo="inicio"))

    def test_campos_do_formulario(self):
        hoje = date(2026, 12, 10)
        self.assertEqual(v.montar_data_hora_br("11/12/2026", "13:00", hoje), L("2026-12-11T13:00"))
        self.assertEqual(v.montar_data_hora_br("11/12", "13h30", hoje), L("2026-12-11T13:30"))
        self.assertEqual(v.montar_data_hora_br("5/1/27", "9", hoje), L("2027-01-05T09:00"))
        with self.assertRaisesRegex(ErroValidacao, "não existe"):
            v.montar_data_hora_br("31/02/2027", "10:00", hoje)
        with self.assertRaisesRegex(ErroValidacao, "Preencha a hora"):
            v.montar_data_hora_br("11/12/2026", "", hoje)


class TestCampos(unittest.TestCase):
    def test_titulo(self):
        self.assertEqual(v.validar_titulo("  Microsoft   Rewards "), "Microsoft Rewards")
        with self.assertRaises(ErroValidacao):
            v.validar_titulo("   ")
        with self.assertRaisesRegex(ErroValidacao, "máximo"):
            v.validar_titulo("x" * 121)

    def test_antecedencia(self):
        self.assertEqual(v.validar_antecedencia("10"), 10)
        self.assertEqual(v.validar_antecedencia(15.0), 15)
        self.assertEqual(v.validar_antecedencia(None), 0)
        for ruim in (-1, 10081, "dez", True, 2.5):
            with self.subTest(ruim=ruim), self.assertRaises(ErroValidacao):
                v.validar_antecedencia(ruim)

    def test_repeticao_aceita_sinonimos(self):
        self.assertEqual(v.validar_repeticao("Diária"), "diaria")
        self.assertEqual(v.validar_repeticao("todo dia"), "diaria")
        self.assertEqual(v.validar_repeticao("dias úteis"), "dias_uteis")
        self.assertEqual(v.validar_repeticao("dias_uteis"), "dias_uteis")
        self.assertEqual(v.validar_repeticao(None), "nenhuma")
        with self.assertRaisesRegex(ErroValidacao, "Use uma destas"):
            v.validar_repeticao("de vez em quando")

    def test_status(self):
        self.assertEqual(v.validar_status_filtro("Pendentes"), "pendente")
        self.assertEqual(v.validar_status_filtro("concluídos"), "concluido")
        self.assertEqual(v.validar_status_filtro(None), "pendente")
        with self.assertRaises(ErroValidacao):
            v.validar_status_filtro("perdidos")

    def test_chave_do_titulo_ignora_acentos_e_caixa(self):
        self.assertEqual(v.chave_titulo("Reunião  Geral"), v.chave_titulo("reuniao geral"))


class TestTextos(unittest.TestCase):
    def test_quando(self):
        ref = L("2026-12-10T01:00")  # quinta-feira
        self.assertEqual(v.formatar_quando(L("2026-12-10T13:00"), ref), "hoje às 13:00")
        self.assertEqual(v.formatar_quando(L("2026-12-11T09:05"), ref), "amanhã às 09:05")
        self.assertEqual(v.formatar_quando(L("2026-12-09T13:00"), ref), "ontem às 13:00")
        self.assertEqual(v.formatar_quando(L("2026-12-14T08:00"), ref), "segunda-feira, 14/12 às 08:00")
        self.assertEqual(v.formatar_quando(L("2026-12-25T20:00"), ref), "sex, 25/12 às 20:00")
        self.assertEqual(v.formatar_quando(L("2027-01-04T10:00"), ref), "04/01/2027 às 10:00")

    def test_antecedencia(self):
        self.assertEqual(v.formatar_antecedencia(0), "na hora")
        self.assertEqual(v.formatar_antecedencia(10), "10 min antes")
        self.assertEqual(v.formatar_antecedencia(60), "1 h antes")
        self.assertEqual(v.formatar_antecedencia(90), "1 h 30 min antes")
        self.assertEqual(v.formatar_antecedencia(1440), "1 dia antes")
        self.assertEqual(v.formatar_antecedencia(2880), "2 dias antes")

    def test_link(self):
        descricao = "Buscas e conjunto diário: https://rewards.bing.com/dashboard."
        self.assertEqual(v.extrair_link(descricao), "https://rewards.bing.com/dashboard")
        self.assertEqual(v.remover_links(descricao), "Buscas e conjunto diário")
        self.assertIsNone(v.extrair_link("sem link"))


if __name__ == "__main__":
    unittest.main()
