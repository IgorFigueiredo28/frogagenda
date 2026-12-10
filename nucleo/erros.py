"""Erros do FrogAgenda.

As mensagens são em português e explicam o que fazer, então podem ir direto
para o usuário (no app) ou para o modelo (no servidor MCP).
"""


class ErroFrogAgenda(Exception):
    """Base de todos os erros esperados do FrogAgenda."""


class ErroValidacao(ErroFrogAgenda, ValueError):
    """Dado inválido ou faltando, como uma data sem hora."""


class ErroDuplicata(ErroValidacao):
    """Já existe um compromisso igual (mesmo título no mesmo horário)."""


class ErroNaoEncontrado(ErroFrogAgenda, LookupError):
    """Nenhum compromisso com o id informado."""


class ErroArmazenamento(ErroFrogAgenda):
    """Arquivo ocupado por muito tempo, corrompido ou sem permissão."""
