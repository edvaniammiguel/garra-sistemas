# Bateria — MURAL › PERGUNTA com resposta Sim / Não (01/12/2026)
# Presença em confraternização, interesse, treinamento: uma resposta por pessoa, prazo, lançamento pela gestão e total.
import datetime as dt
import urllib.request
from bat_base import teste, chamar, sql, sql1, status, igual, usuario, token, URL, TAG

EST = {}
R = "/api/mural-perguntas"


def _hoje():
    return sql1("select (now() at time zone 'America/Sao_Paulo')::date as d")["d"]


def _limpar():
    try:
        sql("delete from public.mural_perguntas where titulo like 'BAT %'")
    except Exception:
        pass


def _nova(**extra):
    corpo = {"titulo": f"BAT pergunta {TAG} {len(EST)}", "mensagem": "teste", "prazo": (_hoje() + dt.timedelta(days=2)).isoformat()}
    corpo.update(extra)
    r = status(chamar("admin", "POST", R, corpo), 200, "criar pergunta")
    EST[r["id"]] = corpo["titulo"]
    return r["id"]


def _minha(papel, pid):
    return next((p for p in status(chamar(papel, "GET", R + "/minhas"), 200, "minhas perguntas") if p["id"] == pid), None)


def _rel(pid):
    return status(chamar("admin", "GET", f"{R}/{pid}/respostas"), 200, "relatório da pergunta")


@teste("Mural", "pergunta Sim/Não: só quem publica cria; prazo vencido e pergunta vazia são recusados")
def criar_e_permissao():
    _limpar()
    ontem = (_hoje() - dt.timedelta(days=1)).isoformat()
    status(chamar("op1", "POST", R, {"titulo": "BAT x", "prazo": ontem}), 403, "operador não publica pergunta")
    status(chamar("op1", "GET", R), 403, "operador não vê a lista de gestão")
    status(chamar("admin", "POST", R, {"titulo": "BAT x", "prazo": ontem}), 400, "prazo que já passou")
    status(chamar("admin", "POST", R, {"titulo": "  ", "prazo": _hoje().isoformat()}), 400, "pergunta sem texto")
    status(chamar("admin", "POST", R, {"titulo": "BAT x", "prazo": "31/12"}), 400, "prazo fora do calendário")
    status(chamar("admin", "POST", R, {"titulo": "BAT x", "prazo": _hoje().isoformat(), "pede_quantidade": True}), 400, "quantidade sem a pergunta da quantidade")
    EST["p"] = _nova(imagem_path="mural/2026/12/bat-convite.jpg")
    lista = status(chamar("admin", "GET", R), 200, "lista de gestão")
    igual(next(p for p in lista if p["id"] == EST["p"])["imagem_path"], "mural/2026/12/bat-convite.jpg", "imagem do convite fica guardada na pergunta")
    assert any(p["id"] == EST["p"] and p["rotulo_sim"] == "Sim" and p["rotulo_nao"] == "Não" for p in lista), "pergunta nova na lista com rótulos padrão"


@teste("Mural", "pergunta aparece para quem não tem módulo, aceita Sim/Não, troca a resposta e guarda uma por pessoa")
def responder_e_trocar():
    pid = EST["p"]
    m = _minha("op1", pid)
    assert m and m["minha"] is None, "operador vê a pergunta aberta e ainda sem resposta"
    status(chamar("op1", "POST", f"{R}/{pid}/responder", {"resposta": "talvez"}), 400, "resposta fora de Sim/Não")
    status(chamar("op1", "POST", f"{R}/{pid}/responder", {"resposta": "sim"}), 200, "responder Sim")
    igual(_minha("op1", pid)["minha"]["resposta"], "sim", "minha resposta gravada")
    status(chamar("op1", "POST", f"{R}/{pid}/responder", {"resposta": "nao"}), 200, "trocar para Não")
    igual(_minha("op1", pid)["minha"]["resposta"], "nao", "resposta trocada")
    igual(sql1("select count(*)::int as n from public.mural_respostas where pergunta_id=$1 and usuario_login=$2", pid, usuario("op1")["login"])["n"], 1, "uma resposta por pessoa")
    status(chamar(None, "GET", R + "/minhas"), 401, "sem login não consulta")
    status(chamar("op1", "GET", f"{R}/{pid}/respostas"), 403, "operador não vê as respostas dos outros")


@teste("Mural", "pergunta por perfil: quem está fora do público não vê e não consegue responder")
def publico_por_perfil():
    pid = _nova(perfis=usuario("admin")["perfil"])
    if usuario("op1")["perfil"] == usuario("admin")["perfil"]:
        return
    assert _minha("op1", pid) is None, "operador não vê pergunta de outro perfil"
    status(chamar("op1", "POST", f"{R}/{pid}/responder", {"resposta": "sim"}), 403, "fora do público não responde")
    assert _minha("admin", pid) is not None, "quem é do perfil vê"
    status(chamar("admin", "POST", f"{R}/{pid}/lancar", {"usuario_login": usuario("op1")["login"], "resposta": "sim"}), 400, "gestão não lança para quem está fora do público")


@teste("Mural", "relatório da pergunta: Sim, Não, sem resposta e total de pessoas fecham; gestão lança por quem avisou por fora")
def relatorio_e_lancamento():
    pid = EST["p"]
    status(chamar("admin", "POST", f"{R}/{pid}/responder", {"resposta": "sim"}), 200, "admin responde Sim")
    status(chamar("admin", "POST", f"{R}/{pid}/lancar", {"usuario_login": usuario("op2")["login"], "resposta": "sim"}), 200, "lançar por quem tem login")
    status(chamar("admin", "POST", f"{R}/{pid}/lancar", {"nome": "BAT Fulano Sem Login", "resposta": "sim"}), 200, "lançar por quem não tem login")
    status(chamar("admin", "POST", f"{R}/{pid}/lancar", {"nome": "ab", "resposta": "sim"}), 400, "lançamento sem nome")
    status(chamar("op1", "POST", f"{R}/{pid}/lancar", {"nome": "BAT Beltrano", "resposta": "sim"}), 403, "operador não lança pelos outros")
    r = _rel(pid)
    rs = r["resumo"]
    igual((rs["sim"], rs["nao"]), (3, 1), "Sim e Não")
    igual(rs["total_pessoas"], 3, "total de pessoas sem pedir quantidade = quem disse Sim")
    igual(rs["sim"] + rs["nao"] + rs["sem_resposta"], len(r["linhas"]), "as três colunas somam a lista")
    igual(rs["sem_resposta"], rs["publico"] - 3, "sem resposta = público menos quem tem login e respondeu")
    op2 = next(x for x in r["linhas"] if x["login"] == usuario("op2")["login"])
    assert op2["lancado_por"], "resposta lançada mostra quem lançou"
    manual = next(x for x in r["linhas"] if x["nome"] == "BAT Fulano Sem Login")
    igual(manual["com_login"], False, "nome sem login marcado")
    proprio = next(x for x in r["linhas"] if x["login"] == usuario("op1")["login"])
    status(chamar("admin", "DELETE", f"{R}/{pid}/respostas/{proprio['resposta_id']}"), 400, "gestão não apaga resposta dada pela própria pessoa")
    status(chamar("admin", "DELETE", f"{R}/{pid}/respostas/{manual['resposta_id']}"), 200, "gestão desfaz o que ela mesma lançou")
    igual(_rel(pid)["resumo"]["sim"], 2, "Sim depois de desfazer o lançamento")
    # a própria pessoa responde por cima do lançamento: deixa de constar como lançado
    status(chamar("op2", "POST", f"{R}/{pid}/responder", {"resposta": "nao"}), 200, "op2 responde por conta própria")
    op2 = next(x for x in _rel(pid)["linhas"] if x["login"] == usuario("op2")["login"])
    igual((op2["resposta"], op2["lancado_por"]), ("nao", ""), "resposta própria substitui a lançada")
    req = urllib.request.Request(f"{URL}{R}/{pid}/excel", headers={"Authorization": "Bearer " + token("admin")})
    with urllib.request.urlopen(req, timeout=60) as x:
        assert x.status == 200 and x.read(2) == b"PK", "Excel da pergunta abre"


@teste("Mural", "pergunta com quantidade: soma o total de pessoas e recusa quantidade impossível")
def com_quantidade():
    pid = _nova(pede_quantidade=True, rotulo_quantidade="Quantas pessoas no total, contando você?", rotulo_sim="Vou", rotulo_nao="Não vou")
    igual(_minha("op1", pid)["rotulo_sim"], "Vou", "rótulo trocado chega ao aplicativo")
    status(chamar("op1", "POST", f"{R}/{pid}/responder", {"resposta": "sim", "quantidade": 0}), 400, "quantidade zero")
    status(chamar("op1", "POST", f"{R}/{pid}/responder", {"resposta": "sim", "quantidade": "muitos"}), 400, "quantidade que não é número")
    status(chamar("op1", "POST", f"{R}/{pid}/responder", {"resposta": "sim", "quantidade": 3}), 200, "Sim com 3 pessoas")
    status(chamar("op2", "POST", f"{R}/{pid}/responder", {"resposta": "sim"}), 200, "Sim sem informar = 1")
    status(chamar("admin", "POST", f"{R}/{pid}/responder", {"resposta": "nao", "quantidade": 5}), 200, "Não ignora a quantidade")
    rs = _rel(pid)["resumo"]
    igual((rs["sim"], rs["nao"], rs["total_pessoas"]), (2, 1, 4), "Sim, Não e total de pessoas (3 + 1)")
    igual(sql1("select quantidade from public.mural_respostas where pergunta_id=$1 and not resposta", pid)["quantidade"], None, "Não fica sem quantidade")


@teste("Mural", "quiz: resposta certa fica escondida até responder; vale a primeira resposta; a tela recebe se acertou; relatório traz o acerto")
def quiz():
    status(chamar("admin", "POST", R, {"titulo": "BAT x", "prazo": _hoje().isoformat(), "resposta_certa": "talvez"}), 400, "resposta certa fora de Sim/Não")
    pid = _nova(resposta_certa="nao", assunto="seguranca", bloqueia_checklist=True, pede_quantidade=True, rotulo_quantidade="x")
    EST["quiz"] = pid
    m = _minha("op1", pid)
    igual((m["quiz"], m["bloqueia_checklist"], m["minha"], m["pede_quantidade"]), (True, True, None, False), "quiz, exigido antes do checklist, sem resposta e sem quantidade")
    assert "resposta_certa" not in m, "a resposta certa não vai para a tela antes de a pessoa responder"
    r = status(chamar("op1", "POST", f"{R}/{pid}/responder", {"resposta": "sim"}), 200, "op1 responde (errado)")
    igual((r["quiz"], r["acertou"], r["resposta_certa"]), (True, False, "nao"), "retorno para a tela: errou e qual era a certa")
    r2 = chamar("op1", "POST", f"{R}/{pid}/responder", {"resposta": "nao"})
    status(r2, 400, "segunda resposta no quiz")
    assert "primeira resposta" in str(r2[1]), f"mensagem do quiz: {r2[1]}"
    igual(_minha("op1", pid)["minha"]["acertou"], False, "continua valendo a primeira")
    igual(status(chamar("op2", "POST", f"{R}/{pid}/responder", {"resposta": "nao"}), 200, "op2 responde (certo)")["acertou"], True, "op2 acertou")
    status(chamar("admin", "POST", f"{R}/{pid}/lancar", {"nome": "BAT Fulano", "resposta": "nao"}), 400, "gestão não lança resposta em quiz")
    rs = _rel(pid)["resumo"]
    igual((rs["acertos"], rs["erros"], rs["pct_acerto"]), (1, 1, 50), "acertos, erros e percentual")
    igual(_rel(EST["p"])["resumo"]["acertos"], None, "pergunta comum não tem acerto")


@teste("Mural", "assunto: segurança entra no relatório mensal do PGR, empresa fica fora; o filtro do relatório separa os dois")
def assunto_no_relatorio():
    mes = _hoje().strftime("%Y-%m")
    status(chamar("admin", "POST", R, {"titulo": "BAT x", "prazo": _hoje().isoformat(), "assunto": "outro"}), 400, "assunto inválido na pergunta")
    status(chamar("admin", "POST", "/api/mural", {"titulo": "BAT aviso", "mensagem": "x", "assunto": "outro"}), 400, "assunto inválido no aviso")
    a_emp = status(chamar("admin", "POST", "/api/mural", {"titulo": f"BAT aviso empresa {TAG}", "mensagem": "x", "assunto": "empresa"}), 200, "aviso de empresa")["id"]
    a_seg = status(chamar("admin", "POST", "/api/mural", {"titulo": f"BAT aviso seguranca {TAG}", "mensagem": "x"}), 200, "aviso sem assunto = segurança")["id"]
    try:
        def titulos(assunto=""):
            r = status(chamar("admin", "GET", f"/api/mural/relatorio?mes={mes}" + (f"&assunto={assunto}" if assunto else "")), 200, "relatório mensal " + (assunto or "padrão"))
            return {a["titulo"]: a for a in r["avisos"]}
        seg, emp, todos = titulos(), titulos("empresa"), titulos("todos")
        q, p = EST[EST["quiz"]], EST[EST["p"]]
        assert f"BAT aviso seguranca {TAG}" in seg and f"BAT aviso empresa {TAG}" not in seg, "aviso: só o de segurança no relatório padrão"
        assert q in seg and p not in seg, "quiz de segurança entra; pergunta de empresa não"
        igual((seg[q]["tipo"], seg[q]["acertos"], seg[q]["confirmados"]), ("quiz", 1, 2), "quiz no relatório: tipo, acertos e quem respondeu")
        assert f"BAT aviso empresa {TAG}" in emp and p in emp and q not in emp, "filtro Empresa"
        assert {q, p, f"BAT aviso empresa {TAG}", f"BAT aviso seguranca {TAG}"} <= set(todos), "filtro Todos traz os dois assuntos"
        status(chamar("admin", "GET", f"/api/mural/relatorio?mes={mes}&assunto=xx"), 400, "assunto inválido no relatório")
        igual(next(a for a in status(chamar("admin", "GET", "/api/mural?todos=1"), 200, "lista de avisos") if a["id"] == a_emp)["assunto"], "empresa", "assunto volta na lista de avisos")
        # (29/12/2026) período livre (campo de período padrão da tela): de/ate no lugar do mês
        import datetime as _dt
        d1, d2 = (_hoje() - _dt.timedelta(days=1)).isoformat(), (_hoje() + _dt.timedelta(days=1)).isoformat()
        r = status(chamar("admin", "GET", f"/api/mural/relatorio?de={d1}&ate={d2}&assunto=todos"), 200, "relatório por período")
        igual((r["de"], r["ate"]), (d1, d2), "o relatório devolve o período pedido")
        assert f"BAT aviso empresa {TAG}" in {a["titulo"] for a in r["avisos"]}, "aviso de hoje entra no período que contém hoje"
        r = status(chamar("admin", "GET", "/api/mural/relatorio?de=2020-01-01&ate=2020-01-31&assunto=todos"), 200, "período sem publicação")
        igual((len(r["avisos"]), r["resumo"]["temas"]), (0, 0), "período antigo vem vazio")
        igual(status(chamar("admin", "GET", "/api/mural/relatorio?de=2020-01-15&assunto=todos"), 200, "só a data inicial")["ate"], "2020-01-15", "uma data só = aquele dia")
        status(chamar("admin", "GET", f"/api/mural/relatorio?de={d2}&ate={d1}"), 400, "data final antes da inicial")
        status(chamar("admin", "GET", "/api/mural/relatorio?de=29/12/2026&ate=2026-12-30"), 400, "data em formato errado")
        status(chamar("admin", "GET", "/api/mural/relatorio?de=2020-01-01&ate=2026-12-30"), 400, "período maior que 1 ano")
        rm = status(chamar("admin", "GET", f"/api/mural/relatorio?mes={mes}"), 200, "sem período continua valendo o mês")
        igual(rm["de"], mes + "-01", "mês: começa no dia 1")
    finally:
        sql("delete from public.mural_avisos where id = any($1::int[])", [a_emp, a_seg])


@teste("Mural", "depois do prazo o servidor recusa a resposta; a gestão ainda lança; pergunta retirada some")
def prazo_e_retirada():
    pid = EST["p"]
    sql("update public.mural_perguntas set prazo = (now() at time zone 'America/Sao_Paulo')::date - 1 where id=$1", pid)
    r = chamar("op1", "POST", f"{R}/{pid}/responder", {"resposta": "sim"})
    status(r, 400, "resposta depois do prazo")
    assert "Prazo encerrado" in str(r[1]), f"mensagem do prazo: {r[1]}"
    igual(sql1("select resposta from public.mural_respostas where pergunta_id=$1 and usuario_login=$2", pid, usuario("op1")["login"])["resposta"], False, "resposta antiga não mudou")
    assert _minha("op1", pid) is None, "pergunta vencida some da entrada do aplicativo"
    status(chamar("admin", "POST", f"{R}/{pid}/lancar", {"nome": "BAT Atrasado", "resposta": "sim"}), 200, "gestão lança depois do prazo")
    assert next(p for p in status(chamar("admin", "GET", R), 200, "lista") if p["id"] == pid)["encerrada"], "lista marca encerrada"
    for i in [k for k in EST if isinstance(k, int)] + [pid]:
        status(chamar("admin", "DELETE", f"{R}/{i}"), 200, "retirar pergunta") if sql1("select ativo from public.mural_perguntas where id=$1", i)["ativo"] else None
    assert not any(p["id"] in EST or p["id"] == pid for p in status(chamar("admin", "GET", R), 200, "lista")), "retiradas saem da lista"
    status(chamar("op1", "POST", f"{R}/{pid}/responder", {"resposta": "sim"}), 404, "pergunta retirada não aceita resposta")
    _limpar()
