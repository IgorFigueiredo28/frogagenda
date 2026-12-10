"""Servidor MCP do FrogAgenda (transporte stdio, sem abrir portas).

O Claude Desktop inicia este arquivo e conversa com ele pela entrada e saída
padrão. Por isso nada aqui escreve no stdout: os logs vão para
Documentos\\FrogAgenda\\logs\\mcp_server.log e, os mais graves, para o stderr.

Funciona com o app FrogAgenda aberto ou fechado: os dois usam os mesmos módulos
(nucleo/) e o mesmo arquivo JSON, protegido por trava de arquivo. Só o app mostra
os avisos na tela.
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Annotated, Any, Callable, Literal

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp.server import MCPServer  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402
from pydantic import BaseModel, ConfigDict, Field  # noqa: E402

from nucleo import __version__, armazenamento, servico  # noqa: E402
from nucleo.erros import ErroFrogAgenda  # noqa: E402

log = logging.getLogger("frogagenda.mcp")


def _configurar_log() -> None:
    """Configura o log antes do MCPServer, que então não troca os manipuladores."""
    raiz = logging.getLogger()
    formato = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    erros = logging.StreamHandler(sys.stderr)
    erros.setLevel(logging.WARNING)
    erros.setFormatter(formato)
    raiz.addHandler(erros)
    try:
        pasta = armazenamento.caminho_padrao().parent / "logs"
        pasta.mkdir(parents=True, exist_ok=True)
        arquivo = RotatingFileHandler(pasta / "mcp_server.log", maxBytes=512_000, backupCount=2, encoding="utf-8")
        arquivo.setFormatter(formato)
        raiz.addHandler(arquivo)
    except OSError as erro:
        log.warning("Sem arquivo de log (%s); sigo só com o stderr.", erro)
    raiz.setLevel(logging.INFO)


_configurar_log()

INSTRUCOES = """\
FrogAgenda guarda os compromissos e lembretes do usuário num arquivo no PC dele; o app FrogAgenda \
(um sapinho) mostra os avisos no Windows na hora certa, com botão para abrir o link da descrição.

- Antes de transformar "hoje", "amanhã", "sexta" ou "daqui a 2 horas" em data, chame data_hora_atual.
- Datas e horas sempre em ISO 8601 no fuso local, por exemplo 2026-12-11T13:00:00-03:00.
- Se o usuário não disse a data ou a hora, pergunte antes de criar. Não invente horário.
- Antes de excluir, mostre qual compromisso será apagado (título e quando) e espere o usuário confirmar.
- Se a resposta trouxer "avisos" (conflito de horário, data ajustada), conte ao usuário.
- Se o servidor recusar uma duplicata, não tente de novo: diga que já existe e mostre o id.
- Um compromisso que se repete tem um id só: editar ou excluir vale para a série toda, e concluir \
marca a ocorrência atual como feita e passa para a próxima."""

mcp = MCPServer(
    "frogagenda",
    title="FrogAgenda",
    description="Compromissos e lembretes do app FrogAgenda (Windows).",
    instructions=INSTRUCOES,
    version=__version__,
)

Repeticao = Literal["nenhuma", "diaria", "dias_uteis", "semanal", "mensal", "anual"]
StatusFiltro = Literal["pendente", "atrasado", "concluido", "todos"]


def _executar(nome: str, funcao: Callable[..., dict[str, Any]], *args: Any) -> dict[str, Any]:
    log.info("%s %s", nome, args)
    try:
        return funcao(*args)
    except ErroFrogAgenda as erro:
        log.info("%s recusado: %s", nome, erro)
        raise ToolError(str(erro)) from erro


@mcp.tool(
    annotations=ToolAnnotations(
        title="Data e hora atual", read_only_hint=True, idempotent_hint=False, open_world_hint=False
    )
)
def data_hora_atual() -> dict[str, Any]:
    """Devolve a data e a hora atuais do Windows, no fuso local, em ISO 8601, com o dia da semana.

    Chame antes de converter "hoje", "amanhã", "sexta que vem" ou "daqui a 2 horas" em data e hora.
    """
    return servico.data_hora_atual()


@mcp.tool(
    annotations=ToolAnnotations(
        title="Criar compromisso", read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
    )
)
def criar_compromisso(
    titulo: Annotated[str, Field(description="Título curto, por exemplo 'Microsoft Rewards' ou 'Dentista'.")],
    data_hora: Annotated[
        str,
        Field(
            description=(
                "Quando, em ISO 8601 no fuso local, com data E hora: '2026-12-11T13:00:00-03:00'. "
                "Se o usuário não disse o dia ou o horário, pergunte antes; não invente."
            )
        ),
    ],
    descricao: Annotated[
        str,
        Field(description="Detalhes opcionais. Um link (https://...) vira o botão 'Abrir link' no aviso do app."),
    ] = "",
    antecedencia_min: Annotated[
        int,
        Field(description="Quantos minutos antes avisar: 0 = na hora, 60 = uma hora antes, 1440 = um dia antes.", ge=0, le=10080),
    ] = 0,
    repeticao: Annotated[
        Repeticao,
        Field(description="Se repete: nenhuma, diaria, dias_uteis (segunda a sexta), semanal, mensal ou anual."),
    ] = "nenhuma",
) -> dict[str, Any]:
    """Cria um compromisso ou lembrete; o app FrogAgenda avisa na hora (ou antes, pela antecedência).

    Recusa duplicatas (mesmo título no mesmo horário). Devolve 'avisos' quando há conflito de horário
    (outro compromisso a até 30 minutos) ou quando a data foi ajustada: conte isso ao usuário.
    """
    return _executar("criar_compromisso", servico.criar, titulo, data_hora, descricao, antecedencia_min, repeticao)


@mcp.tool(annotations=ToolAnnotations(title="Listar compromissos", read_only_hint=True, open_world_hint=False))
def listar_compromissos(
    inicio: Annotated[
        str | None,
        Field(description="Início do período em ISO 8601. Só a data ('2026-12-11') vale desde 00:00. Vazio = sem limite."),
    ] = None,
    fim: Annotated[
        str | None,
        Field(
            description=(
                "Fim do período em ISO 8601. Só a data vale até 23:59. Com fim, um compromisso que se repete "
                "aparece uma vez para cada ocorrência no período."
            )
        ),
    ] = None,
    status: Annotated[
        StatusFiltro,
        Field(description="pendente (inclui os atrasados), atrasado, concluido ou todos."),
    ] = "pendente",
) -> dict[str, Any]:
    """Lista compromissos com id, data_hora, 'quando' por extenso, status, repetição, aviso e link.

    Sem período, mostra cada compromisso uma vez (a ocorrência atual ou a próxima).
    Use os ids devolvidos para editar, concluir ou excluir.
    """
    return _executar("listar_compromissos", servico.listar, inicio, fim, status)


class CamposEdicao(BaseModel):
    """Só os campos que vão mudar; os outros ficam como estão."""

    model_config = ConfigDict(extra="forbid")

    titulo: str | None = Field(default=None, description="Novo título.")
    data_hora: str | None = Field(
        default=None, description="Nova data e hora em ISO 8601 no fuso local, com data E hora."
    )
    descricao: str | None = Field(default=None, description="Nova descrição; '' apaga a descrição.")
    antecedencia_min: int | None = Field(
        default=None, ge=0, le=10080, description="Novos minutos de antecedência do aviso (0 = na hora)."
    )
    repeticao: Repeticao | None = Field(default=None, description="Nova repetição.")


@mcp.tool(
    annotations=ToolAnnotations(
        title="Editar compromisso", read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )
)
def editar_compromisso(
    id: Annotated[str, Field(description="Id do compromisso (veja listar_compromissos).")],
    campos: Annotated[
        CamposEdicao,
        Field(description='Só o que muda, por exemplo {"data_hora": "2026-12-12T09:00:00-03:00"}.'),
    ],
) -> dict[str, Any]:
    """Altera título, data e hora, descrição, antecedência ou repetição de um compromisso.

    Num compromisso que se repete, a mudança vale para a série inteira. Recusa a mudança se ela criar
    uma duplicata e devolve 'avisos' sobre conflito de horário.
    """
    return _executar("editar_compromisso", servico.editar, id, campos.model_dump(exclude_none=True))


@mcp.tool(
    annotations=ToolAnnotations(
        title="Concluir compromisso", read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
    )
)
def concluir_compromisso(
    id: Annotated[str, Field(description="Id do compromisso (veja listar_compromissos).")],
) -> dict[str, Any]:
    """Marca um compromisso como feito.

    Num compromisso que se repete, marca a ocorrência atual como feita e passa para a próxima
    (a resposta diz quando é a próxima vez).
    """
    return _executar("concluir_compromisso", servico.concluir, id)


@mcp.tool(
    annotations=ToolAnnotations(
        title="Excluir compromisso", read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False
    )
)
def excluir_compromisso(
    id: Annotated[str, Field(description="Id do compromisso a apagar (veja listar_compromissos).")],
) -> dict[str, Any]:
    """Apaga um compromisso de vez; num compromisso que se repete, apaga a série inteira. Não dá para desfazer.

    ANTES de chamar, mostre ao usuário qual compromisso será apagado (título e quando) e espere ele
    confirmar. Se ele só quer marcar como feito, use concluir_compromisso.
    """
    return _executar("excluir_compromisso", servico.excluir, id)


def main() -> None:
    log.info("FrogAgenda MCP %s iniciando; arquivo %s", __version__, armazenamento.caminho_padrao())
    mcp.run()


if __name__ == "__main__":
    main()
