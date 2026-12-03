# Bateria — RH › COMISSÕES, entrega 1: permissão (Master liberado, bloqueável por pessoa), remuneração e conferência do mês (02/12/2026)
# Dados 100% fictícios, num mês distante (03/2031), criados e apagados aqui. Nenhum valor real de salário ou comissão.
import datetime as dt
from bat_base import teste, chamar, sql, sql1, status, igual, perto, usuario, TAG

EST = {}
MES = "2031-03"
NOME = "BAT Comissao " + TAG
R = "/rh/api/comissoes"


def _seg():
    """Primeira segunda-feira de março/2031."""
    d = dt.date(2031, 3, 1)
    while d.weekday() != 0:
        d += dt.timedelta(days=1)
    return d


def _limpar():
    for c in sql("select id from rh.colaboradores where nome like 'BAT Comissao%'"):
        sql("delete from rh.comissao_dias where colaborador_id=$1", c["id"])
        sql("delete from rh.remuneracao where colaborador_id=$1", c["id"])
        sql("delete from rh.colaboradores where id=$1", c["id"])
    sql("delete from operacional.partes_diarias where os_id in (select id from operacional.ordens_servico where numero like 'BATCOM-%')")
    sql("delete from operacional.ordens_servico where numero like 'BATCOM-%'")
    sql("delete from rh.comissao_feriados where descricao like 'BAT %'")
    sql("delete from public.permissoes_colaborador where modulo='rh_fechamento' and usuario_id=$1::uuid", usuario("admin")["id"])


def _marcar(sim=True):
    return chamar("admin", "POST", f"/permissoes/usuario/{usuario('admin')['id']}", {"rh_fechamento": sim})


def _conf():
    return status(chamar("admin", "GET", f"{R}/conferencia?colaborador_id={EST['col']}&mes={MES}"), 200, "conferência")


def _dia(c, d):
    return [x for x in c["dias"] if x["data"] == d.isoformat()][0]


def _reg(os_id, dia, **campos):
    base = {"tipo_medicao": "horimetro", "vinculo_operador": "proprio"}
    base.update(campos)
    cols = ["os_id", "operador_id", "data", "ativo"] + list(base)
    vals = [os_id, usuario("op1")["id"], dia, True] + list(base.values())
    marc = ", ".join(f"${i + 1}" + ("::uuid" if c in ("os_id", "operador_id", "equipamento_id") else "") for i, c in enumerate(cols))
    return sql1(f"insert into operacional.partes_diarias ({', '.join(cols)}) values ({marc}) returning id::text as id", *vals)["id"]


@teste("Comissões", "permissão: Master já vem liberado e pode ser bloqueado por pessoa; os demais só marcados; perfil nunca recebe")
def permissao_por_pessoa():
    # (03/12/2026) regra revista a pedido da Edvania: o Master não precisa se marcar; bloqueia-se um Master específico
    adm, op2 = usuario("admin")["id"], usuario("op2")["id"]
    linha = lambda uid: sql1("select permitido from public.permissoes_colaborador where modulo='rh_fechamento' and usuario_id=$1::uuid", uid)
    ficha = lambda uid: status(chamar("admin", "GET", f"/permissoes/usuario/{uid}"), 200, "ficha de permissões")["rh_fechamento"]
    sql("delete from public.permissoes_colaborador where modulo='rh_fechamento' and usuario_id in ($1::uuid, $2::uuid)", adm, op2)
    try:
        igual(status(chamar("admin", "GET", f"{R}/eu"), 200, "eu")["pode"], True, "Master sem marcação já entra")
        igual(ficha(adm), True, "ficha do Master mostra liberado")
        status(chamar("admin", "GET", f"{R}/operadores?mes={MES}"), 200, "Master na conferência")
        # bloquear um Master: fica gravado como bloqueio e todas as rotas recusam
        status(_marcar(False), 200, "bloquear o Master")
        igual((linha(adm) or {}).get("permitido"), False, "bloqueio do Master gravado")
        igual(status(chamar("admin", "GET", f"{R}/eu"), 200, "eu")["pode"], False, "Master bloqueado")
        igual(ficha(adm), False, "ficha do Master mostra bloqueado")
        for met, rota, corpo in (("GET", f"{R}/operadores?mes={MES}", None), ("GET", f"{R}/feriados?ano=2031", None),
                                 ("PUT", f"{R}/dia", {"colaborador_id": "x", "data": "2031-03-03", "valor": 1}),
                                 ("PUT", f"{R}/registro/00000000-0000-0000-0000-000000000000", {"horas": 1}),
                                 ("POST", f"{R}/feriados", {"data": "2031-03-03", "descricao": "BAT x"}),
                                 ("GET", f"{R}/remuneracao/00000000-0000-0000-0000-000000000000", None),
                                 ("GET", f"{R}/conferencia?colaborador_id=x&mes={MES}", None)):
            status(chamar("admin", met, rota, corpo), 403, f"Master bloqueado em {met} {rota.split('?')[0]}")
        status(_marcar(True), 200, "liberar o Master de novo")
        assert linha(adm) is None, "liberar o Master devia apagar o bloqueio (volta ao padrão), não gravar marcação"
        igual(status(chamar("admin", "GET", f"{R}/eu"), 200, "eu")["pode"], True, "Master liberado de novo")
        # quem não é Master: só com marcação individual
        igual(ficha(op2), False, "operador sem marcação")
        igual(status(chamar("op2", "GET", f"{R}/eu"), 200, "eu do operador")["pode"], False, "operador sem marcação")
        status(chamar("op2", "GET", f"{R}/operadores?mes={MES}"), 403, "operador sem marcação na conferência")
        status(chamar("admin", "POST", f"/permissoes/usuario/{op2}", {"rh_fechamento": True}), 200, "marcar o operador")
        igual((linha(op2) or {}).get("permitido"), True, "marcação do operador gravada"); igual(ficha(op2), True, "ficha do operador marcado")
        status(chamar("op2", "GET", f"{R}/operadores?mes={MES}"), 200, "operador marcado na conferência")
        status(chamar("admin", "POST", f"/permissoes/usuario/{op2}", {"rh_fechamento": False}), 200, "desmarcar o operador")
        assert linha(op2) is None, "desmarcar o operador devia apagar a marcação"
        status(chamar("op2", "GET", f"{R}/operadores?mes={MES}"), 403, "operador desmarcado")
        # o padrão de um perfil nunca recebe o módulo, mesmo que o pedido venha com ele
        antes = sql1("select modulos from public.perfis_customizados where nome='operador'")["modulos"]
        try:
            status(chamar("admin", "PUT", "/permissoes/perfis/operador", {"modulos": antes.split(",") + ["rh_fechamento"]}), 200, "gravar perfil")
            assert "rh_fechamento" not in sql1("select modulos from public.perfis_customizados where nome='operador'")["modulos"], "o perfil recebeu um módulo que é só por pessoa"
            status(chamar("op1", "GET", f"{R}/operadores?mes={MES}"), 403, "operador depois da tentativa pelo perfil")
        finally:
            sql("update public.perfis_customizados set modulos=$1 where nome='operador'", antes)
    finally:
        sql("delete from public.permissoes_colaborador where modulo='rh_fechamento' and usuario_id in ($1::uuid, $2::uuid)", adm, op2)


@teste("Comissões", "remuneração por operador com data de início; reajuste futuro não muda o mês anterior")
def remuneracao_e_vigencia():
    _limpar()
    status(_marcar(True), 200, "marcar para a pessoa")
    EST["col"] = sql1("insert into rh.colaboradores (nome, usuario_id, situacao, ativo) values ($1, $2::uuid, 'ativo', true) returning id::text as id",
                      NOME, usuario("op1")["id"])["id"]
    rota = f"{R}/remuneracao/{EST['col']}"
    status(chamar("admin", "POST", rota, {"vigencia_de": "2031-01-01", "valor_hora": "", "valor_metro": ""}), 400, "sem valor nenhum")
    status(chamar("admin", "POST", rota, {"vigencia_de": "", "valor_hora": "10"}), 400, "sem data")
    status(chamar("admin", "POST", rota, {"vigencia_de": "2031-01-01", "valor_hora": "10,00", "valor_metro": "0,50"}), 200, "gravar")
    status(chamar("admin", "POST", rota, {"vigencia_de": "2031-04-01", "valor_hora": 12, "valor_metro": 0.5}), 200, "reajuste em abril")
    igual(len(status(chamar("admin", "GET", rota), 200, "listar")), 2, "linhas de remuneração")
    c = _conf()
    perto(c["remuneracao"]["valor_hora"], 10, "valor da hora de março (antes do reajuste)")
    perto(status(chamar("admin", "GET", f"{R}/conferencia?colaborador_id={EST['col']}&mes=2031-04"), 200, "abril")["remuneracao"]["valor_hora"], 12, "valor da hora de abril")


@teste("Comissões", "cada tipo de registro vira horas, metros ou pendência conforme as regras; terceiro não entra")
def regras_por_registro():
    s = _seg()
    D = lambda n: s + dt.timedelta(days=n)
    EST["D"] = D
    os1 = sql1("insert into operacional.ordens_servico (numero, obra, ativo) values ('BATCOM-1', 'BAT comissão', true) returning id::text as id")["id"]
    os2 = sql1("insert into operacional.ordens_servico (numero, obra, ativo, horas_padrao_dia) values ('BATCOM-2', 'BAT comissão 10h', true, 10) returning id::text as id")["id"]
    apoio = sql1("select id::text as id from operacional.equipamentos where categoria='apoio' limit 1")
    status(chamar("admin", "POST", f"{R}/feriados", {"data": D(11).isoformat(), "descricao": "BAT feriado da cidade"}), 200, "cadastrar feriado")
    EST["hora"] = _reg(os1, D(0), horas_trabalhadas=7.5, horas_cobradas=9)                  # seg: por hora → trabalhadas
    _reg(os1, D(1), tipo_medicao="metros", qtd_metros=37, horas_trabalhadas=5)              # ter: metros
    _reg(os1, D(2), tipo_medicao="diaria", quantidade_diarias=1)                            # qua: diária sem padrão → 9 h
    _reg(os2, D(3), tipo_medicao="diaria", quantidade_diarias=1)                            # qui: diária, OS com 10 h/dia
    _reg(os1, D(4), tipo_medicao="diaria", quantidade_diarias=1)                            # sex: diária sem padrão → 8 h
    _reg(os1, D(5), tipo_medicao="diaria", quantidade_diarias=1)                            # sáb: diária → pede valor do dia
    EST["viagem"] = _reg(os1, D(7), tipo_medicao="viagem", qtd_viagens=3)                   # seg: viagem → pede horas
    if apoio:
        _reg(os1, D(8), equipamento_id=apoio["id"], horas_trabalhadas=4)                    # ter: apoio → horas lançadas
    _reg(os1, D(9), vinculo_operador="terceiro", horas_trabalhadas=8)                       # qua: terceiro → fora
    _reg(os1, D(10), hora_inicio=dt.time(7, 0), hora_fim=dt.time(17, 0))                    # qui: só relógio → 10 h − 1 de almoço
    _reg(os1, D(11), tipo_medicao="diaria", quantidade_diarias=1)                           # sex feriado: diária → pede valor do dia
    c = _conf()
    h = lambda n: _dia(c, D(n))["horas"]
    perto(h(0), 7.5, "registro por hora usa as horas trabalhadas (não as cobradas)")
    perto(_dia(c, D(0))["registros"][0]["horas_cobradas"], 9, "horas cobradas aparecem para conferência")
    perto(h(1), 0, "registro com metros não soma horas"); perto(_dia(c, D(1))["metros"], 37, "metros do dia")
    perto(h(2), 9, "diária de quarta sem horas na OS"); perto(h(3), 10, "diária com 'Considerar horas/dia' da OS"); perto(h(4), 8, "diária de sexta sem horas na OS")
    perto(h(5), 0, "diária de sábado"); igual(_dia(c, D(5))["registros"][0]["pendencia"], "valor_dia", "pendência da diária de sábado")
    perto(h(7), 0, "viagem"); igual(_dia(c, D(7))["registros"][0]["pendencia"], "informar_horas", "pendência da viagem")
    if apoio:
        perto(h(8), 4, "apoio usa as horas lançadas")
    igual(len(_dia(c, D(9))["registros"]), 0, "registro de terceiro na conferência")
    perto(h(10), 9, "registro só com relógio (07h–17h com almoço)")
    igual(_dia(c, D(11))["feriado"], "BAT feriado da cidade", "feriado cadastrado"); igual(_dia(c, D(11))["registros"][0]["pendencia"], "valor_dia", "diária em feriado")
    igual(len(c["pendencias"]), 3, "pendências que impedem fechar")
    horas = 7.5 + 9 + 10 + 8 + 9 + (4 if apoio else 0)
    EST["horas"] = horas
    perto(c["totais"]["horas"], horas, "total de horas"); perto(c["totais"]["metros"], 37, "total de metros")
    perto(c["totais"]["total"], horas * 10 + 37 * 0.5, "total da comissão (horas × R$ 10 + metros × R$ 0,50)")
    eu = [o for o in status(chamar("admin", "GET", f"{R}/operadores?mes={MES}"), 200, "lista de operadores")["operadores"] if o["colaborador_id"] == EST["col"]]
    assert eu, "o operador não aparece na lista do mês"
    perto(eu[0]["totais"]["total"], c["totais"]["total"], "total na lista igual ao da conferência"); igual(eu[0]["pendencias"], 3, "pendências na lista")


@teste("Comissões", "valor do dia zera as horas daquele dia e resolve a pendência; apagar o valor devolve as horas")
def valor_do_dia():
    D, dia = EST["D"], f"{R}/dia"
    corpo = lambda n, v: {"colaborador_id": EST["col"], "data": D(n).isoformat(), "valor": v}
    status(chamar("admin", "PUT", dia, corpo(5, "250,00")), 200, "valor do dia no sábado")
    status(chamar("admin", "PUT", dia, corpo(0, 300)), 200, "valor do dia na segunda")
    status(chamar("admin", "PUT", dia, corpo(0, -5)), 400, "valor negativo")
    c = _conf()
    igual(len(c["pendencias"]), 2, "pendências depois do valor do sábado")
    seg = _dia(c, D(0))
    perto(seg["horas"], 0, "horas pagas no dia com valor"); perto(seg["horas_nao_pagas"], 7.5, "horas riscadas (não pagas)")
    igual(seg["registros"][0]["origem"], "valor_dia", "origem do registro no dia com valor")
    perto(c["totais"]["horas"], EST["horas"] - 7.5, "total de horas sem o dia com valor"); perto(c["totais"]["valor_dias"], 550, "soma dos valores do dia")
    perto(c["totais"]["total"], (EST["horas"] - 7.5) * 10 + 37 * 0.5 + 550, "total com valores do dia")
    status(chamar("admin", "PUT", dia, corpo(0, "")), 200, "apagar o valor da segunda")
    c = _conf()
    perto(_dia(c, D(0))["horas"], 7.5, "horas voltam ao apagar o valor"); perto(c["totais"]["valor_dias"], 250, "valores do dia depois de apagar")


@teste("Comissões", "horas digitadas vencem a sugestão, resolvem a pendência da viagem e voltam à sugestão ao apagar")
def horas_digitadas():
    D = EST["D"]
    status(chamar("admin", "PUT", f"{R}/registro/{EST['viagem']}", {"horas": "6"}), 200, "horas da viagem")
    status(chamar("admin", "PUT", f"{R}/registro/{EST['hora']}", {"horas": "8,5"}), 200, "horas do registro por hora")
    status(chamar("admin", "PUT", f"{R}/registro/{EST['hora']}", {"horas": 25}), 400, "25 horas num registro")
    status(chamar("admin", "PUT", f"{R}/registro/00000000-0000-0000-0000-000000000000", {"horas": 1}), 404, "registro que não existe")
    c = _conf()
    perto(_dia(c, D(7))["horas"], 6, "viagem com horas digitadas"); igual(_dia(c, D(7))["registros"][0]["origem"], "digitado", "origem")
    perto(_dia(c, D(0))["horas"], 8.5, "digitado vence a sugestão"); perto(_dia(c, D(0))["registros"][0]["horas_sugeridas"], 7.5, "a sugestão continua visível")
    igual(len(c["pendencias"]), 1, "pendências (resta a diária do feriado)")
    perto(c["totais"]["horas"], EST["horas"] + 1 + 6, "total de horas")
    status(chamar("admin", "PUT", f"{R}/registro/{EST['hora']}", {"horas": ""}), 200, "apagar o digitado")
    perto(_dia(_conf(), D(0))["horas"], 7.5, "volta à sugestão")


@teste("Comissões", "os Logs registram quem alterou sem guardar valores; ao final os dados de teste somem")
def logs_sem_valores():
    try:
        status(chamar("admin", "PUT", f"{R}/dia", {"colaborador_id": EST["col"], "data": EST["D"](14).isoformat(), "valor": "987,65"}), 200, "valor do dia")
        linhas = sql("select row_to_json(l)::text as t from public.log_sistema l where rota like '%/rh/api/comissoes/dia%' order by em desc limit 3")
        assert linhas, "a alteração não apareceu nos Logs"
        assert not any("987" in x["t"] for x in linhas), "o valor digitado foi parar nos Logs"
        status(_marcar(False), 200, "bloquear a pessoa")
        igual(status(chamar("admin", "GET", f"{R}/eu"), 200, "eu")["pode"], False, "bloqueado deixa de entrar")
        status(chamar("admin", "GET", f"{R}/operadores?mes={MES}"), 403, "bloqueado na conferência")
    finally:
        _limpar()
