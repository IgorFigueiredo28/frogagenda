"""Armazenamento dos compromissos em JSON, com trava de arquivo.

O app e o servidor MCP podem gravar ao mesmo tempo, então toda leitura e
gravação acontece com uma trava exclusiva num arquivo vizinho
(compromissos.json.lock). A gravação é atômica: escreve num .tmp e troca de
uma vez, guardando a versão anterior em .bak.

O arquivo fica em Documentos\\FrogAgenda, fora do AppData de propósito: o
Claude Desktop é um app empacotado (MSIX) e o Windows desvia as gravações dele
no AppData para uma cópia particular. Em Documentos, o app e o servidor
iniciado pelo Claude enxergam o mesmo arquivo.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Iterator

from .erros import ErroArmazenamento

VERSAO_ARQUIVO = 1
VAR_ARQUIVO = "FROGAGENDA_ARQUIVO"
CONFIG_PADRAO = {"som": True, "avisou_minimizar": False}

log = logging.getLogger("frogagenda.armazenamento")
_trava_do_processo = threading.Lock()


# --- onde ficam os dados -------------------------------------------------------


def pasta_documentos() -> Path:
    """Pasta Documentos de verdade (respeita redirecionamento, como o do OneDrive)."""
    if os.name == "nt":
        try:
            import ctypes
            import uuid
            from ctypes import wintypes

            class _GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", wintypes.DWORD),
                    ("Data2", wintypes.WORD),
                    ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8),
                ]

            documentos = uuid.UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")  # FOLDERID_Documents
            guid = _GUID(
                documentos.time_low,
                documentos.time_mid,
                documentos.time_hi_version,
                (ctypes.c_ubyte * 8)(*documentos.bytes[8:]),
            )
            caminho = ctypes.c_wchar_p()
            shell32 = ctypes.windll.shell32
            if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(caminho)) == 0:
                try:
                    return Path(caminho.value)
                finally:
                    ctypes.windll.ole32.CoTaskMemFree(caminho)
        except (AttributeError, OSError, ValueError):
            pass
    return Path.home() / "Documents"


def caminho_padrao() -> Path:
    """Arquivo de compromissos. A variável FROGAGENDA_ARQUIVO troca o local (testes)."""
    escolhido = os.environ.get(VAR_ARQUIVO, "").strip()
    if escolhido:
        return Path(escolhido).expanduser()
    return pasta_documentos() / "FrogAgenda" / "compromissos.json"


def _resolver(caminho: str | Path | None) -> Path:
    return Path(caminho) if caminho else caminho_padrao()


def caminho_trava(caminho: str | Path | None = None) -> Path:
    arquivo = _resolver(caminho)
    return arquivo.with_name(arquivo.name + ".lock")


# --- trava entre processos ----------------------------------------------------

if os.name == "nt":
    import msvcrt

    def tentar_travar(fd: int) -> None:
        """Trava exclusiva sem esperar; OSError se outro processo já travou."""
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

    def destravar(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:  # pragma: no cover - o FrogAgenda é para Windows, mas a trava funciona fora dele
    import fcntl

    def tentar_travar(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def destravar(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextlib.contextmanager
def trava_de_arquivo(arquivo_trava: Path, espera_max: float = 10.0) -> Iterator[None]:
    arquivo_trava.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(arquivo_trava, os.O_RDWR | os.O_CREAT, 0o666)
    try:
        prazo = time.monotonic() + espera_max
        while True:
            try:
                tentar_travar(fd)
                break
            except OSError:
                if time.monotonic() >= prazo:
                    raise ErroArmazenamento(
                        f"O arquivo de compromissos está ocupado por outro programa há mais de "
                        f"{espera_max:g} s. Tente de novo em instantes."
                    ) from None
                time.sleep(0.02)
        try:
            yield
        finally:
            destravar(fd)
    finally:
        os.close(fd)


# --- leitura e gravação ------------------------------------------------------------


def _estrutura_vazia() -> dict[str, Any]:
    return {"versao": VERSAO_ARQUIVO, "compromissos": []}


def _ler_sem_trava(arquivo: Path) -> dict[str, Any]:
    try:
        texto = arquivo.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return _estrutura_vazia()
    except OSError as erro:
        raise ErroArmazenamento(f"Não consegui ler {arquivo}: {erro.strerror or erro}.") from erro
    if not texto.strip():
        return _estrutura_vazia()
    try:
        dados = json.loads(texto)
    except json.JSONDecodeError as erro:
        raise ErroArmazenamento(
            f"O arquivo {arquivo} está corrompido (JSON inválido na linha {erro.lineno}). "
            f"Não alterei nada; a versão anterior fica em {arquivo.name}.bak."
        ) from None
    if not isinstance(dados, dict) or not isinstance(dados.get("compromissos"), list):
        raise ErroArmazenamento(f"O arquivo {arquivo} não está no formato do FrogAgenda.")
    dados.setdefault("versao", VERSAO_ARQUIVO)
    return dados


def _substituir(origem: Path, destino: Path, tentativas: int = 60) -> None:
    for tentativa in range(tentativas):
        try:
            os.replace(origem, destino)
            return
        except PermissionError:
            # Antivírus, indexador ou OneDrive podem segurar o arquivo por instantes.
            if tentativa == tentativas - 1:
                raise ErroArmazenamento(
                    f"O Windows não deixou gravar {destino}: o arquivo está em uso por outro "
                    "programa (talvez o antivírus ou o OneDrive). Tente de novo."
                ) from None
            time.sleep(0.05)


def _gravar_sem_trava(arquivo: Path, dados: dict[str, Any]) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(dados, ensure_ascii=False, indent=2) + "\n"
    temporario = arquivo.with_name(arquivo.name + ".tmp")
    with open(temporario, "w", encoding="utf-8", newline="\n") as saida:
        saida.write(texto)
        saida.flush()
        os.fsync(saida.fileno())
    if arquivo.exists():
        with contextlib.suppress(OSError):
            shutil.copyfile(arquivo, arquivo.with_name(arquivo.name + ".bak"))
    _substituir(temporario, arquivo)


def _foto(dados: dict[str, Any]) -> str:
    return json.dumps(dados, ensure_ascii=False, sort_keys=True)


@contextlib.contextmanager
def transacao(caminho: str | Path | None = None, *, espera_max: float = 10.0) -> Iterator[dict[str, Any]]:
    """Trava, lê, entrega os dados para alteração e grava se algo mudou.

    Se o bloco levantar um erro, nada é gravado.
    """
    arquivo = _resolver(caminho)
    with _trava_do_processo, trava_de_arquivo(caminho_trava(arquivo), espera_max):
        dados = _ler_sem_trava(arquivo)
        antes = _foto(dados)
        yield dados
        if _foto(dados) != antes:
            _gravar_sem_trava(arquivo, dados)
            log.debug("Gravei %s (%d compromissos)", arquivo, len(dados["compromissos"]))


def ler(caminho: str | Path | None = None, *, espera_max: float = 10.0) -> dict[str, Any]:
    arquivo = _resolver(caminho)
    with _trava_do_processo, trava_de_arquivo(caminho_trava(arquivo), espera_max):
        return _ler_sem_trava(arquivo)


def assinatura(caminho: str | Path | None = None) -> tuple[int, int] | None:
    """Muda sempre que o arquivo muda; o app usa para recarregar a lista."""
    try:
        info = os.stat(_resolver(caminho))
    except FileNotFoundError:
        return None
    return info.st_mtime_ns, info.st_size


# --- preferências do app -----------------------------------------------------------


def caminho_config(caminho: str | Path | None = None) -> Path:
    return _resolver(caminho).with_name("config.json")


def ler_config(caminho: str | Path | None = None) -> dict[str, Any]:
    config = dict(CONFIG_PADRAO)
    try:
        salvo = json.loads(caminho_config(caminho).read_text(encoding="utf-8"))
        if isinstance(salvo, dict):
            config.update(salvo)
    except (OSError, ValueError):
        pass
    return config


def gravar_config(config: dict[str, Any], caminho: str | Path | None = None) -> None:
    destino = caminho_config(caminho)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_name(destino.name + ".tmp")
    temporario.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _substituir(temporario, destino)
