# Bateria — RH › DESLIGAR DA EMPRESA (02/12/2026): situação + login + sessão cortada, e as travas.
# Usuário e ficha fictícios ("batdeslig"), criados e apagados aqui.
import datetime as dt
import bat_base as B
from bat_base import teste, chamar, sql, sql1, status, igual, usuario, TAG

EST = {}
LOGIN, LOGIN_M = "batdeslig", "batdesligm"
NOME = "BAT Desligado " + TAG


def _limpar():
    for lg in (LOGIN, LOGIN_M):
        u = sql1("select id::text as id from public.usuarios_garra where login=$1", lg)
        if u:
            for t in ("public.acesso_dispositivos", "public.push_assinaturas", "public.permissoes_colaborador"):
                sql(f"delete from {t} where usuario_id=$1::uuid", u["id"])
            sql("delete from operacional.ordens_servico where numero like 'BATDESL-%'")
            sql("delete from rh.colaboradores where usuario_id=$1::uuid", u["id"])
            sql("delete from public.usuarios_garra where id=$1::uuid", u["id"])
    sql("delete from rh.colaboradores where nome like 'BAT Desligado%'")
    sql("delete from public.permissoes_colaborador where modulo='rh' and usuario_id=$1::uuid", usuario("op2")["id"])
    for p in ("desl", "deslm"):
        B._usuarios.pop(p, None)


def _criar(login, perfil, nome):
    uid = sql1("insert into public.usuarios_garra (login, nome, perfil, ativo) values ($1, $2, $3, true) returning id::text as id", login, nome, perfil)["id"]
    cid = sql1("insert into rh.colaboradores (nome, usuario_id, situacao, ativo) values ($1, $2::uuid, 'ativo', true) returning id::text as id", nome, uid)["id"]
    return uid, cid


def _ativo(login):
    return sql1("select ativo from public.usuarios_garra where login=$1", login)["ativo"]


@teste("Desligamento", "desligar pela ficha: situação e data gravadas, login desativado, aparelho revogado e sessão cortada na hora")
def desligar_corta_tudo():
    _limpar()
    status(chamar("admin", "GET", "/rh/api/eu"), 200, "abrir o RH")
    B.LOGINS["desl"] = LOGIN
    EST["uid"], EST["cid"] = _criar(LOGIN, "operador", NOME)
    sql("insert into public.acesso_dispositivos (usuario_id, chave_hash, classificacao, apelido) values ($1::uuid, 'bat-desl', 'corporativo', 'BAT celular')", EST["uid"])
    sql("insert into operacional.ordens_servico (numero, obra, ativo, operador_id, status) values ('BATDESL-1', 'BAT obra', true, $1::uuid, 'aberta')", EST["uid"])
    tok = B.token("desl")
    status(chamar(None, "GET", "/api/mural-perguntas/minhas", tok=tok), 200, "antes: a pessoa usa o Mural")
    p = status(chamar("admin", "GET", f"/rh/api/colaboradores/{EST['cid']}/desligamento"), 200, "prévia")
    igual(p["tem_login"], True, "prévia: tem login"); igual([o["numero"] for o in p["em_aberto"]["os"]], ["BATDESL-1"], "prévia: OS em aberto")
    igual(len(p["em_aberto"]["aparelhos"]), 1, "prévia: aparelho")
    rota = f"/rh/api/colaboradores/{EST['cid']}/desligar"
    status(chamar("admin", "POST", rota, {"data": ""}), 400, "sem data")
    status(chamar("admin", "POST", rota, {"data": (dt.date.today() + dt.timedelta(days=3)).isoformat()}), 400, "data futura")
    igual(_ativo(LOGIN), True, "login continua ativo depois das recusas")
    ontem = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    r = status(chamar("admin", "POST", rota, {"data": ontem}), 200, "desligar")
    igual(r["acesso_encerrado"], True, "resposta: acesso encerrado")
    c = sql1("select situacao, data_desligamento::text as d from rh.colaboradores where id=$1::uuid", EST["cid"])
    igual(c["situacao"], "desligado", "situação"); igual(c["d"], ontem, "data do desligamento")
    igual(_ativo(LOGIN), False, "login desativado")
    igual(sql1("select ativo from public.acesso_dispositivos where usuario_id=$1::uuid", EST["uid"])["ativo"], False, "aparelho revogado")
    for rota2 in ("/api/mural-perguntas/minhas", "/operacional/api/abastecimentos/contexto", "/rh/api/eu"):
        st, corpo = chamar(None, "GET", rota2, tok=tok)
        igual(st, 401, "sessão aberta da pessoa desligada em " + rota2)
        assert "encerrado" in str(corpo).lower(), "a recusa não diz que o acesso foi encerrado: " + str(corpo)
    status(chamar("admin", "GET", "/rh/api/eu"), 200, "os demais continuam entrando")
    igual(sql1("select count(*) as n from operacional.ordens_servico where numero='BATDESL-1' and ativo")["n"], 1, "nada é apagado (a OS continua)")


@teste("Desligamento", "marcar Desligado na edição da ficha também encerra o acesso; reativar o usuário devolve a sessão")
def situacao_pela_ficha():
    sql("update public.usuarios_garra set ativo=true where login=$1", LOGIN)
    sql("update rh.colaboradores set situacao='ativo', data_desligamento=null where id=$1::uuid", EST["cid"])
    tok = B.token("desl")
    import time
    time.sleep(31)   # reativação pelo banco: a lista de desativados é relida em até 30 segundos
    status(chamar(None, "GET", "/api/mural-perguntas/minhas", tok=tok), 200, "reativado volta a entrar")
    status(chamar("admin", "PATCH", f"/rh/api/colaboradores/{EST['cid']}", {"situacao": "desligado"}), 200, "editar a situação")
    igual(_ativo(LOGIN), False, "login desativado pela edição da ficha")
    igual(chamar(None, "GET", "/api/mural-perguntas/minhas", tok=tok)[0], 401, "sessão cortada pela edição da ficha")


@teste("Desligamento", "travas: sem RH — Completo não desliga; só Master desliga Master; ninguém desliga a si mesmo")
def travas():
    try:
        rota = f"/rh/api/colaboradores/{EST['cid']}/desligar"
        hoje = dt.date.today().isoformat()
        status(chamar("op1", "POST", rota, {"data": hoje}), 403, "operador sem RH")
        status(chamar("op1", "GET", f"/rh/api/colaboradores/{EST['cid']}/desligamento"), 403, "operador na prévia")
        # ficha de um Master fictício
        uid_m, cid_m = _criar(LOGIN_M, "admin", NOME + " M")
        sql("insert into public.permissoes_colaborador (usuario_id, modulo, permitido) values ($1::uuid, 'rh', true)", usuario("op2")["id"])
        status(chamar("op2", "POST", f"/rh/api/colaboradores/{cid_m}/desligar", {"data": hoje}), 403, "quem tem RH mas não é Master, desligando um Master")
        status(chamar("op2", "PATCH", f"/rh/api/colaboradores/{cid_m}", {"situacao": "desligado"}), 403, "idem, pela edição da ficha")
        igual(_ativo(LOGIN_M), True, "Master continua ativo"); igual(sql1("select situacao from rh.colaboradores where id=$1::uuid", cid_m)["situacao"], "ativo", "ficha do Master intacta")
        # a própria pessoa
        B.LOGINS["deslm"] = LOGIN_M
        st, corpo = chamar(None, "POST", f"/rh/api/colaboradores/{cid_m}/desligar", {"data": hoje}, tok=B.token("deslm"))
        igual(st, 400, "desligar a si mesmo"); igual(_ativo(LOGIN_M), True, "continua ativo")
        status(chamar("admin", "POST", f"/rh/api/colaboradores/{cid_m}/desligar", {"data": hoje}), 200, "Master desliga Master")
        igual(_ativo(LOGIN_M), False, "Master desligado por outro Master")
    finally:
        _limpar()
