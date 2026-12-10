import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from nucleo import servico
from nucleo.erros import ErroDuplicata, ErroNaoEncontrado, ErroValidacao

from .utilitarios import L

REWARDS = "Fazer as buscas e o conjunto diário: https://rewards.bing.com/dashboard"


class Base(unittest.TestCase):
    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.arquivo = Path(self._pasta.name) / "compromissos.json"
        self.agora = L("2026-12-10T01:00")  # quinta-feira

    def tearDown(self):
        self._pasta.cleanup()

    def criar(self, titulo, data_hora, descricao="", antecedencia_min=0, repeticao="nenhuma", agora=None):
        return servico.criar(
            titulo, data_hora, descricao, antecedencia_min, repeticao, caminho=self.arquivo, agora=agora or self.agora
        )

    def rewards(self):
        return self.criar("Microsoft Rewards", "2026-12-10T13:00", REWARDS, 0, "diaria")["compromisso"]

    def listar(self, **kw):
        kw.setdefault("agora", self.agora)
        return servico.listar(caminho=self.arquivo, **kw)

    def avisos(self, quando):
        return [c["titulo"] for c in servico.verificar_avisos(caminho=self.arquivo, agora=L(quando))]


class TestCriar(Base):
    def test_rewards_diario_com_link(self):
        c = self.rewards()
        self.assertEqual(c["quando"], "hoje às 13:00")
        self.assertEqual(c["link"], "https://rewards.bing.com/dashboard")
        self.assertTrue(c["recorrente"])
        self.assertEqual(c["status"], "pendente")
        dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
        self.assertEqual(len(dados["compromissos"]), 1)
        self.assertEqual(dados["compromissos"][0]["data_hora"], c["data_hora"])

    def test_duplicata_e_recusada(self):
        self.rewards()
        with self.assertRaisesRegex(ErroDuplicata, "Já existe"):
            self.rewards()
        # uma ocorrência futura da série também é duplicata, mesmo com outra caixa e espaços
        with self.assertRaises(ErroDuplicata):
            self.criar("microsoft   REWARDS", "2026-12-12T13:00")
        self.assertEqual(self.listar()["total"], 1)

    def test_mesma_serie_comecando_antes_tambem_e_duplicata(self):
        self.rewards()
        with self.assertRaises(ErroDuplicata):
            self.criar("Microsoft Rewards", "2026-12-09T13:00", repeticao="diaria")

    def test_conflito_de_horario_vira_aviso(self):
        self.rewards()
        resultado = self.criar("Almoço com a Ana", "2026-12-11T13:20")
        self.assertEqual(len(resultado["conflitos"]), 1)
        self.assertEqual(resultado["conflitos"][0]["titulo"], "Microsoft Rewards")
        self.assertEqual(resultado["conflitos"][0]["diferenca_min"], 20)
        self.assertIn("Conflito de horário", resultado["avisos"][0])
        longe = self.criar("Academia", "2026-12-11T15:00")
        self.assertEqual(longe["conflitos"], [])

    def test_horario_que_ja_passou(self):
        with self.assertRaisesRegex(ErroValidacao, "já passou"):
            self.criar("Ontem", "2026-12-09T10:00")
        quase_agora = self.criar("Agora há pouco", "2026-12-10T00:57")["compromisso"]
        self.assertEqual(quase_agora["status"], "atrasado")

    def test_repeticao_no_passado_comeca_na_proxima(self):
        resultado = self.criar("Remédio", "2026-12-09T08:00", repeticao="diaria")
        self.assertEqual(datetime.fromisoformat(resultado["compromisso"]["data_hora"]), L("2026-12-10T08:00"))
        self.assertIn("já passou", resultado["avisos"][0])

    def test_dias_uteis_no_sabado_vai_para_segunda(self):
        resultado = self.criar("Bater o ponto", "2026-12-12T09:00", repeticao="dias_uteis")
        self.assertEqual(datetime.fromisoformat(resultado["compromisso"]["data_hora"]), L("2026-12-14T09:00"))
        self.assertIn("dias úteis", resultado["avisos"][0])


class TestListar(Base):
    def test_padrao_um_por_compromisso_em_ordem(self):
        self.criar("Dentista", "2026-12-11T09:00")
        self.rewards()
        titulos = [c["titulo"] for c in self.listar()["compromissos"]]
        self.assertEqual(titulos, ["Microsoft Rewards", "Dentista"])

    def test_periodo_expande_as_repeticoes(self):
        self.rewards()
        self.criar("Dentista", "2026-12-11T09:00")
        resultado = self.listar(inicio="2026-12-10", fim="2026-12-16")
        self.assertEqual(resultado["total"], 8)
        self.assertEqual(sum(c["titulo"] == "Microsoft Rewards" for c in resultado["compromissos"]), 7)

    def test_limite_da_listagem(self):
        self.rewards()
        padrao = self.listar(inicio="2026-12-10", fim="2027-12-31")  # o servidor MCP corta em 200
        self.assertEqual((padrao["total"], padrao["truncado"]), (servico.LIMITE_LISTAGEM, True))
        calendario = self.listar(inicio="2026-12-10", fim="2027-12-31", limite=1000)  # o app pede mais
        self.assertEqual((calendario["total"], calendario["truncado"]), (387, False))
        self.assertEqual(self.listar(inicio="2026-12-10", fim="2026-12-16", limite=3)["total"], 3)

    def test_filtro_de_atrasados_e_concluidos(self):
        self.rewards()
        dentista = self.criar("Dentista", "2026-12-10T09:00")["compromisso"]
        depois = L("2026-12-10T14:00")
        atrasados = self.listar(status="atrasado", agora=depois)["compromissos"]
        self.assertEqual({c["titulo"] for c in atrasados}, {"Microsoft Rewards", "Dentista"})
        servico.concluir(dentista["id"], caminho=self.arquivo, agora=depois)
        self.assertEqual([c["titulo"] for c in self.listar(status="concluido", agora=depois)["compromissos"]], ["Dentista"])
        self.assertEqual([c["titulo"] for c in self.listar(agora=depois)["compromissos"]], ["Microsoft Rewards"])

    def test_periodo_invertido(self):
        with self.assertRaisesRegex(ErroValidacao, "depois do fim"):
            self.listar(inicio="2026-12-12", fim="2026-12-11")


class TestEditarConcluirExcluir(Base):
    def test_editar_data_e_titulo(self):
        c = self.criar("Dentista", "2026-12-11T09:00")["compromisso"]
        resultado = servico.editar(
            c["id"], {"data_hora": "2026-12-11T15:00", "titulo": "Dentista (Dra. Lu)"}, caminho=self.arquivo, agora=self.agora
        )
        self.assertEqual(resultado["compromisso"]["titulo"], "Dentista (Dra. Lu)")
        self.assertEqual(resultado["compromisso"]["quando"], "amanhã às 15:00")

    def test_editar_recusa_campo_desconhecido_e_id_inexistente(self):
        c = self.criar("Dentista", "2026-12-11T09:00")["compromisso"]
        with self.assertRaisesRegex(ErroValidacao, "Não dá para editar cor"):
            servico.editar(c["id"], {"cor": "verde"}, caminho=self.arquivo, agora=self.agora)
        with self.assertRaises(ErroNaoEncontrado):
            servico.editar("abc12345", {"titulo": "x"}, caminho=self.arquivo, agora=self.agora)

    def test_editar_nao_deixa_duplicar(self):
        self.criar("Reunião", "2026-12-11T10:00")
        cafe = self.criar("Café", "2026-12-11T11:00")["compromisso"]
        with self.assertRaises(ErroDuplicata):
            servico.editar(cafe["id"], {"titulo": "reuniao", "data_hora": "2026-12-11T10:00"}, caminho=self.arquivo, agora=self.agora)

    def test_concluir_unico_e_reabrir_pela_data(self):
        c = self.criar("Dentista", "2026-12-11T09:00")["compromisso"]
        servico.concluir(c["id"], caminho=self.arquivo, agora=self.agora)
        de_novo = servico.concluir(c["id"], caminho=self.arquivo, agora=self.agora)
        self.assertIn("já estava concluído", de_novo["mensagem"])
        reaberto = servico.editar(c["id"], {"data_hora": "2026-12-18T09:00"}, caminho=self.arquivo, agora=self.agora)
        self.assertEqual(reaberto["compromisso"]["status"], "pendente")
        self.assertTrue(any("pendente" in aviso for aviso in reaberto["avisos"]))

    def test_concluir_repeticao_passa_para_a_proxima(self):
        c = self.rewards()
        resultado = servico.concluir(c["id"], caminho=self.arquivo, agora=L("2026-12-10T13:05"))
        self.assertEqual(datetime.fromisoformat(resultado["compromisso"]["data_hora"]), L("2026-12-11T13:00"))
        self.assertIn("Próxima vez: amanhã às 13:00", resultado["mensagem"])
        self.assertEqual(datetime.fromisoformat(resultado["compromisso"]["ultima_conclusao"]["ocorrencia"]), L("2026-12-10T13:00"))

    def test_mensal_do_dia_31(self):
        c = self.criar("Fatura", "2027-01-31T09:00", repeticao="mensal")["compromisso"]
        fev = servico.concluir(c["id"], caminho=self.arquivo, agora=self.agora)["compromisso"]
        self.assertEqual(datetime.fromisoformat(fev["data_hora"]), L("2027-02-28T09:00"))
        mar = servico.concluir(c["id"], caminho=self.arquivo, agora=self.agora)["compromisso"]
        self.assertEqual(datetime.fromisoformat(mar["data_hora"]), L("2027-03-31T09:00"))

    def test_excluir(self):
        c = self.rewards()
        resultado = servico.excluir(c["id"], caminho=self.arquivo, agora=self.agora)
        self.assertIn("todas as repetições", resultado["mensagem"])
        self.assertEqual(self.listar()["total"], 0)
        with self.assertRaises(ErroNaoEncontrado):
            servico.excluir(c["id"], caminho=self.arquivo, agora=self.agora)


class TestAvisos(Base):
    def test_antecedencia_e_adiar(self):
        c = self.criar("Dentista", "2026-12-10T13:00", antecedencia_min=10)["compromisso"]
        self.assertEqual(self.avisos("2026-12-10T12:49"), [])
        self.assertEqual(self.avisos("2026-12-10T12:50"), ["Dentista"])
        self.assertEqual(self.avisos("2026-12-10T12:51"), [])
        servico.adiar(c["id"], 10, caminho=self.arquivo, agora=L("2026-12-10T12:51"))
        self.assertEqual(self.avisos("2026-12-10T13:00"), [])
        self.assertEqual(self.avisos("2026-12-10T13:01"), ["Dentista"])

    def test_rewards_avisa_uma_vez_por_dia(self):
        self.rewards()
        self.assertEqual(self.avisos("2026-12-10T12:59"), [])
        self.assertEqual(self.avisos("2026-12-10T13:00"), ["Microsoft Rewards"])
        self.assertEqual(self.avisos("2026-12-10T18:00"), [])
        self.assertEqual(self.avisos("2026-12-11T12:59"), [])
        self.assertEqual(self.avisos("2026-12-11T13:00"), ["Microsoft Rewards"])

    def test_pc_desligado_por_dias_gera_um_aviso_so(self):
        self.rewards()
        devidos = servico.verificar_avisos(caminho=self.arquivo, agora=L("2026-12-13T15:00"))
        self.assertEqual(len(devidos), 1)
        self.assertEqual(datetime.fromisoformat(devidos[0]["data_hora"]), L("2026-12-13T13:00"))
        self.assertEqual(devidos[0]["status"], "atrasado")

    def test_concluido_nao_avisa(self):
        c = self.criar("Dentista", "2026-12-10T13:00")["compromisso"]
        servico.concluir(c["id"], caminho=self.arquivo, agora=self.agora)
        self.assertEqual(self.avisos("2026-12-10T13:00"), [])


if __name__ == "__main__":
    unittest.main()
