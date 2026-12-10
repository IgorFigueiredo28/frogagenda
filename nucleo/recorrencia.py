"""Ocorrências de compromissos que se repetem, sempre na hora local do Windows.

As contas são feitas na "hora de parede" (13:00 continua 13:00 mesmo se o fuso
mudar por horário de verão) e o resultado volta com o deslocamento local.
"""

from __future__ import annotations

import calendar
from datetime import datetime, timedelta
from typing import Iterator

LIMITE_PASSOS = 100_000


def _parede(dt: datetime) -> datetime:
    return dt.astimezone().replace(tzinfo=None)


def _local(parede: datetime) -> datetime:
    return parede.astimezone()


def _somar_meses(dt: datetime, meses: int, dia_ancora: int) -> datetime:
    total = dt.month - 1 + meses
    ano, mes = dt.year + total // 12, total % 12 + 1
    dia = min(dia_ancora, calendar.monthrange(ano, mes)[1])
    return dt.replace(year=ano, month=mes, day=dia)


def proxima(dt: datetime, repeticao: str, dia_ancora: int | None = None) -> datetime | None:
    """Próxima ocorrência depois de dt (que já é uma ocorrência).

    dia_ancora guarda o dia do mês original: um compromisso mensal do dia 31
    cai em 28/02 (ou 29/02) e volta para 31/03.
    """
    if repeticao == "nenhuma":
        return None
    base = _parede(dt)
    if repeticao == "diaria":
        seguinte = base + timedelta(days=1)
    elif repeticao == "dias_uteis":
        seguinte = base + timedelta(days=1)
        while seguinte.weekday() >= 5:
            seguinte += timedelta(days=1)
    elif repeticao == "semanal":
        seguinte = base + timedelta(days=7)
    elif repeticao == "mensal":
        seguinte = _somar_meses(base, 1, dia_ancora or base.day)
    elif repeticao == "anual":
        seguinte = _somar_meses(base, 12, dia_ancora or base.day)
    else:
        raise ValueError(f"repetição desconhecida: {repeticao}")
    return _local(seguinte)


def ajustar_dia_util(dt: datetime) -> datetime:
    """Empurra um sábado ou domingo para a segunda-feira, mantendo a hora."""
    base = _parede(dt)
    while base.weekday() >= 5:
        base += timedelta(days=1)
    return _local(base)


def ocorrencias(
    inicio: datetime,
    repeticao: str,
    dia_ancora: int | None,
    de: datetime | None,
    ate: datetime | None,
    limite: int = 500,
) -> Iterator[datetime]:
    """Ocorrências a partir de `inicio` (inclusive) que caem em [de, ate]."""
    atual: datetime | None = inicio
    entregues = 0
    passos = 0
    while atual is not None:
        if ate is not None and atual > ate:
            return
        if de is None or atual >= de:
            yield atual
            entregues += 1
            if entregues >= limite:
                return
        if repeticao == "nenhuma":
            return
        atual = proxima(atual, repeticao, dia_ancora)
        passos += 1
        if passos > LIMITE_PASSOS:
            return
