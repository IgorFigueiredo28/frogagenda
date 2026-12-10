"""Teste de fumaça do app (tkinter), com o som desligado."""

import os
import tempfile
import tkinter as tk
import unittest
from datetime import timedelta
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

    def tearDown(self):
        for aviso in list(self.app.avisos_abertos):
            aviso.top.destroy()
        self.root.destroy()
        self._pasta.cleanup()

    def test_lista_filtros_e_detalhes(self):
        linhas = self.app.tree.get_children()
        self.assertEqual(len(linhas), 2)
        self.assertEqual(self.app.botoes_filtro["pendente"][0].cget("text"), "Pendentes (2)")
        self.assertEqual(self.app.botoes_filtro["atrasado"][0].cget("text"), "Atrasados (1)")
        rewards = next(i for i in linhas if self.app.itens[i]["titulo"] == "Microsoft Rewards")
        self.app.tree.selection_set(rewards)
        self.root.update()
        self.assertEqual(self.app.lbl_det_titulo.cget("text"), "Microsoft Rewards")
        self.assertTrue(self.app.btn_link.grid_info())  # botão "Abrir link" aparece
        self.app.filtro.set("concluido")
        self.app._preencher_lista()
        self.assertEqual(self.app.tree.get_children(), ())
        self.assertTrue(self.app.lbl_vazio.place_info())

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
        self.assertIn("CROAC! ISSO FICOU PARA TRÁS", textos)
        self.assertIn("Buscas e conjunto diário", textos)
        aviso.concluir()
        self.root.update()
        self.assertEqual(self.app.avisos_abertos, [])
        self.assertEqual(servico.verificar_avisos(caminho=self.arquivo), [])
        rewards = next(c for c in servico.listar(caminho=self.arquivo)["compromissos"] if c["titulo"] == "Microsoft Rewards")
        self.assertTrue(rewards["quando"].startswith("amanhã"))

    def test_formulario_cria_e_mostra_erros(self):
        alvo = v.agora() + timedelta(days=1, hours=3)
        with mock.patch.object(janela.messagebox, "showinfo"):
            form = Formulario(self.app)
            form.var_titulo.set("Pagar a conta de luz")
            form.var_data.set(alvo.strftime("%d/%m/%Y"))
            form.var_hora.set("")
            form.salvar()
            self.assertIn("Preencha a hora", form.lbl_erro.cget("text"))
            form.var_hora.set(alvo.strftime("%H:%M"))
            form.var_antecedencia.set("30")
            form.salvar()
            self.root.update()
        titulos = [self.app.itens[i]["titulo"] for i in self.app.tree.get_children()]
        self.assertIn("Pagar a conta de luz", titulos)

    def test_recarrega_quando_outro_programa_grava(self):
        servico.criar("Criado pelo Claude", v.agora() + timedelta(days=3), caminho=self.arquivo)
        self.app.checar_arquivo()
        titulos = [self.app.itens[i]["titulo"] for i in self.app.tree.get_children()]
        self.assertIn("Criado pelo Claude", titulos)


if __name__ == "__main__":
    unittest.main()
