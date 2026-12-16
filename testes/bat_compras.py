# Bateria — COMPRAS: ordem de compra, recebimento, conferência e cotação (21/11/2026)
from bat_base import teste, chamar, sql, sql1, status, igual, perto, q, Pular, TAG

EST = {}
COD = "BAT.C" + TAG


def _saldo(almox):
    linhas = status(chamar("admin", "GET", "/manutencao/api/estoque-saldos?peca_codigo=" + q(COD)), 200, "ler saldo")
    return sum(float(l["quantidade"] or 0) for l in linhas if l["almox"] == almox)


def _oc(oc_id):
    return status(chamar("admin", "GET", f"/compras/api/ocs/{oc_id}"), 200, "ler OC")


@teste("Compras", "ordem de compra nasce em rascunho, com número e valor total")
def criar_oc():
    sql("update manutencao.pecas set ativo=false where codigo like 'BAT.C%' and codigo<>$1", COD)
    fs = [l["id"] for l in sql("select id::text as id from public.fornecedores order by nome limit 2")]
    if not fs:
        raise Pular("laboratório sem fornecedor cadastrado")
    EST["forn"] = fs
    setores = status(chamar("admin", "GET", "/compras/api/setores"), 200, "setores de compra")
    alm = status(chamar("admin", "GET", "/manutencao/api/almoxarifados"), 200, "almoxarifados")
    if not setores or not alm:
        raise Pular("laboratório sem setor de compra ou sem almoxarifado")
    EST["setor"], EST["alm"] = setores[0]["codigo"], alm[0]["codigo"]
    p = status(chamar("admin", "POST", "/manutencao/api/pecas", {"codigo": COD, "descricao": "BAT correia de teste", "unidade": "UN"}), 200, "criar peça")
    EST["peca"] = p["id"]
    status(chamar("admin", "POST", "/compras/api/ocs", {"fornecedor_id": fs[0], "itens": []}), 400, "OC sem setor")
    oc = status(chamar("admin", "POST", "/compras/api/ocs", {
        "setor_codigo": EST["setor"], "fornecedor_id": fs[0], "almoxarifado_codigo": EST["alm"], "observacao": "BAT OC de teste",
        "itens": [{"peca_id": EST["peca"], "descricao": "BAT correia de teste", "quantidade": 4, "unidade": "UN", "valor_unit": 25.0}]}), 200, "criar OC")
    EST["oc"] = oc["id"]
    igual(oc["status"], "rascunho", "estado inicial da OC")
    perto(oc["valor_total"], 100.0, "valor total (4 × 25,00)")
    assert str(oc.get("numero", "")).startswith("OC-"), "OC sem número"


@teste("Compras", "OC segue solicitar → aprovar → enviar, sem pular etapa")
def caminho_da_oc():
    oc = EST["oc"]
    status(chamar("admin", "POST", f"/compras/api/ocs/{oc}/receber", {"nf_numero": "BAT", "itens": []}), (400, 409), "receber OC ainda em rascunho")
    r = status(chamar("admin", "POST", f"/compras/api/ocs/{oc}/solicitar", {}), 200, "solicitar")
    if r.get("status") != "aprovada":
        status(chamar("admin", "POST", f"/compras/api/ocs/{oc}/aprovar", {"observacao": "BAT aprovado"}), 200, "aprovar")
    igual(_oc(oc)["status"], "aprovada", "estado depois da aprovação")
    status(chamar("admin", "POST", f"/compras/api/ocs/{oc}/aprovar", {}), 400, "aprovar duas vezes")
    status(chamar("admin", "POST", f"/compras/api/ocs/{oc}/enviar", {}), 200, "enviar ao fornecedor")
    igual(_oc(oc)["status"], "enviada", "estado depois de enviar")


# (11/12/2026) UMA PORTA SÓ PARA O ESTOQUE: receber a OC e "conferir" não lançam saldo; só a Entrada por documento lança.
# A OC é a lista de conferência da entrada: a nota é comparada com o pedido e a pendência "chegou, falta a nota" é baixada.
def _entrada(numero, itens, total, oc=None, extra=None):
    corpo = {"documento_tipo": "01", "documento_numero": numero, "fornecedor_id": EST["forn"][0], "destino_tipo": "almox", "destino": EST["alm"],
             "itens": itens, "acrescimos": 0, "desconto": 0, "total_nf": total}
    if oc:
        corpo["oc_numero"] = oc
    corpo.update(extra or {})
    return chamar("admin", "POST", "/manutencao/api/entradas", corpo)


@teste("Compras", "receber a OC e 'conferir' não sobem o saldo; a nota lançada com a OC sobe uma vez só e baixa a pendência")
def receber_e_dar_entrada():
    oc = EST["oc"]
    cab = _oc(oc)
    item, numero = cab["itens"][0]["id"], cab["numero"]
    igual(cab.get("da_manutencao"), True, "OC com peça do Catálogo é da Manutenção")
    igual(cab.get("pode_receber"), True, "Master pode registrar o recebimento")
    antes = _saldo(EST["alm"])
    r = status(chamar("admin", "POST", f"/compras/api/ocs/{oc}/receber",
                      {"nf_numero": "BAT-NF-" + TAG, "itens": [{"item_id": item, "qtd_recebida": 4, "valor_unit": 25.0}]}), 200, "registrar recebimento")
    igual(r.get("status"), "recebida", "estado da OC recebida")
    igual(_saldo(EST["alm"]), antes, "saldo logo depois do recebimento (não pode subir)")
    pend = [x for x in status(chamar("admin", "GET", "/manutencao/api/recebimentos"), 200, "chegou, falta a nota") if x["oc_id"] == oc]
    assert pend, "o recebimento não apareceu em Materiais › Receber"
    rid = pend[0]["id"]
    r = status(chamar("admin", "POST", f"/manutencao/api/recebimentos/{rid}/conferir", {"quantidade": 3}), 400, "a conferência antiga não lança mais estoque")
    assert "Entrada por documento" in str(r), "a recusa não orienta para a Entrada por documento: " + str(r)
    igual(_saldo(EST["alm"]), antes, "saldo depois da conferência antiga (não pode subir)")
    # a tela puxa os itens da OC: pelo número inteiro ou só pelo final
    p = status(chamar("admin", "GET", "/manutencao/api/oc-para-entrada?numero=" + q(numero)), 200, "puxar itens da OC")
    igual(p["existe"], True, "OC encontrada")
    it = [i for i in p["itens"] if i["codigo"] == COD][0]
    igual((it["pedido"], it["lancado"], it["falta"], it["a_conferir"], it["preco"]), (4.0, 0.0, 4.0, 4.0, 25.0), "pedido, lançado, falta, a conferir e preço")
    igual(status(chamar("admin", "GET", "/manutencao/api/oc-para-entrada?numero=" + q(str(int(numero.split("-")[-1])))), 200, "achar pelo final")["numero"], numero, "OC pelo final do número")
    igual(status(chamar("admin", "GET", "/manutencao/api/oc-para-entrada?numero=OC-0000-NAOEXISTE"), 200, "OC que não existe")["existe"], False, "OC inexistente")
    # nota com 3 das 4 e preço diferente do combinado: entra, avisa e deixa 1 pendente
    r = status(_entrada("BAT-NF-" + TAG, [{"peca": COD, "quantidade": 3, "custo_unitario": 27}], 81, oc=numero), 200, "lançar a nota com a OC")
    igual(_saldo(EST["alm"]), antes + 3, "saldo depois da nota (subiu uma vez só)")
    c = r.get("oc_conferencia") or {}
    igual(c.get("oc"), numero, "conferência com a OC veio na resposta")
    ln = [l for l in c["linhas"] if l["codigo"] == COD][0]
    igual((ln["situacao"], ln["pedido"], ln["nesta_nota"], ln["falta"], ln["preco_diferente"]), ("a_menos", 4.0, 3.0, 1.0, True), "linha da conferência")
    assert c["divergencias"] >= 2, "faltou apontar a quantidade a menos e o preço diferente"
    pend = [x for x in status(chamar("admin", "GET", "/manutencao/api/recebimentos"), 200, "pendências") if x["oc_id"] == oc]
    igual([float(x["quantidade"]) for x in pend], [1.0], "sobra 1 unidade 'chegou, falta a nota'")
    igual(float(_oc(oc)["itens"][0]["qtd_recebida"]), 4.0, "a entrada não marca de novo o que o Compras já tinha marcado como recebido")
    trilha = " | ".join(h.get("observacao") or "" for h in _oc(oc)["historico"])
    assert "conferida com a OC" in trilha and "preço R$ 27.00 (OC R$ 25.00)" in trilha, "a divergência não ficou na trilha da OC: " + trilha[-300:]
    # a mesma nota de novo é barrada; com confirmação entra (a última unidade), e a pendência zera
    aviso = status(chamar("admin", "GET", "/manutencao/api/entradas/repetida?numero=" + q("BAT-NF-" + TAG) + "&fornecedor_id=" + EST["forn"][0]), 200, "consultar nota repetida")
    igual(aviso["repetida"], True, "a tela é avisada de que a nota já foi lançada")
    status(_entrada("BAT-NF-" + TAG, [{"peca": COD, "quantidade": 1, "custo_unitario": 25}], 25, oc=numero), 409, "nota repetida sem confirmar")
    igual(_saldo(EST["alm"]), antes + 3, "saldo depois da nota repetida recusada")
    r = status(_entrada("BAT-NF-" + TAG, [{"peca": COD, "quantidade": 1, "custo_unitario": 25}], 25, oc=numero, extra={"confirmar_repetida": True}), 200, "nota repetida confirmada")
    igual(_saldo(EST["alm"]), antes + 4, "saldo com o pedido completo")
    igual([l["situacao"] for l in r["oc_conferencia"]["linhas"] if l["codigo"] == COD], ["ok"], "pedido completo: sem divergência de quantidade")
    igual([x for x in status(chamar("admin", "GET", "/manutencao/api/recebimentos"), 200, "pendências") if x["oc_id"] == oc], [], "nenhuma pendência sobrando")


@teste("Compras", "nota lançada com OC ainda não recebida marca a OC como recebida; item fora do pedido é apontado")
def entrada_recebe_a_oc():
    p2 = status(chamar("admin", "POST", "/manutencao/api/pecas", {"codigo": COD + ".X", "descricao": "BAT item fora do pedido", "unidade": "UN"}), 200, "criar 2ª peça")
    oc = status(chamar("admin", "POST", "/compras/api/ocs", {
        "setor_codigo": EST["setor"], "fornecedor_id": EST["forn"][0], "almoxarifado_codigo": EST["alm"], "observacao": "BAT OC entrada direta",
        "itens": [{"peca_id": EST["peca"], "descricao": "BAT correia de teste", "quantidade": 2, "unidade": "UN", "valor_unit": 25.0}]}), 200, "criar OC 2")
    oid, numero = oc["id"], oc["numero"]
    r = status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/solicitar", {}), 200, "solicitar")
    if r.get("status") != "aprovada":
        status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/aprovar", {}), 200, "aprovar")
    status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/enviar", {}), 200, "enviar")
    antes = _saldo(EST["alm"])
    r = status(_entrada("BAT-NF2-" + TAG, [{"peca": COD, "quantidade": 2, "custo_unitario": 25}, {"peca": COD + ".X", "quantidade": 1, "custo_unitario": 5}], 55, oc=numero), 200, "lançar a nota")
    igual(_saldo(EST["alm"]), antes + 2, "saldo da peça pedida")
    c = r["oc_conferencia"]
    igual((c["status_antes"], c["status"]), ("enviada", "recebida"), "a entrada marcou a OC como recebida")
    igual(sorted((l["codigo"], l["situacao"]) for l in c["linhas"]), [(COD, "ok"), (COD + ".X", "fora_da_oc")], "linhas da conferência")
    lida = _oc(oid)
    igual((lida["status"], float(lida["itens"][0]["qtd_recebida"])), ("recebida", 2.0), "OC recebida com a quantidade da nota")
    igual([x for x in status(chamar("admin", "GET", "/manutencao/api/recebimentos"), 200, "pendências") if x["oc_id"] == oid], [], "entrada direta não cria pendência")
    status(_entrada("BAT-NF3-" + TAG, [{"peca": COD, "quantidade": 1, "custo_unitario": 25}], 25, oc="OC-0000-NAOEXISTE"), 200, "OC digitada que não existe não trava a entrada")
    sql("update manutencao.pecas set ativo=false where codigo=$1", COD + ".X")


@teste("Compras", "nota lançada sem informar a OC: Receber mostra 'já entrou' e a baixa tira da lista sem mexer no saldo")
def baixar_ja_lancadas():
    oc = status(chamar("admin", "POST", "/compras/api/ocs", {
        "setor_codigo": EST["setor"], "fornecedor_id": EST["forn"][0], "almoxarifado_codigo": EST["alm"], "observacao": "BAT OC já lançada",
        "itens": [{"peca_id": EST["peca"], "descricao": "BAT correia de teste", "quantidade": 2, "unidade": "UN", "valor_unit": 25.0}]}), 200, "criar OC 4")
    oid, numero = oc["id"], oc["numero"]
    r = status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/solicitar", {}), 200, "solicitar")
    if r.get("status") != "aprovada":
        status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/aprovar", {}), 200, "aprovar")
    status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/enviar", {}), 200, "enviar")
    nf = "BAT-NF4-" + TAG
    # a nota foi lançada com a OC digitada só pelo final e apontando para uma OC que não existe com esse final ("texto livre" antigo)
    status(_entrada(nf, [{"peca": COD, "quantidade": 2, "custo_unitario": 25}], 50), 200, "lançar a nota SEM informar a OC")
    sql("update manutencao.movimentacoes set oc_numero=$2 where documento_numero=$1", nf, str(int(numero.split("-")[-1])).zfill(4))
    item = _oc(oid)["itens"][0]["id"]
    status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/receber", {"nf_numero": nf, "itens": [{"item_id": item, "qtd_recebida": 2}]}), 200, "marcar recebida no Compras")
    antes = _saldo(EST["alm"])
    pend = [x for x in status(chamar("admin", "GET", "/manutencao/api/recebimentos"), 200, "lista Receber") if x["oc_id"] == oid]
    igual(len(pend), 1, "a pendência apareceu")
    assert pend[0].get("ja_lancada") and pend[0]["ja_lancada"]["documento"].endswith(nf), "a lista não avisou que a nota já foi lançada: " + str(pend[0].get("ja_lancada"))
    outras = [x for x in status(chamar("admin", "GET", "/manutencao/api/recebimentos"), 200, "lista Receber") if x["oc_id"] != oid and x.get("ja_lancada") and x["ja_lancada"]["documento"].endswith(nf)]
    igual(outras, [], "pendência de outra OC não é marcada por esta nota")
    r = status(chamar("admin", "POST", "/manutencao/api/recebimentos/baixar-lancadas", {"oc_id": oid}), 200, "baixar as já lançadas")
    igual((r["baixadas"], r["ficaram"]), (1, 0), "itens baixados")
    igual(_saldo(EST["alm"]), antes, "a baixa não mexe no saldo")
    igual([x for x in status(chamar("admin", "GET", "/manutencao/api/recebimentos"), 200, "lista Receber") if x["oc_id"] == oid], [], "saiu da lista")
    p = status(chamar("admin", "GET", "/manutencao/api/oc-para-entrada?numero=" + q(numero)), 200, "OC depois da baixa")
    it = [i for i in p["itens"] if i["codigo"] == COD][0]
    igual((it["lancado"], it["falta"]), (2.0, 0.0), "a entrada ficou ligada à OC (nada mais por entrar)")


@teste("Compras", "entrega em duas notas: item desmarcado no Receber fica aguardando na OC e não conta como divergência")
def entrega_em_duas_notas():
    status(chamar("admin", "POST", "/manutencao/api/pecas", {"codigo": COD + ".Y", "descricao": "BAT item da segunda nota", "unidade": "UN"}), 200, "criar 2ª peça")
    p2 = sql1("select id::text as id from manutencao.pecas where codigo=$1", COD + ".Y")["id"]
    oc = status(chamar("admin", "POST", "/compras/api/ocs", {
        "setor_codigo": EST["setor"], "fornecedor_id": EST["forn"][0], "almoxarifado_codigo": EST["alm"], "observacao": "BAT OC duas notas",
        "itens": [{"peca_id": EST["peca"], "descricao": "BAT correia de teste", "quantidade": 2, "unidade": "UN", "valor_unit": 25.0},
                  {"peca_id": p2, "descricao": "BAT item da segunda nota", "quantidade": 1, "unidade": "UN", "valor_unit": 10.0}]}), 200, "criar OC 5")
    oid, numero = oc["id"], oc["numero"]
    r = status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/solicitar", {}), 200, "solicitar")
    if r.get("status") != "aprovada":
        status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/aprovar", {}), 200, "aprovar")
    status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/enviar", {}), 200, "enviar")
    itens = _oc(oid)["itens"]
    status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/receber", {"itens": [{"item_id": i["id"], "qtd_recebida": float(i["quantidade"])} for i in itens]}), 200, "marcar recebida no Compras")
    pend = lambda: sorted(x["peca_codigo"] for x in status(chamar("admin", "GET", "/manutencao/api/recebimentos"), 200, "lista Receber") if x["oc_id"] == oid)
    igual(pend(), sorted([COD, COD + ".Y"]), "os dois itens aguardam a nota")
    # 1ª nota: só o item marcado; o outro foi desmarcado no Receber ("ainda não chegou")
    r = status(_entrada("BAT-NF5-" + TAG, [{"peca": COD, "quantidade": 2, "custo_unitario": 25}], 50, oc=numero, extra={"oc_aguardando": [COD + ".Y", COD]}), 200, "lançar a 1ª nota")
    c = r["oc_conferencia"]
    igual(sorted((l["codigo"], l["situacao"]) for l in c["linhas"]), [(COD, "ok"), (COD + ".Y", "aguardando")], "linhas da conferência")
    igual(c["divergencias"], 0, "item aguardando não é divergência")
    igual(pend(), [COD + ".Y"], "o desmarcado continua na lista da mesma OC")
    # 2ª nota: chega o que faltava
    r = status(_entrada("BAT-NF6-" + TAG, [{"peca": COD + ".Y", "quantidade": 1, "custo_unitario": 10}], 10, oc=numero), 200, "lançar a 2ª nota")
    igual([l["situacao"] for l in r["oc_conferencia"]["linhas"] if l["codigo"] == COD + ".Y"], ["ok"], "segunda nota confere")
    igual(pend(), [], "a OC saiu da lista")
    sql("update manutencao.pecas set ativo=false where codigo=$1", COD + ".Y")


@teste("Compras", "sem a marcação de 'aguardando', item da OC que faltou na nota continua apontado como 'não veio'")
def sem_marcacao_continua_nao_veio():
    status(chamar("admin", "POST", "/manutencao/api/pecas", {"codigo": COD + ".Z", "descricao": "BAT item que faltou", "unidade": "UN"}), 200, "criar peça")
    p3 = sql1("select id::text as id from manutencao.pecas where codigo=$1", COD + ".Z")["id"]
    oc = status(chamar("admin", "POST", "/compras/api/ocs", {
        "setor_codigo": EST["setor"], "fornecedor_id": EST["forn"][0], "almoxarifado_codigo": EST["alm"], "observacao": "BAT OC faltou item",
        "itens": [{"peca_id": EST["peca"], "descricao": "BAT correia de teste", "quantidade": 1, "unidade": "UN", "valor_unit": 25.0},
                  {"peca_id": p3, "descricao": "BAT item que faltou", "quantidade": 1, "unidade": "UN", "valor_unit": 10.0}]}), 200, "criar OC 6")
    oid, numero = oc["id"], oc["numero"]
    r = status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/solicitar", {}), 200, "solicitar")
    if r.get("status") != "aprovada":
        status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/aprovar", {}), 200, "aprovar")
    status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/enviar", {}), 200, "enviar")
    r = status(_entrada("BAT-NF7-" + TAG, [{"peca": COD, "quantidade": 1, "custo_unitario": 25}], 25, oc=numero), 200, "lançar a nota sem o segundo item")
    c = r["oc_conferencia"]
    igual(sorted((l["codigo"], l["situacao"]) for l in c["linhas"]), [(COD, "ok"), (COD + ".Z", "nao_veio")], "linhas da conferência")
    igual(c["divergencias"], 1, "o que faltou sem aviso é divergência")
    sql("update manutencao.pecas set ativo=false where codigo=$1", COD + ".Z")


@teste("Estrutura", "Receber mostra uma linha por ordem de compra, com os itens dentro e a marcação do que chegou")
def receber_agrupado_por_oc():
    import os
    tela = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manutencao", "static", "manutencao.html"), encoding="utf-8").read()
    corpo = tela.split("async function recebimentosJanela(st){")[1].split("function rcbAlternar")[0]
    for trecho in ('class="rcb-oc"', 'class="rcb-det"', 'class="rcb-ck"', "rcbDarEntrada(this)", "rcbRemover(this)"):
        assert trecho in corpo, "janela Receber sem " + trecho
    assert "oc_aguardando" in tela, "a Entrada não informa os itens que ainda não chegaram"
    assert "recebimentoRejeitar(" not in tela and "recebimentoDarEntrada(" not in tela, "sobrou botão por item solto"
    assert "new Set(r.map(x => x.oc_id" in tela, "o contador do menu Receber ainda conta itens em vez de OCs"


@teste("Compras", "OC da Manutenção: quem não é da Manutenção não registra o recebimento, nem tendo visão geral do Compras")
def so_manutencao_recebe():
    oc = status(chamar("admin", "POST", "/compras/api/ocs", {
        "setor_codigo": EST["setor"], "fornecedor_id": EST["forn"][0], "almoxarifado_codigo": EST["alm"], "observacao": "BAT OC permissão",
        "itens": [{"peca_id": EST["peca"], "descricao": "BAT correia de teste", "quantidade": 1, "unidade": "UN", "valor_unit": 25.0}]}), 200, "criar OC 3")
    oid = oc["id"]
    r = status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/solicitar", {}), 200, "solicitar")
    if r.get("status") != "aprovada":
        status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/aprovar", {}), 200, "aprovar")
    status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/enviar", {}), 200, "enviar")
    item = _oc(oid)["itens"][0]["id"]
    from bat_base import usuario
    uid = usuario("op1")["id"]
    marcas = ("compras_solicitar", "compras_ver_todas")
    try:
        for m in marcas:
            sql("""insert into public.permissoes_colaborador (usuario_id, modulo, permitido) values ($1::uuid,$2,true)
                   on conflict (usuario_id, modulo) do update set permitido=true""", uid, m)
        sql("delete from public.permissoes_colaborador where usuario_id=$1::uuid and modulo='manutencao'", uid)
        vista = status(chamar("op1", "GET", f"/compras/api/ocs/{oid}"), 200, "quem tem visão geral enxerga a OC")
        igual((vista["da_manutencao"], vista["pode_receber"]), (True, False), "a tela recebe o aviso para desativar o botão")
        r = status(chamar("op1", "POST", f"/compras/api/ocs/{oid}/receber", {"itens": [{"item_id": item, "qtd_recebida": 1}]}), 403, "receber sem ser da Manutenção")
        assert "Manutenção" in str(r), "a recusa não explica o motivo: " + str(r)
        igual(_oc(oid)["status"], "enviada", "a OC continua aguardando")
    finally:
        sql("delete from public.permissoes_colaborador where usuario_id=$1::uuid and modulo = any($2::text[])", uid, list(marcas))
    status(chamar("admin", "POST", f"/compras/api/ocs/{oid}/cancelar", {"motivo": "BAT limpeza"}), 200, "cancelar a OC de teste")


@teste("Compras", "cotação com dois fornecedores: preços gravados e preço negativo recusado")
def cotacao():
    if len(EST["forn"]) < 2:
        raise Pular("laboratório com menos de dois fornecedores")
    c = status(chamar("admin", "POST", "/compras/api/cotacoes", {
        "setor_codigo": EST["setor"], "observacao": "BAT cotação de teste", "fornecedores": EST["forn"],
        "itens": [{"peca_id": EST["peca"], "descricao": "BAT correia de teste", "quantidade": 2, "unidade": "UN"}]}), 200, "criar cotação")
    cid = c["id"]
    assert str(c.get("numero", "")).startswith("COT-"), "cotação sem número"
    igual(len(c["itens"]), 1, "itens da cotação")
    for campo in ("ot_id", "equipamento_id", "cotacao_origem_id", "pendencia_id"):
        igual(c.get(campo), None, f"cotação sem vínculo: {campo} vazio de verdade (não o texto 'None')")
    igual(len(c["fornecedores"]), 2, "fornecedores da cotação")
    item = c["itens"][0]["id"]
    status(chamar("admin", "POST", f"/compras/api/cotacoes/{cid}/enviar", {}), 200, "enviar cotação")
    for cf, preco in zip(c["fornecedores"], (30.0, 22.0)):
        status(chamar("admin", "PUT", f"/compras/api/cotacoes/{cid}/fornecedores/{cf['id']}",
                      {"precos": [{"item_id": item, "preco_unit": preco}]}), 200, "lançar preço do fornecedor")
    status(chamar("admin", "PUT", f"/compras/api/cotacoes/{cid}/fornecedores/{c['fornecedores'][0]['id']}",
                  {"precos": [{"item_id": item, "preco_unit": -5}]}), 400, "preço negativo")
    lida = status(chamar("admin", "GET", f"/compras/api/cotacoes/{cid}"), 200, "ler cotação")
    precos = sorted(float(p["preco_unit"]) for p in lida.get("precos", []) if p.get("preco_unit") is not None)
    igual(precos, [22.0, 30.0], "preços gravados")
    EST["cot"] = cid
    sql("update compras.cotacoes set ativo=false where observacao like 'BAT cotação%' and id<>$1::uuid", cid)
