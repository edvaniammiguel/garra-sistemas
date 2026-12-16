# Bateria — Impressão de Materiais: ficha, lista e agrupados dos itens marcados (16/12/2026)
import os
from bat_base import teste, chamar, sql, status, igual, TAG

A, B = "BAT.IMP.A" + TAG, "BAT/IMP B" + TAG      # o segundo tem barra e espaço, como os códigos migrados


@teste("Impressão de Materiais", "a ficha do item traz códigos, características, observações e o endereço no local de estoque")
def ficha_do_item():
    status(chamar("admin", "POST", "/manutencao/api/pecas", {"codigo": A, "descricao": "BAT oleo ficticio 10W40", "unidade": "UN"}), 200, "criar item A")
    status(chamar("admin", "POST", "/manutencao/api/pecas", {"codigo": B, "descricao": "BAT filtro ficticio", "unidade": "UN"}), 200, "criar item B")
    status(chamar("admin", "PATCH", "/manutencao/api/peca-ficha",
                  {"peca": A, "codigo_externo": "EXT-BAT", "observacoes": "BAT motor sintetico",
                   "caracteristicas": [{"k": "MARCA", "v": "BAT MARCA"}, {"k": "Viscosidade", "v": "10W40"}]}), 200, "completar cadastro")
    alm = status(chamar("admin", "GET", "/manutencao/api/almoxarifados"), 200, "locais")[0]["codigo"]
    status(chamar("admin", "PATCH", "/manutencao/api/estoque-meta", {"peca": A, "almoxarifado": alm, "localizacao": "BAT-01"}), 200, "endereçar")
    r = status(chamar("admin", "POST", "/manutencao/api/pecas-impressao", {"codigos": [A]}), 200, "ficha de um item")
    igual(len(r["itens"]), 1, "quantidade de itens")
    p = r["itens"][0]
    igual(p["codigo"], A, "código")
    igual(p["unidade"], "UN", "unidade")
    igual(p["codigo_externo"], "EXT-BAT", "código externo")
    igual(p["observacoes"], "BAT motor sintetico", "observações")
    igual([c["k"] for c in p["caracteristicas"]], ["MARCA", "Viscosidade"], "características")
    igual([l["localizacao"] for l in p["locais"]], ["BAT-01"], "endereço no local")
    for campo in ("classe", "familia", "subfamilia", "codigo_estruturado", "codigo_fabricante", "custo_medio", "existencia"):
        assert campo in p, "ficha sem o campo " + campo


@teste("Impressão de Materiais", "vários itens saem na ordem pedida, inclusive código com barra; o que não existe é contado")
def varios_itens():
    r = status(chamar("admin", "POST", "/manutencao/api/pecas-impressao", {"codigos": [B, "BAT-NAO-EXISTE-" + TAG, A, B]}), 200, "vários itens")
    igual([x["codigo"] for x in r["itens"]], [B, A], "ordem dos itens (sem repetir)")
    igual(r["nao_encontrados"], 1, "itens não encontrados")


@teste("Impressão de Materiais", "sem item escolhido, acima do limite ou sem o módulo Manutenção o servidor recusa")
def recusas():
    r = status(chamar("admin", "POST", "/manutencao/api/pecas-impressao", {"codigos": []}), 400, "nenhum item")
    assert "ao menos um item" in str(r), "mensagem sem orientação"
    r = status(chamar("admin", "POST", "/manutencao/api/pecas-impressao", {"codigos": ["X%d" % i for i in range(2001)]}), 400, "acima do limite")
    assert "2000" in str(r), "mensagem não diz o limite"
    status(chamar("op1", "POST", "/manutencao/api/pecas-impressao", {"codigos": [A]}), 403, "operador sem Manutenção")
    sql("update manutencao.pecas set ativo=false where codigo like 'BAT.IMP.%' or codigo like 'BAT/IMP %'")


@teste("Estrutura", "Imprimir de Objetos, OTs e Materiais abre o mesmo diálogo (escopo × tipo × destino)")
def tres_telas_mesmo_dialogo():
    tela = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manutencao", "static", "manutencao.html"), encoding="utf-8").read()
    for mod, chamada in (("Objetos", "imprimir:\"imprimirDialogo('frota')\""), ("OTs", "imprimir:\"imprimirDialogo('ots')\""), ("Materiais", "imprimir:\"imprimirMateriais()\"")):
        assert chamada in tela, "barra de " + mod + " não abre o diálogo de impressão"
    assert "imprimirDialogo('alm')" in tela and "/manutencao/api/pecas-impressao" in tela, "Materiais sem a ficha do item"
    for trecho in ("Ficha do item", "Lista simples", "Agrupados por família"):
        assert trecho in tela, "Materiais sem o tipo " + trecho
