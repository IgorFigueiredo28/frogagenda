"""Teste de fumaça do app (tkinter), com o som desligado."""

import os
import tempfile
import tkinter as tk
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import ttk
from unittest import mock

os.environ["FROGAGENDA_SILENCIO"] = "1"  # nunca tocar som em teste

from interface import janela  # noqa: E402
from interface.formulario import Formulario  # noqa: E402
from nucleo import servico  # noqa: E402
from nucleo import validacao as v  # noqa: E402


def widgets(raiz):
    for filho in raiz.winfo_children():
        yield filho
        yield from widgets(filho)


def dia_de(item: dict) -> date:
    return datetime.fromisoformat(item["data_hora"]).date()


class TestApp(unittest.TestCase):
    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.arquivo = Path(self._pasta.name) / "compromissos.json"
        agora = v.agora()
        servico.criar(
            "Microsoft Rewards",
            agora - timedelta(minutes=1),
            "Buscas e conjunto diário: https://rewards.bing.com/dashboard",
            0,
            "diaria",
            caminho=self.arquivo,
        )
        servico.criar("Dentista", agora + timedelta(days=2), caminho=self.arquivo)
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = janela.AppFrogAgenda(self.root, self.arquivo, timers=False)
        self.root.update()
        self.rewards = self.item("Microsoft Rewards")
        self.dentista = self.item("Dentista")

    def tearDown(self):
        for aviso in list(self.app.avisos_abertos):
            aviso.top.destroy()
        self.root.destroy()
        self._pasta.cleanup()

    def item(self, titulo: str) -> dict:
        return next(i for i in self.app.todos if i["titulo"] == titulo)

    def cartao(self, titulo: str):
        return next(c for c in self.app.cartoes if c.item["titulo"] == titulo)

    def titulos_na_agenda(self) -> list[str]:
        return [c.item["titulo"] for c in self.app.cartoes]

    def test_dia_escolhido_mostra_os_compromissos(self):
        app = self.app
        app.escolher_dia(dia_de(self.rewards))
        self.root.update()
        rewards = self.cartao("Microsoft Rewards")
        self.assertEqual(list(rewards.botoes), ["Abrir link", "Concluir", "Editar", "Excluir"])
        self.assertEqual(app.calendario.escolhido, dia_de(self.rewards))

        # no dia do dentista o Rewards também aparece (todo dia), mas sem "Concluir":
        # o núcleo só conclui a ocorrência atual de uma repetição
        app.escolher_dia(dia_de(self.dentista))
        self.root.update()
        self.assertEqual(set(self.titulos_na_agenda()), {"Dentista", "Microsoft Rewards"})
        self.assertNotIn("Concluir", self.cartao("Microsoft Rewards").botoes)
        self.assertIn("Concluir", self.cartao("Dentista").botoes)
        self.assertIn("pendente", app.calendario.marcas[dia_de(self.dentista)])
        self.assertTrue(app.lbl_resumo.cget("text").endswith("com 2 compromissos"))

    def test_dia_vazio_e_navegacao_do_calendario(self):
        app = self.app
        passado = dia_de(self.rewards) - timedelta(days=10)
        app.calendario.escolher(passado)  # como um clique no calendário
        self.root.update()
        self.assertEqual(app.dia, passado)
        self.assertEqual(app.cartoes, [])
        self.assertTrue(app.vazio.place_info())
        self.assertEqual(app.lbl_vazio.cget("text"), "Nenhum compromisso neste dia.")

        mes = (app.calendario.ano, app.calendario.mes)
        app.calendario.mudar_mes(1)
        self.assertNotEqual((app.calendario.ano, app.calendario.mes), mes)
        self.assertEqual(app.dia, passado)  # mudar o mês não muda o dia da agenda
        app.calendario.ir_para_hoje()
        self.assertEqual(app.dia, date.today())
        self.assertEqual((app.calendario.ano, app.calendario.mes), (date.today().year, date.today().month))

    def test_hoje_mostra_o_que_ficou_para_tras(self):
        quando = (v.agora() - timedelta(days=2)).replace(hour=10, minute=0, second=0)
        servico.criar("Renovar a CNH", quando, caminho=self.arquivo, agora=quando - timedelta(hours=1))
        self.app.recarregar(selecionar=date.today())
        self.root.update()
        self.assertIn("Renovar a CNH", [i["titulo"] for i in self.app.para_tras])
        self.assertIn("Renovar a CNH", self.titulos_na_agenda())
        self.assertIn("para trás", self.app.lbl_resumo.cget("text"))

        self.cartao("Renovar a CNH").botoes["Concluir"].invoke()
        self.root.update()
        self.assertNotIn("Renovar a CNH", [i["titulo"] for i in self.app.para_tras])
        self.assertEqual(self.item("Renovar a CNH")["status"], "concluido")

    def test_excluir_pergunta_antes(self):
        with mock.patch.object(janela.dialogo, "confirmar", return_value=False) as pergunta:
            self.app.excluir(self.dentista)
        pergunta.assert_called_once()
        self.assertIn("Dentista", [i["titulo"] for i in self.app.todos])
        with mock.patch.object(janela.dialogo, "confirmar", return_value=True):
            self.app.excluir(self.dentista)
        self.assertNotIn("Dentista", [i["titulo"] for i in self.app.todos])

    def test_aviso_com_link_concluir(self):
        devidos = servico.verificar_avisos(caminho=self.arquivo)
        self.assertEqual([d["titulo"] for d in devidos], ["Microsoft Rewards"])
        for compromisso in devidos:
            self.app.mostrar_aviso(compromisso)
        self.root.update()
        self.assertEqual(len(self.app.avisos_abertos), 1)
        aviso = self.app.avisos_abertos[0]
        botoes = [w.cget("text") for w in widgets(aviso.top) if isinstance(w, ttk.Button)]
        self.assertEqual(botoes, ["Abrir link", "Concluir", "Adiar 10 min"])
        textos = [w.cget("text") for w in widgets(aviso.top) if isinstance(w, tk.Label)]
        self.assertIn("Croac! Isso ficou para trás", textos)
        self.assertIn("Buscas e conjunto diário", textos)
        aviso.concluir()
        self.root.update()
        self.assertEqual(self.app.avisos_abertos, [])
        self.assertEqual(servico.verificar_avisos(caminho=self.arquivo), [])
        rewards = next(c for c in servico.listar(caminho=self.arquivo)["compromissos"] if c["titulo"] == "Microsoft Rewards")
        self.assertTrue(rewards["quando"].startswith("amanhã"))

    def test_formulario_cria_e_mostra_erros(self):
        alvo = v.agora() + timedelta(days=1, hours=3)
        with mock.patch.object(janela.dialogo, "informar"):
            form = Formulario(self.app)
            form.var_titulo.set("Pagar a conta de luz")
            form.var_data.set(alvo.strftime("%d/%m/%Y"))
            form.var_hora.set("")
            form.salvar()
            self.assertIn("Preencha a hora", form.lbl_erro.cget("text"))
            form.var_hora.set(alvo.strftime("%H:%M"))
            form.var_antecedencia.set("30 min antes")
            form.salvar()
            self.root.update()
        self.assertEqual(self.app.dia, alvo.date())  # a agenda pula para o dia do que foi criado
        self.assertIn("Pagar a conta de luz", self.titulos_na_agenda())
        self.assertEqual(self.item("Pagar a conta de luz")["antecedencia_min"], 30)

    def test_formulario_comeca_no_dia_escolhido(self):
        futuro = date.today() + timedelta(days=5)
        self.app.escolher_dia(futuro)
        form = Formulario(self.app)
        self.assertEqual(form.var_data.get(), futuro.strftime("%d/%m/%Y"))
        self.assertEqual(form.var_hora.get(), "09:00")
        form.var_antecedencia.set("45")  # minutos digitados também valem
        self.assertEqual(form._campos()["antecedencia_min"], 45)
        form.top.destroy()

    def test_recarrega_quando_outro_programa_grava(self):
        criado = servico.criar("Criado pelo Claude", v.agora() + timedelta(days=3), caminho=self.arquivo)["compromisso"]
        self.app.checar_arquivo()
        self.assertIn("Criado pelo Claude", [i["titulo"] for i in self.app.todos])
        self.assertIn(dia_de(criado), self.app.calendario.marcas)
        self.app.escolher_dia(dia_de(criado))
        self.assertIn("Criado pelo Claude", self.titulos_na_agenda())


class TestTextos(unittest.TestCase):
    def test_titulo_e_resumo_do_dia(self):
        hoje = date(2026, 12, 10)
        self.assertEqual(janela.titulo_do_dia(hoje, hoje), "Quinta-feira, 10 de dezembro")
        self.assertEqual(janela.titulo_do_dia(date(2027, 1, 1), hoje), "Sexta-feira, 1 de janeiro de 2027")
        self.assertEqual(janela.resumo_do_dia(hoje, hoje, 1), "Hoje, com 1 compromisso")
        self.assertEqual(janela.resumo_do_dia(date(2026, 12, 11), hoje, 0), "Amanhã, sem compromissos")
        self.assertEqual(janela.resumo_do_dia(date(2026, 12, 15), hoje, 2), "Daqui a 5 dias, com 2 compromissos")
        self.assertEqual(janela.resumo_do_dia(date(2026, 12, 7), hoje, 1), "Há 3 dias, com 1 compromisso")
        self.assertEqual(
            janela.resumo_do_dia(hoje, hoje, 0, 2), "Hoje, sem compromissos e 2 que ficaram para trás"
        )
        self.assertEqual(janela.dia_curto(date(2026, 12, 9), hoje), "ontem")
        self.assertEqual(janela.dia_curto(date(2026, 12, 3), hoje), "qui, 03/12")


if __name__ == "__main__":
    unittest.main()
