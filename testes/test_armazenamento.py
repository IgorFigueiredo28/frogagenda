import json
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from pathlib import Path

from nucleo import armazenamento, servico
from nucleo.erros import ErroArmazenamento

from .utilitarios import RAIZ

GRAVADOR = textwrap.dedent(
    """
    import sys
    sys.path.insert(0, sys.argv[1])
    from nucleo import servico
    processo, arquivo = sys.argv[2], sys.argv[3]
    for i in range(12):
        servico.criar(f"Tarefa {processo}-{i}", "2031-01-0{d}T10:00".format(d=1 + int(processo)), caminho=arquivo)
        servico.listar(caminho=arquivo)
    """
)


class TestArmazenamento(unittest.TestCase):
    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.arquivo = Path(self._pasta.name) / "compromissos.json"

    def tearDown(self):
        self._pasta.cleanup()

    def test_varios_processos_gravando_ao_mesmo_tempo(self):
        processos = [
            subprocess.Popen([sys.executable, "-c", GRAVADOR, str(RAIZ), str(n), str(self.arquivo)])
            for n in range(4)
        ]
        for processo in processos:
            self.assertEqual(processo.wait(timeout=180), 0)
        dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
        titulos = [c["titulo"] for c in dados["compromissos"]]
        self.assertEqual(len(titulos), 48)
        self.assertEqual(len(set(titulos)), 48)
        self.assertEqual(len({c["id"] for c in dados["compromissos"]}), 48)

    def test_varias_threads_no_mesmo_processo(self):
        erros = []

        def gravar(n):
            try:
                for i in range(10):
                    servico.criar(f"Thread {n}-{i}", f"2031-02-0{n + 1}T10:00", caminho=self.arquivo)
            except Exception as erro:  # pragma: no cover - aparece na asserção
                erros.append(erro)

        threads = [threading.Thread(target=gravar, args=(n,)) for n in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        self.assertEqual(erros, [])
        self.assertEqual(len(armazenamento.ler(self.arquivo)["compromissos"]), 40)

    def test_json_corrompido_nao_e_sobrescrito(self):
        self.arquivo.write_text("{ quebrado", encoding="utf-8")
        with self.assertRaisesRegex(ErroArmazenamento, "corrompido"):
            servico.criar("Teste", "2031-01-01T10:00", caminho=self.arquivo)
        self.assertEqual(self.arquivo.read_text(encoding="utf-8"), "{ quebrado")

    def test_arquivo_ocupado_desiste_com_mensagem(self):
        resultado = {}

        def tentar():
            try:
                armazenamento.ler(self.arquivo, espera_max=0.3)
            except ErroArmazenamento as erro:
                resultado["erro"] = str(erro)

        with armazenamento.trava_de_arquivo(armazenamento.caminho_trava(self.arquivo)):
            t = threading.Thread(target=tentar)
            t.start()
            t.join(10)
        self.assertIn("ocupado", resultado.get("erro", ""))

    def test_gravacao_atomica_com_copia_anterior(self):
        servico.criar("Um", "2031-01-01T10:00", caminho=self.arquivo)
        servico.criar("Dois", "2031-01-02T10:00", caminho=self.arquivo)
        self.assertFalse(self.arquivo.with_name("compromissos.json.tmp").exists())
        anterior = json.loads(self.arquivo.with_name("compromissos.json.bak").read_text(encoding="utf-8"))
        self.assertEqual([c["titulo"] for c in anterior["compromissos"]], ["Um"])

    def test_leitura_sem_mudanca_nao_regrava(self):
        servico.criar("Um", "2031-01-01T10:00", caminho=self.arquivo)
        antes = armazenamento.assinatura(self.arquivo)
        servico.listar(caminho=self.arquivo)
        servico.verificar_avisos(caminho=self.arquivo)
        self.assertEqual(armazenamento.assinatura(self.arquivo), antes)


if __name__ == "__main__":
    unittest.main()
