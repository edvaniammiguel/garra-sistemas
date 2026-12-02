# Bateria — ACESSO › PERÍODO ESPECIAL: "Liberar fora do expediente" ou "Afastado" (02/12/2026)
# Afastado (férias, atestado, licença): no período o trabalho fecha o dia inteiro, em qualquer aparelho, mesmo com as
# duas chaves desligadas; ficam o Mural e o que é da pessoa; vence sozinho; Master nunca é bloqueado.
import datetime as dt
from bat_base import teste, chamar, sql, sql1, status, igual, usuario, TAG

EST = {}
PARTE_QUALQUER = "/operacional/api/minhas-partes/00000000-0000-0000-0000-000000000000"   # rota de trabalho do operador


def _hoje():
    return sql1("select (now() at time zone 'America/Sao_Paulo')::date as d")["d"]


def _ficha(papel):
    return status(chamar("admin", "GET", f"/acesso/usuario/{usuario(papel)['id']}"), 200, "ficha de acesso")["pessoa"]


def _put(papel, corpo, esperado=200, rotulo="gravar período"):
    return status(chamar("admin", "PUT", f"/acesso/usuario/{usuario(papel)['id']}", corpo), esperado, rotulo)


def _modo(papel):
    return status(chamar(papel, "GET", "/acesso/meu-modo"), 200, "meu modo")


def _guardar():
    if "orig" not in EST:
        EST["orig"] = sql1("select so_empresa, so_horario, liberado_de, liberado_ate, periodo_tipo from public.acesso_pessoa where usuario_id=$1::uuid", usuario("op1")["id"]) or False


def _restaurar():
    o = EST.get("orig")
    uid = usuario("op1")["id"]
    if o:
        sql("update public.acesso_pessoa set so_empresa=$2, so_horario=$3, liberado_de=$4, liberado_ate=$5, periodo_tipo=$6 where usuario_id=$1::uuid",
            uid, o["so_empresa"], o["so_horario"], o["liberado_de"], o["liberado_ate"], o["periodo_tipo"])
    else:
        sql("delete from public.acesso_pessoa where usuario_id=$1::uuid", uid)
    chamar("admin", "PUT", f"/acesso/usuario/{uid}", {"so_empresa": bool(o and o["so_empresa"])})   # limpa o cache do servidor
    sql("delete from public.mural_perguntas where titulo like 'BAT afast%'")


@teste("Acesso", "afastado: no período o trabalho fecha em qualquer aparelho, mesmo com as chaves desligadas; ficam o Mural e o Histórico")
def afastado_fecha_o_trabalho():
    _guardar()
    hoje = _hoje()
    try:
        _put("op1", {"so_empresa": False, "so_horario": False, "liberado_de": "", "liberado_ate": ""}, rotulo="zerar a ficha")
        igual(_modo("op1")["modo"], "trabalho", "sem chave e sem período: trabalho")
        status(chamar("op1", "PATCH", PARTE_QUALQUER, {"observacao": "x"}), 404, "rota de trabalho aberta (registro inexistente)")
        _put("op1", {"periodo_tipo": "ferias"}, 400, "tipo de período inválido")
        _put("op1", {"liberado_de": hoje.isoformat(), "liberado_ate": (hoje + dt.timedelta(days=10)).isoformat(), "periodo_tipo": "afastado"})
        f = _ficha("op1")
        igual((f["periodo_tipo"], f["liberado_ate"]), ("afastado", (hoje + dt.timedelta(days=10)).isoformat()), "ficha mostra o afastamento")
        m = _modo("op1")
        igual((m["modo"], m["motivo"], m["titulo"]), ("pessoal", "afastado", "Bom descanso!"), "modo pessoal, tom de descanso")
        assert (hoje + dt.timedelta(days=10)).strftime("%d/%m") in m["aviso"], f"o aviso diz até quando: {m['aviso']}"
        assert "afastad" not in (m["titulo"] + m["aviso"]).lower(), f"a palavra 'afastado' não aparece para a pessoa: {m['aviso']}"
        r = chamar("op1", "PATCH", PARTE_QUALQUER, {"observacao": "x"})
        status(r, 403, "rota de trabalho fechada para o afastado")
        assert "Bom descanso" in str(r[1]) and "afastad" not in str(r[1]).lower(), f"recusa no tom de descanso, sem a palavra 'afastado': {r[1]}"
        perms = status(chamar("op1", "POST", "/auth/renovar", {}), 200, "renovar sessão")
        igual(perms["modo_acesso"]["modo"], "pessoal", "sessão renovada em modo pessoal")
        assert not perms["permsDB"].get("operacional_mobile"), "módulo de trabalho sai das permissões da sessão"
        status(chamar("op1", "GET", "/api/mural"), 200, "Mural continua aberto")
        usuarios = status(chamar("admin", "GET", "/acesso/usuarios"), 200, "lista de pessoas")
        igual(next(u for u in usuarios if u["id"] == usuario("op1")["id"])["periodo_tipo"], "afastado", "etiqueta na lista de pessoas")
    finally:
        _restaurar()


@teste("Acesso", "o mesmo período como 'Liberar fora do expediente' não bloqueia; afastamento vence sozinho; Master não pode ser afastado")
def liberado_e_vencimento():
    _guardar()
    hoje = _hoje()
    uid = usuario("op1")["id"]
    try:
        _put("op1", {"so_empresa": False, "so_horario": False, "liberado_de": hoje.isoformat(), "liberado_ate": hoje.isoformat(), "periodo_tipo": "afastado"})
        igual(_modo("op1")["modo"], "pessoal", "afastado hoje")
        _put("op1", {"periodo_tipo": "liberado"}, rotulo="trocar o tipo com o período marcado")
        igual((_ficha("op1")["periodo_tipo"], _modo("op1")["modo"]), ("liberado", "trabalho"), "mesmo período, tipo liberado: trabalho aberto")
        _put("op1", {"periodo_tipo": "afastado"})
        sql("update public.acesso_pessoa set liberado_de = $2, liberado_ate = $2 where usuario_id=$1::uuid", uid, hoje - dt.timedelta(days=1))
        _put("op1", {"so_horario": False}, rotulo="limpar o cache do servidor")
        igual(_modo("op1")["modo"], "trabalho", "afastamento que terminou ontem não bloqueia mais")
        igual(_ficha("op1")["liberado_ate"], None, "período vencido some da ficha")
        _put("op1", {"liberado_de": (hoje + dt.timedelta(days=3)).isoformat(), "liberado_ate": (hoje + dt.timedelta(days=5)).isoformat(), "periodo_tipo": "afastado"})
        igual(_modo("op1")["modo"], "trabalho", "afastamento que ainda não começou não bloqueia")
        r = chamar("admin", "PUT", f"/acesso/usuario/{usuario('admin')['id']}", {"periodo_tipo": "afastado"})
        status(r, 400, "Master não pode ser marcado como afastado")
    finally:
        _restaurar()


@teste("Acesso", "pergunta do Mural: para quem está afastado não vira popup de entrada, mas continua na lista do Mural")
def pergunta_sem_popup():
    _guardar()
    hoje = _hoje()
    try:
        pid = status(chamar("admin", "POST", "/api/mural-perguntas", {"titulo": f"BAT afast {TAG}", "prazo": (hoje + dt.timedelta(days=2)).isoformat()}), 200, "criar pergunta")["id"]
        tem = lambda rota: any(p["id"] == pid for p in status(chamar("op1", "GET", rota), 200, rota))
        _put("op1", {"so_empresa": False, "so_horario": False, "liberado_de": "", "liberado_ate": ""})
        assert tem("/api/mural-perguntas/minhas?entrada=1"), "sem afastamento a pergunta aparece na entrada"
        _put("op1", {"liberado_de": hoje.isoformat(), "liberado_ate": hoje.isoformat(), "periodo_tipo": "afastado"})
        assert not tem("/api/mural-perguntas/minhas?entrada=1"), "afastado: sem popup de entrada"
        assert tem("/api/mural-perguntas/minhas"), "afastado: a pergunta continua na lista do Mural"
        status(chamar("op1", "POST", f"/api/mural-perguntas/{pid}/responder", {"resposta": "sim"}), 200, "afastado consegue responder pelo Mural")
    finally:
        _restaurar()
