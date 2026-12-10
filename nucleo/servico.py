"""Regras dos compromissos do FrogAgenda.

O app (interface/) e o servidor MCP (mcp_server.py) só mexem nos compromissos
por estas funções, então os dois validam, evitam duplicatas, avisam conflitos
de horário e gravam do mesmo jeito. Toda alteração passa por
armazenamento.transacao, que trava o arquivo enquanto lê, altera e grava.

Um compromisso que se repete guarda só a ocorrência atual em `data_hora`.
Concluir avança para a próxima; se o PC ficar desligado, a ocorrência pula
para a mais recente quando chega a hora de avisar a seguinte.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

from . import armazenamento, recorrencia
from . import validacao as v
from .erros import ErroDuplicata, ErroNaoEncontrado, ErroValidacao

JANELA_CONFLITO_MIN = 30
HORIZONTE_CONFLITO_DIAS = 60
TOLERANCIA_PASSADO_MIN = 5
LIMITE_LISTAGEM = 200
CAMPOS_EDITAVEIS = ("titulo", "data_hora", "descricao", "antecedencia_min", "repeticao")


# --- auxiliares -----------------------------------------------------------------


def _dt(c: dict[str, Any], campo: str = "data_hora") -> datetime | None:
    valor = c.get(campo)
    return datetime.fromisoformat(valor) if valor else None


def _ancora(c: dict[str, Any]) -> int:
    inicio = _dt(c, "serie_inicio") or _dt(c)
    return v.para_local(inicio).day


def _momento_aviso(c: dict[str, Any], ocorrencia: datetime) -> datetime:
    return ocorrencia - timedelta(minutes=int(c.get("antecedencia_min") or 0))


def _ocorrencias(
    c: dict[str, Any], de: datetime | None, ate: datetime | None, limite: int = 500
) -> Iterator[datetime]:
    if c.get("status") == "concluido" or c.get("repeticao", "nenhuma") == "nenhuma":
        quando = _dt(c)
        if (de is None or quando >= de) and (ate is None or quando <= ate):
            yield quando
        return
    yield from recorrencia.ocorrencias(_dt(c), c["repeticao"], _ancora(c), de, ate, limite)


def _novo_id(dados: dict[str, Any]) -> str:
    existentes = {c["id"] for c in dados["compromissos"]}
    while True:
        ident = secrets.token_hex(4)
        if ident not in existentes:
            return ident


def _achar(dados: dict[str, Any], ident) -> dict[str, Any]:
    ident = str(ident or "").strip().lower()
    if not ident:
        raise ErroValidacao("Informe o id do compromisso (listar_compromissos mostra os ids).")
    for c in dados["compromissos"]:
        if c["id"] == ident:
            return c
    raise ErroNaoEncontrado(
        f"Não achei nenhum compromisso com o id '{ident}'. "
        "Liste os compromissos de novo para ver os ids atuais."
    )


def rolar_recorrentes(dados: dict[str, Any], agora: datetime) -> bool:
    """Avança séries cuja próxima ocorrência já chegou à hora de avisar.

    Assim, uma ocorrência que passou sem ser concluída (PC desligado, por
    exemplo) dá lugar à atual, em vez de acumular avisos atrasados.
    """
    mudou = False
    for c in dados["compromissos"]:
        if c.get("status") != "pendente" or c.get("repeticao", "nenhuma") == "nenhuma":
            continue
        atual = _dt(c)
        ancora = _ancora(c)
        passos = 0
        while passos < recorrencia.LIMITE_PASSOS:
            seguinte = recorrencia.proxima(atual, c["repeticao"], ancora)
            if _momento_aviso(c, seguinte) > agora:
                break
            atual = seguinte
            passos += 1
        if passos:
            c["data_hora"] = v.iso(atual)
            c["adiado_ate"] = None
            mudou = True
    return mudou


def publico(
    c: dict[str, Any], agora: datetime | None = None, ocorrencia: datetime | None = None
) -> dict[str, Any]:
    """Visão de um compromisso para quem lê: status calculado e textos prontos."""
    agora = agora or v.agora()
    quando = ocorrencia or _dt(c)
    if c.get("status") == "concluido":
        status = "concluido"
    elif quando < agora:
        status = "atrasado"
    else:
        status = "pendente"
    repeticao = c.get("repeticao", "nenhuma")
    antecedencia = int(c.get("antecedencia_min") or 0)
    saida: dict[str, Any] = {
        "id": c["id"],
        "titulo": c["titulo"],
        "data_hora": v.iso(quando),
        "quando": v.formatar_quando(quando, agora),
        "status": status,
        "descricao": c.get("descricao", ""),
        "antecedencia_min": antecedencia,
        "aviso": v.formatar_antecedencia(antecedencia),
        "repeticao": repeticao,
        "repeticao_texto": v.ROTULO_REPETICAO[repeticao],
        "recorrente": repeticao != "nenhuma",
    }
    link = v.extrair_link(saida["descricao"])
    if link:
        saida["link"] = link
    if c.get("concluido_em"):
        saida["concluido_em"] = c["concluido_em"]
    if c.get("ultima_conclusao"):
        saida["ultima_conclusao"] = c["ultima_conclusao"]
    return saida


def _primeira_ocorrencia(
    quando: datetime, repeticao: str, agora: datetime
) -> tuple[datetime, list[str]]:
    avisos: list[str] = []
    if repeticao == "dias_uteis" and quando.weekday() >= 5:
        ajustado = recorrencia.ajustar_dia_util(quando)
        avisos.append(
            "A repetição é em dias úteis, então a primeira vez ficou para "
            f"{v.formatar_quando(ajustado, agora)}."
        )
        quando = ajustado
    if quando < agora - timedelta(minutes=TOLERANCIA_PASSADO_MIN):
        if repeticao == "nenhuma":
            raise ErroValidacao(
                f"Esse horário já passou ({v.formatar_data_hora(quando)}). Confirme a data e a "
                "hora com o usuário; se for no ano que vem, informe o ano."
            )
        original = quando
        ancora = quando.day
        while quando < agora:
            quando = recorrencia.proxima(quando, repeticao, ancora)
        avisos.append(
            f"O horário de {v.formatar_quando(original, agora)} já passou; "
            f"a primeira vez ficou para {v.formatar_quando(quando, agora)}."
        )
    return quando, avisos


def _primeiras(quando: datetime, repeticao: str, ancora: int, quantas: int) -> list[datetime]:
    if repeticao == "nenhuma":
        return [quando]
    return list(recorrencia.ocorrencias(quando, repeticao, ancora, None, None, limite=quantas))


def _checar_duplicata(
    dados: dict[str, Any],
    titulo: str,
    quando: datetime,
    repeticao: str,
    ancora: int,
    ignorar_id: str | None,
    agora: datetime,
) -> None:
    chave = v.chave_titulo(titulo)
    novas = _primeiras(quando, repeticao, ancora, 10)
    for outro in dados["compromissos"]:
        if outro["id"] == ignorar_id or outro.get("status") != "pendente":
            continue
        if v.chave_titulo(outro["titulo"]) != chave:
            continue
        for ocorrencia in novas:
            if any(True for _ in _ocorrencias(outro, ocorrencia, ocorrencia, limite=1)):
                raise ErroDuplicata(
                    f"Já existe “{outro['titulo']}” {v.formatar_quando(ocorrencia, agora)} "
                    f"(id {outro['id']}). Para não duplicar, não salvei."
                )


def _conflitos(
    dados: dict[str, Any], quando: datetime, repeticao: str, ancora: int, ignorar_id: str | None
) -> list[dict[str, Any]]:
    """Outros compromissos pendentes a até 30 min de alguma ocorrência deste."""
    if repeticao == "nenhuma":
        novas = [quando]
    else:
        novas = list(
            recorrencia.ocorrencias(
                quando, repeticao, ancora, None, quando + timedelta(days=HORIZONTE_CONFLITO_DIAS), limite=100
            )
        )
    janela = timedelta(minutes=JANELA_CONFLITO_MIN)
    inicio, fim = novas[0] - janela, novas[-1] + janela
    achados = []
    for outro in dados["compromissos"]:
        if outro["id"] == ignorar_id or outro.get("status") != "pendente":
            continue
        existentes = list(_ocorrencias(outro, inicio, fim, limite=2000))
        if not existentes:
            continue
        melhor: tuple[float, datetime] | None = None
        for nova in novas:
            for existente in existentes:
                diferenca = abs((existente - nova).total_seconds()) / 60
                if diferenca <= JANELA_CONFLITO_MIN and (melhor is None or diferenca < melhor[0]):
                    melhor = (diferenca, existente)
            if melhor is not None:
                break
        if melhor is not None:
            achados.append(
                {
                    "id": outro["id"],
                    "titulo": outro["titulo"],
                    "data_hora": v.iso(melhor[1]),
                    "diferenca_min": int(round(melhor[0])),
                }
            )
    return achados


def _texto_conflito(conflito: dict[str, Any], agora: datetime) -> str:
    quando = v.formatar_quando(datetime.fromisoformat(conflito["data_hora"]), agora)
    diferenca = conflito["diferenca_min"]
    distancia = "no mesmo horário" if diferenca == 0 else f"{diferenca} min de diferença"
    return f"Conflito de horário: “{conflito['titulo']}” é {quando} ({distancia})."


def _descrever(pub: dict[str, Any]) -> str:
    texto = f"“{pub['titulo']}”, {pub['quando']}"
    if pub["recorrente"]:
        texto += f", {pub['repeticao_texto']}"
    if pub["antecedencia_min"]:
        texto += f", aviso {pub['aviso']}"
    return texto


# --- operações --------------------------------------------------------------------


def data_hora_atual(agora: datetime | None = None) -> dict[str, Any]:
    agora = agora or v.agora()
    deslocamento = agora.strftime("%z")
    fuso = f"UTC{deslocamento[:3]}:{deslocamento[3:]}"
    dia_semana = v.DIAS_SEMANA[agora.weekday()]
    return {
        "agora": v.iso(agora),
        "data": agora.date().isoformat(),
        "hora": agora.strftime("%H:%M"),
        "dia_semana": dia_semana,
        "fuso": fuso,
        "texto": f"{dia_semana}, {agora:%d/%m/%Y}, {agora:%H:%M} ({fuso})",
    }


def criar(
    titulo,
    data_hora,
    descricao="",
    antecedencia_min=0,
    repeticao="nenhuma",
    *,
    caminho: str | Path | None = None,
    agora: datetime | None = None,
) -> dict[str, Any]:
    agora = agora or v.agora()
    titulo = v.validar_titulo(titulo)
    pedido = v.interpretar_data_hora(data_hora)
    descricao = v.validar_descricao(descricao)
    antecedencia = v.validar_antecedencia(antecedencia_min)
    repeticao = v.validar_repeticao(repeticao)
    quando, avisos = _primeira_ocorrencia(pedido, repeticao, agora)
    ancora = pedido.day
    with armazenamento.transacao(caminho) as dados:
        rolar_recorrentes(dados, agora)
        _checar_duplicata(dados, titulo, quando, repeticao, ancora, None, agora)
        conflitos = _conflitos(dados, quando, repeticao, ancora, None)
        carimbo = v.iso(agora)
        c = {
            "id": _novo_id(dados),
            "titulo": titulo,
            "data_hora": v.iso(quando),
            "descricao": descricao,
            "antecedencia_min": antecedencia,
            "repeticao": repeticao,
            "status": "pendente",
            "serie_inicio": v.iso(pedido),
            "criado_em": carimbo,
            "atualizado_em": carimbo,
            "concluido_em": None,
            "ultima_conclusao": None,
            "aviso_enviado_para": None,
            "adiado_ate": None,
        }
        dados["compromissos"].append(c)
    pub = publico(c, agora)
    avisos += [_texto_conflito(x, agora) for x in conflitos]
    return {
        "ok": True,
        "mensagem": f"Criei {_descrever(pub)}.",
        "compromisso": pub,
        "avisos": avisos,
        "conflitos": conflitos,
    }


def listar(
    inicio=None,
    fim=None,
    status="pendente",
    *,
    caminho: str | Path | None = None,
    agora: datetime | None = None,
    limite: int = LIMITE_LISTAGEM,
) -> dict[str, Any]:
    """Compromissos do período, em ordem de horário.

    Com `fim`, os que se repetem aparecem uma vez por ocorrência no período;
    sem `fim`, cada um aparece uma vez, na ocorrência atual. `limite` corta a
    lista (o servidor MCP usa o padrão; o calendário do app pede mais).
    """
    agora = agora or v.agora()
    filtro = v.validar_status_filtro(status)
    de = v.interpretar_limite(inicio, fim=False, campo="inicio")
    ate = v.interpretar_limite(fim, fim=True, campo="fim")
    if de and ate and de > ate:
        raise ErroValidacao("O início do período vem depois do fim. Confira as datas.")
    dados = armazenamento.ler(caminho)
    rolar_recorrentes(dados, agora)
    itens: list[tuple[datetime, dict[str, Any]]] = []
    for c in dados["compromissos"]:
        concluido = c.get("status") == "concluido"
        if filtro != "todos" and concluido != (filtro == "concluido"):
            continue
        if concluido or c.get("repeticao", "nenhuma") == "nenhuma" or ate is None:
            ocorrencias = list(_ocorrencias(c, de, ate, limite=1))
        else:
            ocorrencias = list(_ocorrencias(c, de, ate, limite=limite + 1))
        for ocorrencia in ocorrencias:
            item = publico(c, agora, ocorrencia)
            if filtro == "atrasado" and item["status"] != "atrasado":
                continue
            itens.append((ocorrencia, item))
    itens.sort(key=lambda par: (par[0], par[1]["titulo"].casefold()))
    truncado = len(itens) > limite
    lista = [item for _, item in itens[:limite]]
    return {
        "agora": v.iso(agora),
        "filtro": {
            "status": filtro,
            "inicio": v.iso(de) if de else None,
            "fim": v.iso(ate) if ate else None,
        },
        "total": len(lista),
        "truncado": truncado,
        "compromissos": lista,
    }


def editar(
    ident,
    campos,
    *,
    caminho: str | Path | None = None,
    agora: datetime | None = None,
) -> dict[str, Any]:
    agora = agora or v.agora()
    if not isinstance(campos, dict) or not campos:
        raise ErroValidacao("Diga o que mudar: " + ", ".join(CAMPOS_EDITAVEIS) + ".")
    desconhecidos = sorted(set(campos) - set(CAMPOS_EDITAVEIS))
    if desconhecidos:
        raise ErroValidacao(
            f"Não dá para editar {', '.join(desconhecidos)}. "
            f"Campos editáveis: {', '.join(CAMPOS_EDITAVEIS)}."
        )
    novos: dict[str, Any] = {}
    if "titulo" in campos:
        novos["titulo"] = v.validar_titulo(campos["titulo"])
    if "descricao" in campos:
        novos["descricao"] = v.validar_descricao(campos["descricao"])
    if "antecedencia_min" in campos:
        novos["antecedencia_min"] = v.validar_antecedencia(campos["antecedencia_min"])
    if "repeticao" in campos:
        novos["repeticao"] = v.validar_repeticao(campos["repeticao"])
    nova_data = v.interpretar_data_hora(campos["data_hora"]) if "data_hora" in campos else None

    avisos: list[str] = []
    conflitos: list[dict[str, Any]] = []
    with armazenamento.transacao(caminho) as dados:
        rolar_recorrentes(dados, agora)
        c = _achar(dados, ident)
        novo = {**c, **novos}
        muda_data = nova_data is not None and v.iso(nova_data) != c["data_hora"]
        muda_repeticao = novo["repeticao"] != c["repeticao"]
        if muda_data or muda_repeticao:
            base = nova_data or _dt(c)
            primeira, ajustes = _primeira_ocorrencia(base, novo["repeticao"], agora)
            avisos += ajustes
            novo["data_hora"] = v.iso(primeira)
            novo["serie_inicio"] = v.iso(base)
            if c["status"] == "concluido":
                novo["status"] = "pendente"
                novo["concluido_em"] = None
                avisos.append("Ele estava concluído e voltou a ficar pendente com a nova data.")
        if muda_data or muda_repeticao or novo["antecedencia_min"] != c.get("antecedencia_min"):
            novo["aviso_enviado_para"] = None
            novo["adiado_ate"] = None
        if novo == c:
            return {
                "ok": True,
                "mensagem": "Nada mudou: os valores já eram esses.",
                "compromisso": publico(c, agora),
                "avisos": [],
                "conflitos": [],
            }
        if novo["status"] == "pendente" and (muda_data or muda_repeticao or novo["titulo"] != c["titulo"]):
            _checar_duplicata(
                dados, novo["titulo"], _dt(novo), novo["repeticao"], _ancora(novo), c["id"], agora
            )
        if novo["status"] == "pendente" and (muda_data or muda_repeticao):
            conflitos = _conflitos(dados, _dt(novo), novo["repeticao"], _ancora(novo), c["id"])
        novo["atualizado_em"] = v.iso(agora)
        c.clear()
        c.update(novo)
        pub = publico(c, agora)
    avisos += [_texto_conflito(x, agora) for x in conflitos]
    return {
        "ok": True,
        "mensagem": f"Atualizei: {_descrever(pub)}.",
        "compromisso": pub,
        "avisos": avisos,
        "conflitos": conflitos,
    }


def concluir(
    ident, *, caminho: str | Path | None = None, agora: datetime | None = None
) -> dict[str, Any]:
    agora = agora or v.agora()
    with armazenamento.transacao(caminho) as dados:
        rolar_recorrentes(dados, agora)
        c = _achar(dados, ident)
        if c["status"] == "concluido":
            return {
                "ok": True,
                "mensagem": f"“{c['titulo']}” já estava concluído.",
                "compromisso": publico(c, agora),
            }
        ocorrencia = _dt(c)
        if c["repeticao"] == "nenhuma":
            c["status"] = "concluido"
            c["concluido_em"] = v.iso(agora)
            mensagem = f"Pronto! “{c['titulo']}” foi concluído."
        else:
            seguinte = recorrencia.proxima(ocorrencia, c["repeticao"], _ancora(c))
            c["ultima_conclusao"] = {"ocorrencia": c["data_hora"], "em": v.iso(agora)}
            c["data_hora"] = v.iso(seguinte)
            mensagem = (
                f"Pronto! “{c['titulo']}” de {v.formatar_quando(ocorrencia, agora)} foi feito. "
                f"Próxima vez: {v.formatar_quando(seguinte, agora)}."
            )
        c["aviso_enviado_para"] = None
        c["adiado_ate"] = None
        c["atualizado_em"] = v.iso(agora)
        pub = publico(c, agora)
    return {"ok": True, "mensagem": mensagem, "compromisso": pub}


def excluir(
    ident, *, caminho: str | Path | None = None, agora: datetime | None = None
) -> dict[str, Any]:
    agora = agora or v.agora()
    with armazenamento.transacao(caminho) as dados:
        c = _achar(dados, ident)
        dados["compromissos"].remove(c)
    pub = publico(c, agora)
    serie = " (com todas as repetições)" if pub["recorrente"] else ""
    return {"ok": True, "mensagem": f"Excluí “{pub['titulo']}”{serie}.", "excluido": pub}


def adiar(
    ident, minutos: int = 10, *, caminho: str | Path | None = None, agora: datetime | None = None
) -> dict[str, Any]:
    """Usado pelo botão “Adiar” do aviso no app: avisa de novo daqui a alguns minutos."""
    agora = agora or v.agora()
    with armazenamento.transacao(caminho) as dados:
        c = _achar(dados, ident)
        c["aviso_enviado_para"] = c["data_hora"]
        c["adiado_ate"] = v.iso(agora + timedelta(minutes=minutos))
        pub = publico(c, agora)
    return {"ok": True, "mensagem": f"Combinado: aviso de novo daqui a {minutos} min.", "compromisso": pub}


def verificar_avisos(
    *, caminho: str | Path | None = None, agora: datetime | None = None
) -> list[dict[str, Any]]:
    """Compromissos que precisam de aviso agora; já os marca como avisados.

    Só o app chama isto (o servidor MCP nunca mostra avisos).
    """
    agora = agora or v.agora()
    devidos = []
    with armazenamento.transacao(caminho) as dados:
        rolar_recorrentes(dados, agora)
        for c in dados["compromissos"]:
            if c.get("status") != "pendente":
                continue
            adiado = _dt(c, "adiado_ate")
            primeira_vez = c.get("aviso_enviado_para") != c["data_hora"] and agora >= _momento_aviso(c, _dt(c))
            de_novo = adiado is not None and agora >= adiado
            if primeira_vez or de_novo:
                c["aviso_enviado_para"] = c["data_hora"]
                c["adiado_ate"] = None
                devidos.append(publico(c, agora))
    return devidos
