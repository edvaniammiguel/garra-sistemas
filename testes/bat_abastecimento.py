# Bateria — ABASTECIMENTO: nota, cupom repetido, leitura fora da sequência (21/11/2026)
import datetime as dt
from bat_base import teste, chamar, sql, sql1, status, igual, equipamento_bat, TAG

EST = {}


def _limpar():
    sql("delete from operacional.abastecimentos where nota_id in (select id from operacional.abastecimento_notas where numero_cupom like 'BAT%')")
    sql("delete from operacional.abastecimento_notas where numero_cupom like 'BAT%'")


def _nota(cupom, leitura, dias, litros=100.0, itens=None):
    quando = (dt.datetime.now() - dt.timedelta(days=dias)).strftime("%d/%m/%Y 08:00")
    itens = itens or [{"equipamento_id": EST["eq"], "litros": litros, "leitura": leitura}]
    return chamar("op1", "POST", "/operacional/api/abastecimentos/nota", {
        "nota": {"numero_cupom": cupom, "fornecedor_id": EST["posto"], "data_hora": quando, "combustivel": "DIESEL_S10",
                 "litros_total": litros, "preco_litro": 6.0, "valor_total": round(litros * 6.0, 2)}, "itens": itens})


def _contador():
    return float(sql1("select coalesce(km_atual,0) as k from operacional.equipamentos where id=$1::uuid", EST["eq"])["k"])


@teste("Abastecimento", "nota grava e move o contador do equipamento")
def nota_grava():
    _limpar()
    EST["eq"] = equipamento_bat("BAT-AB-01", "km")
    sql("update operacional.equipamentos set km_atual=1000 where id=$1::uuid", EST["eq"])
    ctx = status(chamar("op1", "GET", "/operacional/api/abastecimentos/contexto"), 200, "contexto do app")
    postos = [p for p in ctx["postos"] if p["nome"].startswith("BAT POSTO")]
    if not postos:
        novo = status(chamar("admin", "POST", "/operacional/api/abastecimentos/postos", {"nome": "BAT POSTO DE TESTE"}), 200, "criar posto")
        ctx = status(chamar("op1", "GET", "/operacional/api/abastecimentos/contexto"), 200, "contexto do app")
        postos = [p for p in ctx["postos"] if p["nome"].startswith("BAT POSTO") or p["id"] == (novo or {}).get("id")]
    assert postos, "posto criado pela bateria não aparece no app"
    EST["posto"] = postos[0]["id"]
    assert any(e["id"] == EST["eq"] for e in ctx["frota"]), "equipamento da bateria não aparece no app"
    status(_nota("BAT" + TAG + "1", 1500, 3), 200, "primeira nota")
    igual(_contador(), 1500.0, "contador depois da primeira nota")
    status(_nota("BAT" + TAG + "2", 2100, 2), 200, "segunda nota")
    igual(_contador(), 2100.0, "contador depois da segunda nota")


@teste("Abastecimento", "o mesmo cupom do mesmo posto não entra duas vezes")
def cupom_repetido():
    status(_nota("BAT" + TAG + "2", 2200, 1), (400, 409), "cupom repetido")
    igual(_contador(), 2100.0, "contador depois do cupom recusado")


@teste("Abastecimento", "a mesma nota não entra de novo trocando ou apagando o posto, nem o mesmo abastecimento sem cupom")
def nota_repetida_outros_caminhos():
    # (27/11/2026) a regra antiga só barrava "mesmo posto + mesmo cupom"
    quando = (dt.datetime.now() - dt.timedelta(days=2)).strftime("%d/%m/%Y 08:00")       # a mesma data/hora da segunda nota
    corpo = lambda nota, litros=100.0: {"nota": {**nota, "data_hora": quando, "combustivel": "DIESEL_S10", "litros_total": litros,
                                                 "preco_litro": 6.0, "valor_total": round(litros * 6.0, 2)},
                                        "itens": [{"equipamento_id": EST["eq"], "litros": litros, "leitura": 2100}]}
    antes = sql1("select count(*) as n from operacional.abastecimentos where equipamento_id=$1::uuid and ativo", EST["eq"])["n"]
    r = chamar("op1", "POST", "/operacional/api/abastecimentos/nota", corpo({"numero_cupom": "BAT" + TAG + "2"}))
    status(r, 409, "mesmo cupom, dia e litros, sem posto")
    assert "já foi lançad" in str(r[1]), f"a recusa não diz que a nota já foi lançada: {r[1]}"
    status(chamar("op1", "POST", "/operacional/api/abastecimentos/nota", corpo({"numero_cupom": None, "fornecedor_id": EST["posto"]})), 409,
           "mesmo equipamento, data/hora e litros, sem cupom")
    igual(sql1("select count(*) as n from operacional.abastecimentos where equipamento_id=$1::uuid and ativo", EST["eq"])["n"], antes, "nada gravado nas recusas")
    igual(_contador(), 2100.0, "contador não mexeu")


@teste("Abastecimento", "leitura fora da sequência gera alerta e não move o contador")
def fora_da_sequencia():
    r = status(_nota("BAT" + TAG + "3", 1800, 1), 200, "nota com leitura menor que a anterior")
    igual(_contador(), 2100.0, "contador depois da leitura fora da sequência")
    reg = sql1("select a.divergencia_leitura as divergente from operacional.abastecimentos a join operacional.abastecimento_notas n on n.id=a.nota_id "
               "where n.numero_cupom=$1", "BAT" + TAG + "3")
    igual(bool(reg["divergente"]), True, "registro marcado como divergente")
    itens = r.get("itens", []) if isinstance(r, dict) else []
    assert any(i.get("divergencia_leitura") for i in itens), "a resposta ao app não marcou a leitura como divergente (é o que acende o aviso na tela)"


@teste("Abastecimento", "os litros dos itens precisam fechar com a nota")
def itens_fecham():
    itens = [{"equipamento_id": EST["eq"], "litros": 30.0, "leitura": 2300}]
    status(_nota("BAT" + TAG + "4", 2300, 0, litros=100.0, itens=itens), 400, "itens que não fecham com a nota")
    _limpar()


# (02/12/2026) Excluir abastecimento é da gestão da MANUTENÇÃO (Manutenção Desktop) ou do Painel de Gestão.
# Caso real: a gestora de manutenção, com o Painel de Gestão bloqueado, não conseguia apagar um lançamento errado.
@teste("Abastecimento", "quem tem Manutenção Desktop exclui abastecimento mesmo sem o Painel de Gestão; quem só lança pelo app não exclui")
def excluir_e_da_gestao_da_manutencao():
    from bat_base import usuario
    uid = usuario("op2")["id"]

    def permissoes(**mods):
        sql("delete from public.permissoes_colaborador where usuario_id=$1::uuid and modulo in ('manutencao','admin_master','abastecimento')", uid)
        for m, v in mods.items():
            sql("insert into public.permissoes_colaborador (usuario_id, modulo, permitido) values ($1::uuid, $2, $3)", uid, m, v)

    def novo(cupom, leitura):
        status(_nota(cupom, leitura, 0), 200, "lançar " + cupom)
        return sql1("select a.id::text as id from operacional.abastecimentos a join operacional.abastecimento_notas n on n.id=a.nota_id where n.numero_cupom=$1 and a.ativo", cupom)["id"]

    base = _contador()
    try:
        a = novo("BAT" + TAG + "X1", base + 100)
        permissoes(abastecimento=True, manutencao=False, admin_master=False)
        r = chamar("op2", "DELETE", "/operacional/api/abastecimentos/" + a)
        status(r, 403, "só com o módulo Abastecimento (app)")
        assert "manuten" in str(r[1]).lower(), "a recusa não explica que é da gestão da manutenção: " + str(r[1])
        igual(sql1("select ativo from operacional.abastecimentos where id=$1::uuid", a)["ativo"], True, "registro continua depois da recusa")
        permissoes(manutencao=True, admin_master=False)
        status(chamar("op2", "DELETE", "/operacional/api/abastecimentos/" + a), 200, "Manutenção Desktop sem Painel de Gestão")
        igual(sql1("select ativo from operacional.abastecimentos where id=$1::uuid", a)["ativo"], False, "registro excluído")
        b = novo("BAT" + TAG + "X2", base + 100)
        permissoes(manutencao=False, admin_master=True)
        status(chamar("op2", "DELETE", "/operacional/api/abastecimentos/" + b), 200, "Painel de Gestão continua excluindo")
    finally:
        sql("delete from public.permissoes_colaborador where usuario_id=$1::uuid and modulo in ('manutencao','admin_master','abastecimento')", uid)


# (14/12/2026) Postos passaram a entregar NOTA FISCAL (DANFE simplificado) no lugar do cupom. A leitura por IA só roda
# em produção; aqui se testam as travas que não dependem dela (admin/api/core/nota_posto.py), com os números de uma
# nota real e os nomes trocados por fictícios.
@teste("Abastecimento", "nota fiscal no lugar do cupom: chave de acesso não vira número, 'KM: 1' não vira leitura, tributo não vira valor")
def nota_fiscal_travas():
    import os, sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "admin", "api"))
    from core.nota_posto import limpar_leitura

    def nota(**troca):
        base = {"tipo_documento": "nfe", "posto": {"nome": "BAT AUTO POSTO LTDA", "cnpj": "00.000.000/0001-00"}, "cupom": "88",
                "data_hora": "14/12/2026 07:21", "combustivel": "OLEO DIESEL B S-500", "litros": 112.341, "preco_litro": 6.38, "valor_total": 716.73,
                "itens": [{"identificador": "RE-045", "litros": None, "leitura": None, "tipo_leitura": None}],
                "leitura_painel": {"valor": None, "tipo": None, "placa": None}, "outros_itens": [], "anotacoes": "RE-45 H:"}
        base.update(troca)
        return base

    boa = nota()
    igual(limpar_leitura(boa), [], "nota lida certo não gera aviso")
    igual((boa["cupom"], boa["tipo_documento"]), ("88", "nfe"), "número e tipo preservados")

    n = nota(cupom="3126 1205 8357 0600 0197 5500 2000 0000 8811 1520 1518")
    av = limpar_leitura(n)
    igual(n["cupom"], None, "chave de acesso de 44 dígitos não é o número da nota")
    assert av and "chave de acesso" in av[0], "faltou avisar para digitar o número da nota: " + str(av)
    n = nota(cupom="131266198408809")
    limpar_leitura(n)
    igual(n["cupom"], None, "protocolo de autorização não é o número da nota")
    n = nota(cupom="NF: 88")
    limpar_leitura(n)
    igual(n["cupom"], "88", "'NF: 88' vira 88")
    n = nota(cupom="012345", tipo_documento="cupom")
    igual((limpar_leitura(n), n["cupom"]), ([], "012345"), "cupom fiscal comum continua como veio")

    n = nota(itens=[{"identificador": "RE-045", "litros": None, "leitura": 1, "tipo_leitura": "km"}])
    av = limpar_leitura(n)
    igual(n["itens"][0]["leitura"], None, "'KM: 1' não é leitura")
    assert av and "um dígito" in av[0], "faltou pedir a leitura ao colaborador: " + str(av)
    n = nota(itens=[{"identificador": "RE-045", "litros": None, "leitura": 4520, "tipo_leitura": "horimetro"}])
    igual((limpar_leitura(n), n["itens"][0]["leitura"]), ([], 4520), "leitura de verdade é mantida")
    n = nota(leitura_painel={"valor": "0", "tipo": "km", "placa": None})
    limpar_leitura(n)
    igual(n["leitura_painel"]["valor"], None, "'KM: 0' do painel lido da nota também é descartado")

    av = limpar_leitura(nota(valor_total=256.58))
    assert av and "não fecha" in av[0], "valor de tributos no lugar do total precisa de aviso: " + str(av)
    av = limpar_leitura(nota(outros_itens=["ARLA 32 20L"]))
    assert av and "ARLA 32 20L" in av[0], "nota com outro produto precisa de aviso: " + str(av)
    n = nota(tipo_documento="boleto")
    limpar_leitura(n)
    igual(n["tipo_documento"], None, "tipo desconhecido não é inventado")
    # a instrução da leitura fala dos três documentos e das armadilhas da nota fiscal
    fonte = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "admin", "api", "routers", "abastecimentos.py"), encoding="utf-8").read()
    for trecho in ("CHAVE DE ACESSO", "EMITENTE", "DANFE SIMPLIFICADO", "'KM: 1'", "outros_itens", "tipo_documento"):
        assert trecho in fonte, "a instrução da leitura perdeu a regra sobre " + trecho



@teste("Abastecimento", "a hora digitada é horário de Brasília: grava com fuso, e o filtro por dia usa o dia de Brasília")
def hora_digitada_brasilia():
    # (18/12/2026) digitado 05:36 aparecia 02:36: a hora ia para o banco sem fuso e era lida como UTC
    dia = dt.datetime.now() - dt.timedelta(days=9)
    def lanca(cupom, hora, leitura):
        return chamar("op1", "POST", "/operacional/api/abastecimentos/nota", {
            "nota": {"numero_cupom": cupom, "fornecedor_id": EST["posto"], "data_hora": dia.strftime("%d/%m/%Y ") + hora, "combustivel": "DIESEL_S10",
                     "litros_total": 50.0, "preco_litro": 6.0, "valor_total": 300.0},
            "itens": [{"equipamento_id": EST["eq"], "litros": 50.0, "leitura": leitura}]})
    status(lanca("BAT" + TAG + "H1", "05:36", None), 200, "nota às 05:36")
    status(lanca("BAT" + TAG + "H2", "22:30", None), 200, "nota às 22:30")
    g = lambda c: sql1("""select to_char(n.data at time zone 'America/Sao_Paulo','DD/MM/YYYY HH24:MI') as br, to_char(n.data at time zone 'UTC','HH24:MI') as utc,
                                 to_char(a.data at time zone 'America/Sao_Paulo','HH24:MI') as item
                            from operacional.abastecimento_notas n join operacional.abastecimentos a on a.nota_id=n.id where n.numero_cupom=$1""", c)
    h1, h2 = g("BAT" + TAG + "H1"), g("BAT" + TAG + "H2")
    igual(h1["br"], dia.strftime("%d/%m/%Y") + " 05:36", "hora da nota em Brasília")
    igual(h1["utc"], "08:36", "gravado em UTC = digitado + 3 h")
    igual(h1["item"], "05:36", "hora do item em Brasília")
    igual(h2["br"], dia.strftime("%d/%m/%Y") + " 22:30", "nota da noite fica no dia digitado")
    # filtro por período: a nota das 22:30 (já é o dia seguinte em UTC) entra no dia de Brasília, não no seguinte
    d0, d1 = dia.strftime("%Y-%m-%d"), (dia + dt.timedelta(days=1)).strftime("%Y-%m-%d")
    lista = lambda de, ate: status(chamar("admin", "GET", f"/operacional/api/abastecimentos?equipamento_id={EST['eq']}&de={de}&ate={ate}&limite=200"), 200, "listar")
    docs = lambda r: {str(x.get("doc") or x.get("numero_cupom") or x.get("documento") or "") for x in (r if isinstance(r, list) else r.get("itens") or r.get("registros") or [])}
    no_dia, depois = docs(lista(d0, d0)), docs(lista(d1, d1))
    assert any(("BAT" + TAG + "H2") in d for d in no_dia), "a nota das 22:30 não saiu no dia digitado: " + ", ".join(sorted(no_dia))[:200]
    assert not any(("BAT" + TAG + "H2") in d for d in depois), "a nota das 22:30 saiu no dia seguinte"
    # a mesma nota, redigitada com a mesma data, continua barrada (comparação de dia em Brasília)
    status(lanca("BAT" + TAG + "H2", "22:30", None), 409, "nota repetida")
