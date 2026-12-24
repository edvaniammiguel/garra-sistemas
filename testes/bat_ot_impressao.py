# Bateria — Impressão da OT: ficha de uma ou de várias OTs (16/12/2026)
import os
import uuid
from bat_base import teste, chamar, sql, status, igual, equipamento_bat, TAG

EST = {}


def _nova_ot(sufixo):
    eq = equipamento_bat("BAT-OTIMP-01")
    p = status(chamar("admin", "POST", "/manutencao/api/pedidos",
                      {"equipamento_id": eq, "descricao": "BAT-OTIMP " + TAG + " " + sufixo, "grau_urgencia": "media", "via": "pessoal"}), 200, "criar pedido")
    return status(chamar("admin", "POST", f"/manutencao/api/pedidos/{p['id']}/converter", {}), 200, "converter pedido")["id"]


@teste("Impressão da OT", "a ficha traz todas as partes da OT: tarefas, mão de obra, serviços e o pedido")
def ficha_completa():
    sql("update manutencao.ot set ativo=false where descricao like 'BAT-OTIMP %' and ativo")
    a, b = _nova_ot("troca de filtro"), _nova_ot("revisao")
    EST["a"], EST["b"] = a, b
    status(chamar("admin", "PATCH", f"/manutencao/api/ots/{a}", {"tarefas_planejado": "- Trocar filtro de ar\n- Conferir mangueiras"}), 200, "gravar tarefas")
    status(chamar("admin", "POST", f"/manutencao/api/ots/{a}/mao-obra", {"nome": "BAT Mecanico Ficticio", "horas": 2, "custo_hora": 30}), 200, "lançar mão de obra")
    status(chamar("admin", "POST", "/manutencao/api/tab/ot-outros", {"ot_id": a, "descricao": "BAT solda externa", "valor": 150}), 200, "lançar serviço externo")
    r = status(chamar("admin", "POST", "/manutencao/api/ots-impressao", {"ids": [a]}), 200, "ficha de uma OT")
    igual(len(r["itens"]), 1, "quantidade de fichas")
    f = r["itens"][0]
    assert f["ot"]["numero"].startswith("OT-"), "ficha sem número da OT"
    assert "Trocar filtro de ar" in (f["ot"].get("tarefas_planejado") or ""), "tarefas planejadas não vieram"
    assert f["ot"].get("pedido"), "pedido de origem não veio"
    assert "historico" not in f["ot"], "histórico não vai na ficha (fica nos Logs)"
    igual(len(f["mo_realizada"]["itens"]), 1, "linhas de mão de obra")
    igual(f["mo_realizada"]["itens"][0]["valor"], 60.0, "valor da mão de obra")
    igual([x["descricao"] for x in f["outros"]], ["BAT solda externa"], "serviços externos")
    for parte in ("pecas_previstas", "pecas_realizadas", "mo_prevista", "ocs", "fmp"):
        assert parte in f, "ficha sem a parte " + parte


@teste("Impressão da OT", "várias OTs saem na ordem pedida; OT que não existe é contada e não derruba as outras")
def varias_ots():
    a, b = EST["a"], EST["b"]
    r = status(chamar("admin", "POST", "/manutencao/api/ots-impressao", {"ids": [b, str(uuid.uuid4()), a, b, "nao-e-ot"]}), 200, "ficha de várias OTs")
    igual([x["ot"]["id"] for x in r["itens"]], [b, a], "ordem das fichas (sem repetir)")
    igual(r["nao_encontradas"], 2, "OTs não encontradas")


@teste("Impressão da OT", "sem OT escolhida ou acima do limite o servidor recusa com orientação")
def recusas():
    r = status(chamar("admin", "POST", "/manutencao/api/ots-impressao", {"ids": []}), 400, "nenhuma OT")
    assert "ao menos uma OT" in str(r), "mensagem sem orientação"
    r = status(chamar("admin", "POST", "/manutencao/api/ots-impressao", {"ids": [str(uuid.uuid4()) for _ in range(151)]}), 400, "acima do limite")
    assert "150" in str(r), "mensagem não diz o limite"


@teste("Impressão da OT", "quem não tem o módulo Manutenção não imprime ficha de OT")
def sem_permissao():
    status(chamar("op1", "POST", "/manutencao/api/ots-impressao", {"ids": [EST["a"]]}), 403, "operador sem Manutenção")
    sql("update manutencao.ot set ativo=false where descricao like 'BAT-OTIMP %' and ativo")


@teste("Estrutura", "Imprimir da tela de OTs abre o diálogo (escopo × tipo) e não a lista inteira")
def tela_usa_dialogo():
    tela = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manutencao", "static", "manutencao.html"), encoding="utf-8").read()
    assert "imprimir:\"imprimirDialogo('ots')\"" in tela, "barra de OTs não abre o diálogo de impressão"
    assert "mwImprimir('mod-ots'" not in tela, "barra de OTs ainda imprime a tela inteira"
    assert "mwImprimir('eq-ficha-corpo','Ordens de Trabalho')" not in tela, "botão direito da OT ainda imprime a tela inteira"
    for trecho in ("Ficha de execução", "Ficha completa", "/manutencao/api/ots-impressao", "async function imprimirOtsHTML"):
        assert trecho in tela, "tela sem " + trecho
    # a ficha de execução não pode montar coluna de valor: tudo que é R$ passa pela função V (só na completa)
    corpo = tela.split("function _impOtFicha(f, comValor){")[1].split("async function imprimirOtsHTML")[0]
    antes_custos = corpo.split("if (comValor) {")[0]
    for linha in antes_custos.splitlines():
        if "brl(" in linha and "const brl" not in linha:
            assert "V(" in linha, "valor em R$ fora da coluna protegida: " + linha.strip()[:80]


@teste("Estrutura", "as janelas abertas da OT, do objeto e do item têm o botão Imprimir, preso ao registro aberto")
def janelas_com_imprimir():
    # (18/12/2026) antes a ficha só saía pela lista; a janela aberta não imprimia a ficha do registro
    tela = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manutencao", "static", "manutencao.html"), encoding="utf-8").read()
    assert "function imprimirDialogo(mod, fixo){" in tela, "o diálogo não aceita um registro fixo"
    assert "_impFixo ? [_impFixo.id]" in tela, "a impressão não usa o registro da janela aberta"
    for trecho, onde in (('b(\'🖨 Imprimir\', "otImprimirAberta()")', "janela da OT"),
                         ('onclick="neImprimir()"', "janela do Objeto"),
                         ("imprimirDialogo('alm', { id: _pcFicha.codigo", "Ficha do Item")):
        assert trecho in tela, onde + " sem o botão Imprimir"
    # janelas abertas pelo botão direito do equipamento que não tinham o botão na barra
    assert 'onclick="janelaImprimir()">🖨' in tela, "Planos de manutenção sem o botão Imprimir"
    assert "onclick=\"imprimirDialogo(\\'otwin\\')\">🖨" in tela, "Ordens de Trabalho do objeto sem o botão Imprimir na barra"
    assert "🖨 Emitir" not in tela, "Emitir ainda usa o desenho da impressora (ele não imprime)"
    corpo = tela.split("function imprimirDialogo(mod, fixo){")[1].split("async function imprimirExecutar")[0]
    assert "!['lista','agrupado'].includes(t[0])" in corpo, "registro único ainda oferece os tipos de lista"


@teste("Estrutura", "Novo Objeto: a pasta marcada na árvore (um clique) já traz o tipo e o próximo código")
def novo_objeto_pasta_marcada():
    # (18/12/2026) com a pasta Pneus só marcada, o Novo abria sem tipo e sem código (só a pasta carregada no centro contava)
    tela = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manutencao", "static", "manutencao.html"), encoding="utf-8").read()
    assert "function _nePastaMarcada(){" in tela and "ok(_arvSel) || ok(_arvNoAtivo)" in tela, "o Novo não olha a pasta marcada"
    assert "(_nePastaMarcada() || base.sistema_codigo || '')" in tela, "o Novo não parte da pasta marcada"
    ini = tela.index("function _neTipoDoSistema(cod){"); corpo = tela[ini:tela.index("async function neExcluirFoto(){", ini)]
    assert "_eqsDoNo(cod)" in corpo and "cont[dom] * 2 > total" in corpo, "o tipo não sai dos objetos já cadastrados na pasta"


@teste("Estrutura", "Enter pula para o próximo campo: um componente só, incluído nas telas de gestão; a nota repetida na OT traz a data")
def enter_proximo_campo_e_data_da_nota():
    # (23/12/2026) padrão do sistema para janelas e formulários — nenhuma tela reimplementa a regra
    raiz = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    comp = open(os.path.join(raiz, "operacional", "static", "js", "garra-enter.js"), encoding="utf-8").read()
    for trecho in ("window.GarraEnter", "e.defaultPrevented", "data-enter", "position === 'fixed'", "hasAttribute('onkeydown')"):
        assert trecho in comp, "o componente do Enter perdeu a regra: " + trecho
    for tela in ("manutencao/static/manutencao.html", "admin/admin-app.html", "compras/static/compras.html", "rh/static/rh.html"):
        html = open(os.path.join(raiz, *tela.split("/")), encoding="utf-8").read()
        igual(html.count("/operacional/static/js/garra-enter.js?v="), 1, "inclusão do componente em " + tela)
    man = open(os.path.join(raiz, "manutencao", "static", "manutencao.html"), encoding="utf-8").read()
    assert "function otSaidaDataDaNota(){" in man and "dt.dataset.puxada" in man, "Inserir peça deixou de puxar a data da nota já lançada"
    assert 'id="tela-nova" data-enter="form"' in open(os.path.join(raiz, "compras", "static", "compras.html"), encoding="utf-8").read(), "a Nova OC perdeu a marca de formulário"
