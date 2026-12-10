"""Validação e formatação dos campos de um compromisso.

O app e o servidor MCP usam estas mesmas funções, então um dado aceito por um
é aceito pelo outro. Datas e horas ficam sempre no fuso local do Windows, em
ISO 8601 (por exemplo 2026-12-11T13:00:00-03:00), com precisão de minuto.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, time

from .erros import ErroValidacao

TITULO_MAX = 120
DESCRICAO_MAX = 2000
ANTECEDENCIA_MAX = 7 * 24 * 60  # 7 dias, em minutos

REPETICOES = ("nenhuma", "diaria", "dias_uteis", "semanal", "mensal", "anual")
STATUS_FILTRO = ("pendente", "atrasado", "concluido", "todos")

ROTULO_REPETICAO = {
    "nenhuma": "não repete",
    "diaria": "todo dia",
    "dias_uteis": "dias úteis (seg a sex)",
    "semanal": "toda semana",
    "mensal": "todo mês",
    "anual": "todo ano",
}

DIAS_SEMANA = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)
DIAS_CURTOS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")

_SINONIMOS_REPETICAO = {
    "": "nenhuma",
    "nenhuma": "nenhuma",
    "nenhum": "nenhuma",
    "nao": "nenhuma",
    "nao repete": "nenhuma",
    "unica": "nenhuma",
    "uma vez": "nenhuma",
    "diaria": "diaria",
    "diario": "diaria",
    "todo dia": "diaria",
    "todos os dias": "diaria",
    "dias uteis": "dias_uteis",
    "dia util": "dias_uteis",
    "seg a sex": "dias_uteis",
    "seg sex": "dias_uteis",
    "segunda a sexta": "dias_uteis",
    "semanal": "semanal",
    "toda semana": "semanal",
    "semanalmente": "semanal",
    "mensal": "mensal",
    "todo mes": "mensal",
    "mensalmente": "mensal",
    "anual": "anual",
    "todo ano": "anual",
    "anualmente": "anual",
}

_SINONIMOS_STATUS = {
    "pendente": "pendente",
    "pendentes": "pendente",
    "aberto": "pendente",
    "abertos": "pendente",
    "atrasado": "atrasado",
    "atrasados": "atrasado",
    "atrasada": "atrasado",
    "atrasadas": "atrasado",
    "concluido": "concluido",
    "concluidos": "concluido",
    "concluida": "concluido",
    "concluidas": "concluido",
    "feito": "concluido",
    "feitos": "concluido",
    "todos": "todos",
    "todas": "todos",
    "tudo": "todos",
}

_SO_DATA = re.compile(r"\d{4}-\d{2}-\d{2}")
_SO_HORA = re.compile(r"T?\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?", re.IGNORECASE)
_LINK = re.compile(r"https?://[^\s<>\"'(){}\[\]]+", re.IGNORECASE)
_DATA_BR = re.compile(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}|\d{2}))?")
_HORA_BR = re.compile(r"(\d{1,2})(?::(\d{2}))?")
_INTEIRO = re.compile(r"\d+", re.ASCII)


def sem_acentos(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(ch for ch in decomposto if not unicodedata.combining(ch))


def _chave_opcao(valor) -> str:
    texto = sem_acentos(str(valor or "")).casefold().replace("_", " ").replace("-", " ")
    return " ".join(texto.split())


def chave_titulo(titulo: str) -> str:
    """Forma comparável de um título: sem acentos, sem caixa e sem espaços extras."""
    return " ".join(sem_acentos(str(titulo or "")).casefold().split())


# --- data e hora -------------------------------------------------------------


def agora() -> datetime:
    """Data e hora atuais no fuso local do Windows, sem frações de segundo."""
    return datetime.now().astimezone().replace(microsecond=0)


def para_local(dt: datetime) -> datetime:
    """Converte para o fuso local (uma data sem fuso já é tratada como local)."""
    return dt.astimezone()


def iso(dt: datetime) -> str:
    return para_local(dt).isoformat(timespec="seconds")


def interpretar_data_hora(valor, campo: str = "data_hora") -> datetime:
    """ISO 8601 → datetime no fuso local, com precisão de minuto.

    Recusa data sem hora e hora sem data: quem chama deve perguntar ao usuário.
    """
    if isinstance(valor, datetime):
        dt = valor
    else:
        texto = valor.strip() if isinstance(valor, str) else ""
        if not texto:
            raise ErroValidacao(
                f"Falta a data e a hora ({campo}). Pergunte ao usuário quando é; não suponha."
            )
        if _SO_DATA.fullmatch(texto):
            raise ErroValidacao(
                f"Falta a hora em {campo} ('{texto}'). Pergunte ao usuário o horário; não invente um."
            )
        if _SO_HORA.fullmatch(texto):
            raise ErroValidacao(
                f"Falta a data em {campo} ('{texto}'). Pergunte ao usuário o dia; não suponha."
            )
        try:
            dt = datetime.fromisoformat(texto)
        except ValueError:
            raise ErroValidacao(
                f"Não entendi a data e hora '{texto}' em {campo}. "
                "Use ISO 8601, por exemplo 2026-12-11T13:00:00-03:00."
            ) from None
    return para_local(dt).replace(second=0, microsecond=0)


def interpretar_limite(valor, *, fim: bool, campo: str) -> datetime | None:
    """Início ou fim de um período de busca. Só a data vale pelo dia inteiro."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    if isinstance(valor, str) and _SO_DATA.fullmatch(valor.strip()):
        try:
            dia = date.fromisoformat(valor.strip())
        except ValueError:
            raise ErroValidacao(f"A data '{valor}' em {campo} não existe no calendário.") from None
        return datetime.combine(dia, time(23, 59, 59) if fim else time(0, 0)).astimezone()
    dt = interpretar_data_hora(valor, campo)
    return dt.replace(second=59) if fim else dt


def montar_data_hora_br(data_txt: str, hora_txt: str, hoje: date | None = None) -> datetime:
    """Junta os campos do formulário do app (dd/mm/aaaa e HH:MM) numa data e hora local."""
    hoje = hoje or date.today()
    data_txt = (data_txt or "").strip()
    hora_txt = (hora_txt or "").strip().lower().replace("h", ":").rstrip(":")
    if not data_txt:
        raise ErroValidacao("Preencha a data (dd/mm/aaaa).")
    if not hora_txt:
        raise ErroValidacao("Preencha a hora (HH:MM).")
    data = _DATA_BR.fullmatch(data_txt)
    if not data:
        raise ErroValidacao(f"Data inválida: '{data_txt}'. Use dd/mm/aaaa, por exemplo 11/12/2026.")
    hora = _HORA_BR.fullmatch(hora_txt)
    if not hora:
        raise ErroValidacao(f"Hora inválida: '{hora_txt}'. Use HH:MM, por exemplo 13:00.")
    ano_txt = data.group(3)
    if ano_txt is None:
        ano = hoje.year
    elif len(ano_txt) == 2:
        ano = 2000 + int(ano_txt)
    else:
        ano = int(ano_txt)
    try:
        return datetime(
            ano, int(data.group(2)), int(data.group(1)), int(hora.group(1)), int(hora.group(2) or 0)
        ).astimezone()
    except ValueError:
        raise ErroValidacao(f"Essa data ou hora não existe: {data_txt} {hora_txt}.") from None


# --- outros campos -------------------------------------------------------------


def validar_titulo(valor) -> str:
    texto = " ".join(str(valor or "").split())
    if not texto:
        raise ErroValidacao("O título não pode ficar vazio.")
    if len(texto) > TITULO_MAX:
        raise ErroValidacao(
            f"O título tem {len(texto)} caracteres; o máximo é {TITULO_MAX}. "
            "Coloque os detalhes na descrição."
        )
    return texto


def validar_descricao(valor) -> str:
    texto = str(valor or "").replace("\r\n", "\n").strip()
    if len(texto) > DESCRICAO_MAX:
        raise ErroValidacao(f"A descrição tem {len(texto)} caracteres; o máximo é {DESCRICAO_MAX}.")
    return texto


def validar_antecedencia(valor) -> int:
    mensagem = "A antecedência precisa ser um número inteiro de minutos (0 = na hora)."
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return 0
    if isinstance(valor, bool):
        raise ErroValidacao(mensagem)
    if isinstance(valor, str):
        if not _INTEIRO.fullmatch(valor.strip()):
            raise ErroValidacao(mensagem)
        valor = int(valor.strip())
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    if not isinstance(valor, int):
        raise ErroValidacao(mensagem)
    if not 0 <= valor <= ANTECEDENCIA_MAX:
        raise ErroValidacao(f"A antecedência vai de 0 a {ANTECEDENCIA_MAX} minutos (7 dias).")
    return valor


def validar_repeticao(valor) -> str:
    chave = _chave_opcao(valor)
    if chave in _SINONIMOS_REPETICAO:
        return _SINONIMOS_REPETICAO[chave]
    raise ErroValidacao(
        f"Repetição inválida: '{valor}'. Use uma destas: {', '.join(REPETICOES)}."
    )


def validar_status_filtro(valor) -> str:
    chave = _chave_opcao(valor) or "pendente"
    if chave in _SINONIMOS_STATUS:
        return _SINONIMOS_STATUS[chave]
    raise ErroValidacao(f"Status inválido: '{valor}'. Use um destes: {', '.join(STATUS_FILTRO)}.")


# --- textos para pessoas ---------------------------------------------------------


def formatar_quando(dt: datetime, referencia: datetime | None = None) -> str:
    """'hoje às 13:00', 'amanhã às 09:30', 'sexta-feira, 12/12 às 13:00'..."""
    dt = para_local(dt)
    ref = para_local(referencia) if referencia else agora()
    dias = (dt.date() - ref.date()).days
    hora = dt.strftime("%H:%M")
    if dias == 0:
        return f"hoje às {hora}"
    if dias == 1:
        return f"amanhã às {hora}"
    if dias == -1:
        return f"ontem às {hora}"
    if 1 < dias < 7:
        return f"{DIAS_SEMANA[dt.weekday()]}, {dt:%d/%m} às {hora}"
    if dt.year == ref.year:
        return f"{DIAS_CURTOS[dt.weekday()]}, {dt:%d/%m} às {hora}"
    return f"{dt:%d/%m/%Y} às {hora}"


def formatar_data_hora(dt: datetime) -> str:
    dt = para_local(dt)
    return f"{DIAS_CURTOS[dt.weekday()]}, {dt:%d/%m/%Y} às {dt:%H:%M}"


def formatar_antecedencia(minutos: int) -> str:
    if not minutos:
        return "na hora"
    if minutos % 1440 == 0:
        dias = minutos // 1440
        return f"{dias} dia{'s' if dias > 1 else ''} antes"
    if minutos % 60 == 0:
        return f"{minutos // 60} h antes"
    if minutos > 60:
        return f"{minutos // 60} h {minutos % 60} min antes"
    return f"{minutos} min antes"


def extrair_link(texto) -> str | None:
    achado = _LINK.search(str(texto or ""))
    return achado.group(0).rstrip(".,;:!?") if achado else None


def remover_links(texto) -> str:
    return " ".join(_LINK.sub("", str(texto or "")).split()).strip(" :-–—")
