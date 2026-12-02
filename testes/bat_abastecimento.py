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
