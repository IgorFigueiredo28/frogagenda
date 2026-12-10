"""Testa o servidor MCP de verdade: processo separado, falando por stdio."""

import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from mcp import Client, StdioServerParameters

from .utilitarios import RAIZ

SERVIDOR = RAIZ / "mcp_server.py"
FERRAMENTAS = {
    "data_hora_atual",
    "criar_compromisso",
    "listar_compromissos",
    "editar_compromisso",
    "concluir_compromisso",
    "excluir_compromisso",
}


def texto(resultado) -> str:
    return " ".join(getattr(bloco, "text", "") for bloco in resultado.content)


class TestServidorMCP(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.arquivo = Path(self._pasta.name) / "compromissos.json"
        self.parametros = StdioServerParameters(
            command=sys.executable,
            args=[str(SERVIDOR)],
            env={"FROGAGENDA_ARQUIVO": str(self.arquivo)},
            cwd=self._pasta.name,
        )

    async def asyncTearDown(self):
        self._pasta.cleanup()

    async def test_ferramentas_e_instrucoes_em_portugues(self):
        async with Client(self.parametros) as cliente:
            ferramentas = {t.name: t for t in (await cliente.list_tools()).tools}
            instrucoes = cliente.instructions or ""
        self.assertEqual(set(ferramentas), FERRAMENTAS)
        self.assertIn("pergunte antes de criar", instrucoes)
        self.assertIn("espere o usuário confirmar", instrucoes)
        data_hora = ferramentas["criar_compromisso"].input_schema["properties"]["data_hora"]["description"]
        self.assertIn("pergunte antes", data_hora)
        self.assertIn("confirmar", ferramentas["excluir_compromisso"].description)
        self.assertTrue(ferramentas["excluir_compromisso"].annotations.destructive_hint)
        self.assertTrue(ferramentas["listar_compromissos"].annotations.read_only_hint)
        repeticao = ferramentas["criar_compromisso"].input_schema["properties"]["repeticao"]
        self.assertIn("diaria", json.dumps(repeticao))

    async def test_fluxo_completo(self):
        amanha = (datetime.now().astimezone() + timedelta(days=1)).replace(hour=13, minute=0, second=0, microsecond=0)
        async with Client(self.parametros) as cliente:
            agora = await cliente.call_tool("data_hora_atual", {})
            self.assertFalse(agora.is_error)
            self.assertIn("dia_semana", agora.structured_content)
            datetime.fromisoformat(agora.structured_content["agora"])

            criado = await cliente.call_tool(
                "criar_compromisso",
                {
                    "titulo": "Microsoft Rewards",
                    "data_hora": amanha.isoformat(),
                    "descricao": "Buscas e conjunto diário: https://rewards.bing.com/dashboard",
                    "repeticao": "diaria",
                },
            )
            self.assertFalse(criado.is_error, texto(criado))
            rewards = criado.structured_content["compromisso"]
            self.assertEqual(rewards["link"], "https://rewards.bing.com/dashboard")

            duplicado = await cliente.call_tool(
                "criar_compromisso", {"titulo": "Microsoft Rewards", "data_hora": amanha.isoformat(), "repeticao": "diaria"}
            )
            self.assertTrue(duplicado.is_error)
            self.assertIn("Já existe", texto(duplicado))

            sem_hora = await cliente.call_tool(
                "criar_compromisso", {"titulo": "Pagar a conta", "data_hora": amanha.date().isoformat()}
            )
            self.assertTrue(sem_hora.is_error)
            self.assertIn("Falta a hora", texto(sem_hora))

            almoco = await cliente.call_tool(
                "criar_compromisso", {"titulo": "Almoço", "data_hora": (amanha + timedelta(minutes=15)).isoformat()}
            )
            self.assertFalse(almoco.is_error, texto(almoco))
            self.assertIn("Conflito de horário", " ".join(almoco.structured_content["avisos"]))
            id_almoco = almoco.structured_content["compromisso"]["id"]

            lista = await cliente.call_tool("listar_compromissos", {})
            self.assertEqual(lista.structured_content["total"], 2)

            semana = await cliente.call_tool(
                "listar_compromissos",
                {"inicio": amanha.date().isoformat(), "fim": (amanha + timedelta(days=6)).date().isoformat()},
            )
            self.assertEqual(semana.structured_content["total"], 8)

            editado = await cliente.call_tool(
                "editar_compromisso", {"id": id_almoco, "campos": {"data_hora": (amanha + timedelta(hours=3)).isoformat()}}
            )
            self.assertFalse(editado.is_error, texto(editado))
            self.assertEqual(editado.structured_content["avisos"], [])

            campo_estranho = await cliente.call_tool("editar_compromisso", {"id": id_almoco, "campos": {"cor": "verde"}})
            self.assertTrue(campo_estranho.is_error)

            concluido = await cliente.call_tool("concluir_compromisso", {"id": rewards["id"]})
            self.assertFalse(concluido.is_error, texto(concluido))
            proxima = datetime.fromisoformat(concluido.structured_content["compromisso"]["data_hora"])
            self.assertEqual(proxima, amanha + timedelta(days=1))

            excluido = await cliente.call_tool("excluir_compromisso", {"id": id_almoco})
            self.assertFalse(excluido.is_error, texto(excluido))
            inexistente = await cliente.call_tool("excluir_compromisso", {"id": id_almoco})
            self.assertTrue(inexistente.is_error)
            self.assertIn("Não achei", texto(inexistente))

        dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
        self.assertEqual([c["titulo"] for c in dados["compromissos"]], ["Microsoft Rewards"])
        log = (self.arquivo.parent / "logs" / "mcp_server.log").read_text(encoding="utf-8")
        self.assertIn("criar_compromisso", log)


class TestSaidaPadrao(unittest.TestCase):
    """O stdout é o canal do protocolo: nenhum log ou print pode aparecer nele."""

    def test_stdout_so_tem_json_rpc(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            ambiente = dict(os.environ, FROGAGENDA_ARQUIVO=str(Path(pasta) / "compromissos.json"))
            processo = subprocess.Popen(
                [sys.executable, str(SERVIDOR)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=ambiente,
                cwd=pasta,
            )
            linhas: queue.Queue = queue.Queue()
            recebidas = []

            def ler_stdout():
                for linha in processo.stdout:
                    linhas.put(linha)
                linhas.put(None)

            threading.Thread(target=ler_stdout, daemon=True).start()
            leitor_stderr = threading.Thread(target=processo.stderr.read, daemon=True)
            leitor_stderr.start()

            def enviar(mensagem):
                processo.stdin.write((json.dumps(mensagem) + "\n").encode("utf-8"))
                processo.stdin.flush()

            def esperar(ident, prazo=60):
                limite = time.monotonic() + prazo
                while time.monotonic() < limite:
                    try:
                        linha = linhas.get(timeout=max(limite - time.monotonic(), 0.1))
                    except queue.Empty:
                        break
                    if linha is None:
                        break
                    mensagem = json.loads(linha)  # uma linha que não é JSON derruba o teste
                    recebidas.append(mensagem)
                    if mensagem.get("id") == ident:
                        return mensagem
                self.fail(f"sem resposta para o id {ident}; recebido: {recebidas}")

            try:
                enviar(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {
                            "protocolVersion": "2025-06-18",
                            "capabilities": {},
                            "clientInfo": {"name": "teste", "version": "0"},
                        },
                    }
                )
                self.assertIn("result", esperar(1))
                enviar({"jsonrpc": "2.0", "method": "notifications/initialized"})
                enviar({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
                nomes = {t["name"] for t in esperar(2)["result"]["tools"]}
                self.assertEqual(nomes, FERRAMENTAS)
                enviar(
                    {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "data_hora_atual", "arguments": {}}}
                )
                self.assertFalse(esperar(3)["result"].get("isError"))
                enviar(
                    {
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "tools/call",
                        "params": {"name": "criar_compromisso", "arguments": {"titulo": "X", "data_hora": "2031-01-01"}},
                    }
                )
                resposta = esperar(4)["result"]
                self.assertTrue(resposta["isError"])
                self.assertIn("Falta a hora", json.dumps(resposta, ensure_ascii=False))
            finally:
                processo.stdin.close()
                try:
                    processo.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    processo.kill()
                    processo.wait()
            while True:
                try:
                    linha = linhas.get(timeout=5)
                except queue.Empty:
                    break
                if linha is None:
                    break
                json.loads(linha)
            leitor_stderr.join(5)
            processo.stdout.close()
            processo.stderr.close()


if __name__ == "__main__":
    unittest.main()
