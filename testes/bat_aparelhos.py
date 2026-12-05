# Bateria — Aparelhos (23/11/2026): o mesmo aparelho não pode virar vários registros, e os duplicados antigos se conciliam sozinhos
import hashlib
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import jwt

from bat_base import teste, chamar, sql, sql1, usuario, status, igual, token, SEGREDO, URL

UA = "Mozilla/5.0 (Linux; Android 14; BAT-APARELHO) Chrome/130 Mobile"
K1, K2 = "bat-aparelho-chave-um-" + "1" * 24, "bat-aparelho-chave-dois-" + "2" * 22


def _h(chave):
    return hashlib.sha256(chave.encode()).hexdigest()


def _limpar():
    sql("delete from public.acesso_dispositivos where user_agent like '%BAT-APARELHO%' or apelido like 'BAT %'")


def _tok(papel, disp=None):
    u = usuario(papel)
    p = {"sub": u["login"], "login": u["login"], "perfil": u["perfil"], "exp": int(time.time()) + 3600}
    if disp:
        p["disp"] = disp
    return jwt.encode(p, SEGREDO, algorithm="HS256")


def _renovar(tok, cookie=None):
    """Devolve (registro do aparelho no token novo, cookie que o servidor mandou guardar)."""
    h = {"Authorization": "Bearer " + tok, "User-Agent": UA, "Content-Type": "application/json", "X-Forwarded-For": "203.0.113.7"}
    if cookie:
        h["Cookie"] = "garra_disp=" + cookie
    r = urllib.request.urlopen(urllib.request.Request(URL + "/auth/renovar", data=b"{}", headers=h, method="POST"), timeout=30)
    sc = r.headers.get("Set-Cookie") or ""
    corpo = json.loads(r.read())
    disp = jwt.decode(corpo["token"], SEGREDO, algorithms=["HS256"]).get("disp")
    return disp, (sc.split("garra_disp=")[1].split(";")[0] if "garra_disp=" in sc else None)


def _linha(uid, chave, classificacao="nao_classificado", apelido="", ativo=True):
    return sql1("insert into public.acesso_dispositivos (usuario_id, chave_hash, classificacao, apelido, ativo, user_agent) "
                "values ($1::uuid,$2,$3,$4,$5,$6) returning id::text as id", uid, _h(chave), classificacao, apelido, ativo, UA)["id"]


@teste("Aparelhos", "várias telas abrindo juntas num aparelho novo criam UM registro, não vários")
def um_so():
    _limpar()
    uid = usuario("mec")["id"]
    tok = _tok("mec")                                   # token antigo, sem aparelho
    with ThreadPoolExecutor(5) as ex:
        res = list(ex.map(lambda _: _renovar(tok), range(5)))
    igual(len({c for _, c in res}), 1, "chaves diferentes devolvidas para o mesmo aparelho")
    igual(len({d for d, _ in res}), 1, "registros diferentes nos tokens")
    igual(sql1("select count(*) as n from public.acesso_dispositivos where usuario_id=$1::uuid and user_agent like '%BAT-APARELHO%'", uid)["n"],
          1, "registros do aparelho no banco")
    # o cookie guardado mantém o mesmo registro nas próximas vezes
    d2, _ = _renovar(tok, res[0][1])
    igual(d2, res[0][0], "com o cookie guardado, continua o mesmo registro")
    # outra pessoa, mesmo navegador e mesma rede: NÃO cai no registro da primeira
    d_outro, c_outro = _renovar(_tok("op1"))
    assert c_outro != res[0][1], "duas pessoas diferentes receberam a mesma chave de aparelho"


@teste("Aparelhos", "dois aparelhos da mesma pessoa cadastrados em seguida NÃO viram um registro só (janela de 10 s)")
def dois_aparelhos_em_seguida():
    # Celulares diferentes se apresentam com o mesmo user-agent. Com a janela antiga (2 min), o celular da empresa e o
    # pessoal, cadastrados um depois do outro no Wi-Fi do escritório, caíam no mesmo registro — e marcar "da empresa"
    # liberava o pessoal. Com 10 s isso só aconteceria se os dois entrassem no mesmo instante.
    _limpar()
    uid = usuario("mec")["id"]
    tok = _tok("mec")
    d1, c1 = _renovar(tok)                              # 1º aparelho (sem cookie)
    time.sleep(21)                                      # > 2 janelas: cobre a virada e o reaproveitamento da janela anterior
    d2, c2 = _renovar(tok)                              # 2º aparelho (sem cookie), mesma pessoa, mesmo user-agent, mesma rede
    assert c1 and c2 and c1 != c2, "os dois aparelhos receberam a mesma chave"
    assert d1 != d2, "os dois aparelhos caíram no mesmo registro"
    igual(sql1("select count(*) as n from public.acesso_dispositivos where usuario_id=$1::uuid and user_agent like '%BAT-APARELHO%'", uid)["n"],
          2, "registros no banco para dois aparelhos")


@teste("Aparelhos", "duplicado antigo se concilia: fica um registro, com o nome e a classificação já dados")
def concilia():
    _limpar()
    uid = usuario("mec")["id"]
    velho = _linha(uid, K1, "corporativo", "BAT Notebook da Patricia")      # o que a administração já nomeou
    novo = _linha(uid, K2)                                                   # o que "voltou sem nome"
    disp, _ = _renovar(_tok("mec", velho), K2)                               # token aponta para um, cookie para o outro
    igual(disp, novo, "o token passa a apontar para o registro do cookie")
    r = sql1("select classificacao, apelido, ativo, substituido_por from public.acesso_dispositivos where id=$1::uuid", novo)
    igual((r["classificacao"], r["apelido"], r["ativo"], r["substituido_por"]), ("corporativo", "BAT Notebook da Patricia", True, None),
          "o registro que ficou herdou nome e classificação")
    igual(str(sql1("select substituido_por from public.acesso_dispositivos where id=$1::uuid", velho)["substituido_por"]), novo,
          "o registro antigo aponta para o que ficou")
    lista = status(chamar("admin", "GET", "/acesso/aparelhos"), 200, "lista de aparelhos")
    meus = [a for a in lista if "BAT-APARELHO" in (a.get("user_agent") or "")]
    igual(len(meus), 1, "aparelhos na lista da administração")
    igual(meus[0]["apelido"], "BAT Notebook da Patricia", "nome que aparece na lista")
    # token de outro módulo, ainda com o registro antigo e sem cookie: já vale o registro que ficou
    d3, _ = _renovar(_tok("mec", velho))
    igual(d3, novo, "token antigo sem cookie também passa para o registro que ficou")
    # nada muda quando token e cookie já batem
    d4, _ = _renovar(_tok("mec", novo), K2)
    igual(d4, novo, "token e cookie iguais: mesmo registro")
    igual(sql1("select count(*) as n from public.acesso_dispositivos where usuario_id=$1::uuid and user_agent like '%BAT-APARELHO%'", uid)["n"], 2,
          "nenhum registro novo criado na conciliação")


@teste("Aparelhos", "token levado para outro tipo de aparelho não junta os dois nem passa 'da empresa' adiante")
def nao_junta_aparelhos_diferentes():
    _limpar()
    uid = usuario("mec")["id"]
    notebook = sql1("insert into public.acesso_dispositivos (usuario_id, chave_hash, classificacao, apelido, user_agent) "
                    "values ($1::uuid,$2,'corporativo','BAT notebook',$3) returning id::text as id", uid, _h(K1),
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; BAT-APARELHO) Chrome/130")["id"]
    celular = _linha(uid, K2)                                   # celular (Android), não classificado
    disp, _ = _renovar(_tok("mec", notebook), K2)               # token do notebook usado no celular
    igual(disp, notebook, "o token continua no registro dele")
    r = sql1("select classificacao, apelido from public.acesso_dispositivos where id=$1::uuid", celular)
    igual((r["classificacao"], r["apelido"]), ("nao_classificado", ""), "o celular não herdou 'da empresa'")
    igual(sql1("select substituido_por from public.acesso_dispositivos where id=$1::uuid", notebook)["substituido_por"], None,
          "o notebook não foi substituído")


@teste("Aparelhos", "conciliar duplicado não devolve acesso a aparelho revogado")
def revogado_fica_revogado():
    _limpar()
    uid = usuario("mec")["id"]
    velho = _linha(uid, K1, "pessoal", "BAT revogado", ativo=False)
    novo = _linha(uid, K2)
    disp, _ = _renovar(_tok("mec", velho), K2)
    igual(disp, novo, "passa para o registro do cookie")
    igual(sql1("select ativo from public.acesso_dispositivos where id=$1::uuid", novo)["ativo"], False, "o registro que ficou continua revogado")
    _limpar()


# ── (05/12/2026) Reconhecer o aparelho de volta quando o navegador perde a marca (limpeza de dados do celular) ──────
LG_J, SENHA_J = "bat_aparelho_jeito", "Bat#Jeito2026"
JEITO_A, JEITO_B = "v1|BAT-A155|Android|384x832|2.81", "v1|BAT-G54|Android|412x915|2.63"


def _pessoa_j():
    """Uma pessoa só desta bateria, com senha conhecida (o reconhecimento acontece no login de verdade)."""
    import bcrypt
    _apagar_j()
    return sql1("insert into public.usuarios_garra (login, nome, perfil, ativo, senha_hash) values ($1,'BAT Aparelho Jeito','operador',true,$2) "
                "returning id::text as id", LG_J, bcrypt.hashpw(SENHA_J.encode(), bcrypt.gensalt(4)).decode())["id"]


def _apagar_j():
    u = sql1("select id::text as id from public.usuarios_garra where login=$1", LG_J)
    if u:
        for t in ("public.acesso_dispositivos", "public.push_assinaturas", "public.permissoes_colaborador", "public.acesso_pessoa"):
            if sql1("select to_regclass($1) t", t)["t"]:
                sql("delete from " + t + " where usuario_id=$1::uuid", u["id"])
        sql("delete from public.usuarios_garra where id=$1::uuid", u["id"])


def _cookies(disp=None, jeito=None):
    from urllib.parse import quote
    return "; ".join(([("garra_disp=" + disp)] if disp else []) + ([("garra_jeito=" + quote(jeito))] if jeito else []))


def _entrar(jeito=None, disp=None, ua=UA):
    """Login por senha. Devolve (registro do aparelho, cookie garra_disp que o servidor mandou guardar)."""
    h = {"User-Agent": ua, "Content-Type": "application/json", "X-Forwarded-For": "203.0.113.9"}
    if _cookies(disp, jeito):
        h["Cookie"] = _cookies(disp, jeito)
    r = urllib.request.urlopen(urllib.request.Request(URL + "/auth/login", data=json.dumps({"login": LG_J, "senha": SENHA_J}).encode(),
                                                      headers=h, method="POST"), timeout=30)
    sc = r.headers.get("Set-Cookie") or ""
    corpo = json.loads(r.read())
    return (jwt.decode(corpo["token"], SEGREDO, algorithms=["HS256"]).get("disp"), corpo["token"],
            sc.split("garra_disp=")[1].split(";")[0] if "garra_disp=" in sc else None)


def _disp(i):
    return sql1("select classificacao, apelido, ativo, jeito, reconhecimentos, reconhecido_por, chave_hash from public.acesso_dispositivos where id=$1::uuid", i)


def _linha_j(uid, chave, classificacao, apelido, jeito=None, ativo=True):
    """Aparelho já cadastrado (poupa logins: o servidor aceita 10 por 5 minutos vindos do mesmo endereço)."""
    return sql1("insert into public.acesso_dispositivos (usuario_id, chave_hash, classificacao, apelido, ativo, user_agent, jeito, ultimo_uso) "
                "values ($1::uuid,$2,$3,$4,$5,$6,$7, now() - interval '1 day') returning id::text as id",
                uid, _h(chave), classificacao, apelido, ativo, UA, jeito)["id"]


def _tok_j(disp):
    return jwt.encode({"sub": LG_J, "login": LG_J, "perfil": "operador", "disp": disp, "exp": int(time.time()) + 3600}, SEGREDO, algorithm="HS256")


def _renovar_j(tok, disp=None, jeito=None, ua=UA):
    h = {"Authorization": "Bearer " + tok, "User-Agent": ua, "Content-Type": "application/json", "X-Forwarded-For": "203.0.113.9"}
    if _cookies(disp, jeito):
        h["Cookie"] = _cookies(disp, jeito)
    r = urllib.request.urlopen(urllib.request.Request(URL + "/auth/renovar", data=b"{}", headers=h, method="POST"), timeout=30)
    sc = r.headers.get("Set-Cookie") or ""
    return (jwt.decode(json.loads(r.read())["token"], SEGREDO, algorithms=["HS256"]).get("disp"),
            sc.split("garra_disp=")[1].split(";")[0] if "garra_disp=" in sc else None)


def _registros(uid):
    return sql1("select count(*) n from public.acesso_dispositivos where usuario_id=$1::uuid and substituido_por is null", uid)["n"]


def _avisos():
    if not sql1("select to_regclass('public.notificacoes') t")["t"]:
        return 0
    return sql1("select count(*) n from public.notificacoes where tipo='aparelho_novo' and titulo like '%BAT Aparelho Jeito%'")["n"]


@teste("Aparelhos", "celular que perdeu a marca do navegador é reconhecido no login: mesmo registro, mesmo nome, sem aviso de aparelho novo")
def reconhece_pelo_jeito():
    uid = _pessoa_j()
    a, _, c1 = _entrar(JEITO_A)
    sql("update public.acesso_dispositivos set classificacao='pessoal', apelido='BAT celular do fulano' where id=$1::uuid", a)
    antes = _avisos()
    time.sleep(11)                                  # passa a janela de 10 s do primeiro contato (senão a chave seria a mesma)
    b, _, c2 = _entrar(JEITO_A)                     # sem o cookie garra_disp: o navegador foi limpo
    igual(b, a, "é o mesmo registro")
    igual(_registros(uid), 1, "continua um aparelho só na lista")
    d = _disp(a)
    igual((d["classificacao"], d["apelido"]), ("pessoal", "BAT celular do fulano"), "classificação e nome continuam")
    igual((d["reconhecimentos"], d["reconhecido_por"]), (1, "jeito"), "o reconhecimento fica contado no registro")
    igual(_avisos(), antes, "nenhum aviso de aparelho novo")
    igual(bool(c2) and c2 != c1 and _h(c2) == d["chave_hash"], True, "o navegador recebe uma marca nova, a do registro")
    _apagar_j()


@teste("Aparelhos", "aparelho 'Da empresa' NUNCA é reconhecido só pelo jeito: celular igual sem a marca entra como aparelho novo")
def empresa_nao_herda_pelo_jeito():
    uid = _pessoa_j()
    a = _linha_j(uid, K1, "corporativo", "BAT da empresa", JEITO_A)
    b, tok, c2 = _entrar(JEITO_A)
    igual(b != a, True, "vira outro registro")
    igual(_disp(b)["classificacao"], "nao_classificado", "o novo entra como não classificado")
    igual(_disp(a)["reconhecimentos"], 0, "o registro da empresa não foi mexido")
    igual(_registros(uid), 2, "os dois aparecem na lista para a gestão decidir")
    # sessão aberta num aparelho da empresa e cookie sumiu: a marca de empresa não é regravada
    antes = _disp(a)["chave_hash"]
    _, ck = _renovar_j(_tok_j(a), jeito=JEITO_A)
    igual((ck, _disp(a)["chave_hash"]), (None, antes), "renovar sem cookie não regrava a marca de aparelho da empresa")
    _apagar_j()


@teste("Aparelhos", "aparelho revogado que volta sem a marca continua revogado; aparelho de outro modelo entra como novo")
def revogado_e_modelo_diferente():
    uid = _pessoa_j()
    a = _linha_j(uid, K1, "pessoal", "BAT revogado", JEITO_A, ativo=False)
    b, _, _ = _entrar(JEITO_A)
    igual((b, _disp(a)["ativo"]), (a, False), "reconhecido e ainda revogado")
    time.sleep(11)                                  # passa a janela de 10 s do primeiro contato
    c, _, _ = _entrar(JEITO_B)
    igual(c != a, True, "outro modelo de celular = outro registro")
    igual(_disp(c)["jeito"], JEITO_B, "o registro novo já nasce com o jeito")
    _apagar_j()


@teste("Aparelhos", "sessão aberta e a marca sumiu: ao abrir o app a marca é regravada no MESMO registro (o próximo login não vira aparelho novo)")
def renovar_regrava_a_marca():
    uid = _pessoa_j()
    a = _linha_j(uid, K1, "nao_classificado", "BAT sem jeito")           # aparelho cadastrado antes desta melhoria: sem jeito
    tok = _tok_j(a)
    _renovar_j(tok, K1, "v1|BAT-A155'; drop table x;--|Android|384x832|2.81")
    igual(_disp(a)["jeito"], None, "jeito fora do formato é ignorado")
    _renovar_j(tok, K1, JEITO_A)
    igual(_disp(a)["jeito"], JEITO_A, "abrir o app na versão nova ensina o jeito ao registro antigo")
    antes = _disp(a)["chave_hash"]
    _, ck = _renovar_j(tok, None, JEITO_B)           # token levado para um aparelho de outro modelo
    igual((ck, _disp(a)["chave_hash"]), (None, antes), "jeito diferente do registro: a marca não é regravada")
    _, ck = _renovar_j(tok, None, JEITO_A, ua=UA.replace("Chrome/130", "Firefox/130"))
    igual((ck, _disp(a)["chave_hash"]), (None, antes), "outro navegador: a marca não é regravada")
    disp, c2 = _renovar_j(tok, None, JEITO_A)        # limpeza de dados: a marca sumiu, a sessão (token) continua
    igual(disp, a, "o token continua no mesmo registro")
    igual(bool(c2) and _h(c2) == _disp(a)["chave_hash"], True, "a marca nova foi gravada no navegador e no registro")
    igual(_disp(a)["reconhecido_por"], "sessao", "fica anotado que foi pela sessão aberta")
    b, _, _ = _entrar(JEITO_A, disp=c2)
    igual((b, _registros(uid), _disp(a)["reconhecimentos"]), (a, 1, 1), "o login seguinte cai no mesmo registro e não conta como reconhecimento")
    _apagar_j()


@teste("Aparelhos", "o mesmo celular registrado várias vezes (antes da melhoria) vira um só quando é reconhecido")
def duplicados_do_mesmo_jeito_se_juntam():
    uid = _pessoa_j()
    velho = sql1("insert into public.acesso_dispositivos (usuario_id, chave_hash, classificacao, apelido, user_agent, jeito, ultimo_uso) "
                 "values ($1::uuid,$2,'pessoal','BAT antigo',$3,$4, now() - interval '5 days') returning id::text as id", uid, _h(K1), UA, JEITO_A)["id"]
    novo = sql1("insert into public.acesso_dispositivos (usuario_id, chave_hash, classificacao, apelido, user_agent, jeito, ultimo_uso) "
                "values ($1::uuid,$2,'pessoal','BAT recente',$3,$4, now() - interval '1 day') returning id::text as id", uid, _h(K2), UA, JEITO_A)["id"]
    a, _, _ = _entrar(JEITO_A)
    igual(a, novo, "fica o registro usado por último")
    igual(_registros(uid), 1, "o mais antigo sai da lista")
    igual(sql1("select substituido_por::text s from public.acesso_dispositivos where id=$1::uuid", velho)["s"], novo, "e fica apontando para o que ficou")
    _apagar_j()
