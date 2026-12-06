# Bateria — RH › EPI E UNIFORME (05/12/2026). Etapa 1: permissão por pessoa, itens, exigência por cargo (B/E),
# entrega em folhas numeradas, devolução (M.E.R 3) e a regra "só quem registrou exclui".
# Etapa 2: Painel de EPI (com Excel), folha assinada anexada e o que devolver no desligamento.
# Dados 100% fictícios (nomes "BAT EPI …"), criados e apagados aqui.
import datetime as dt
from bat_base import teste, chamar, sql, sql1, status, igual, usuario, TAG, HOJE

R = "/rh/api/epi"
CARGO = "BATEPI"
EST = {}


def _limpar():
    for c in sql("select id from rh.colaboradores where nome like 'BAT EPI %'"):
        sql("delete from rh.epi_entregas where colaborador_id=$1", c["id"])
        sql("delete from rh.epi_tamanhos where colaborador_id=$1", c["id"])
        sql("delete from rh.colaboradores where id=$1", c["id"])
    sql("delete from rh.epi_itens where nome like 'BAT EPI %'")
    sql("delete from rh.cargos where codigo=$1", CARGO)
    sql("delete from public.permissoes_colaborador where modulo='rh_epi' and usuario_id in ($1::uuid, $2::uuid)", usuario("op1")["id"], usuario("op2")["id"])


def _montar():
    status(chamar("admin", "GET", f"{R}/itens"), 200, "cria as tabelas")
    _limpar()
    sql("insert into rh.cargos (codigo, nome, ativo) values ($1, 'BAT EPI OPERADOR', true)", CARGO)
    col = lambda nome, sit="ativo": sql1("insert into rh.colaboradores (nome, situacao, cargo_codigo, ativo) values ($1, $2, $3, true) returning id::text as id", nome, sit, CARGO)["id"]
    EST["col"], EST["deslig"] = col("BAT EPI Fulano " + TAG), col("BAT EPI Desligado " + TAG, "desligado")
    item = lambda **c: status(chamar("admin", "POST", f"{R}/itens", c), 200, "item " + c["nome"])["id"]
    EST["botina"] = item(nome="BAT EPI Botina " + TAG, tipo="EPI", ca="12345", unidade="PAR")
    EST["luva"] = item(nome="BAT EPI Luva " + TAG, tipo="EPI", ca="54321", unidade="PAR", troca_meses=6)
    EST["mascara"] = item(nome="BAT EPI Mascara " + TAG, tipo="EPI", ca="999", unidade="UNID")
    EST["camisa"] = item(nome="BAT EPI Camisa " + TAG, tipo="UNIFORME", unidade="UNID")
    marcar = lambda i, cl: status(chamar("admin", "PUT", f"{R}/exigencias/{CARGO}", {"item_id": EST[i], "classe": cl}), 200, "exigência " + i)
    marcar("botina", "B"); marcar("luva", "B"); marcar("mascara", "E")


def _ficha(papel="admin"):
    return status(chamar(papel, "GET", f"{R}/colaborador/{EST['col']}"), 200, "ficha de EPI")


def _exig(f, item):
    return [x for x in f["exigidos"] if x["item_id"] == EST[item]][0]


def _entregar(papel, itens, data=None, col=None):
    return chamar(papel, "POST", f"{R}/colaborador/{col or EST['col']}/entregas", {"data": (data or HOJE).isoformat(), "itens": itens})


@teste("EPI", "permissão por pessoa: sem marcação não entra; marcado entrega mas não parametriza nem abre as fichas do RH")
def permissao():
    _montar()
    op = usuario("op1")["id"]
    try:
        for met, rota, corpo in (("GET", f"{R}/itens", None), ("GET", f"{R}/colaboradores", None), ("GET", f"{R}/colaborador/{EST['col']}", None),
                                 ("POST", f"{R}/colaborador/{EST['col']}/entregas", {"data": HOJE.isoformat(), "itens": []})):
            status(chamar("op1", met, rota, corpo), 403, "sem marcação: " + rota)
        igual(status(chamar("op1", "GET", f"{R}/eu"), 200, "eu")["pode"], False, "sem marcação não pode")
        status(chamar("op1", "GET", "/rh/api/eu"), 403, "página do RH fechada para quem não tem nada")
        status(chamar("admin", "POST", f"/permissoes/usuario/{op}", {"rh_epi": True}), 200, "marcar a pessoa")
        igual(status(chamar("op1", "GET", f"{R}/eu"), 200, "eu"), {"pode": True, "rh": False}, "marcado pode entregar, sem RH completo")
        eu = status(chamar("op1", "GET", "/rh/api/eu"), 200, "página do RH abre")
        igual((eu["pode_rh"], eu["pode_ver"], eu["pode_epi"]), (False, False, True), "só a entrega de EPI")
        lista = status(chamar("op1", "GET", f"{R}/colaboradores"), 200, "lista enxuta")
        eu_col = [c for c in lista if c["id"] == EST["col"]][0]
        igual(sorted(eu_col), ["cargo_nome", "id", "nome", "pendentes"], "lista sem dado pessoal")
        igual(any(c["id"] == EST["deslig"] for c in lista), False, "desligado não aparece")
        igual(sorted(_ficha("op1")["colaborador"]), ["cargo_nome", "data_admissao", "data_desligamento", "id", "nome", "situacao"], "ficha de EPI sem CPF, telefone ou custo")
        status(chamar("op1", "GET", "/rh/api/colaboradores"), 403, "fichas do RH continuam fechadas")
        status(chamar("op1", "GET", f"/rh/api/colaboradores/{EST['col']}"), 403, "ficha completa fechada")
        status(chamar("op1", "POST", f"{R}/itens", {"nome": "BAT EPI indevido", "tipo": "UNIFORME"}), 403, "não cadastra item")
        status(chamar("op1", "PUT", f"{R}/exigencias/{CARGO}", {"item_id": EST["botina"], "classe": ""}), 403, "não mexe na exigência")
        status(chamar("op1", "PUT", f"{R}/folha-config", {"empresa": "BAT X Ltda", "cidade": "BAT, MG"}), 403, "não mexe na folha")
        status(chamar("op1", "GET", f"{R}/exigencias"), 403, "não lê a grade de parametrização")
    finally:
        _limpar()


@teste("EPI", "itens: EPI exige CA, uniforme não; nome repetido e prazo fora da faixa são recusados; item entregue fica inativo em vez de sumir")
def itens():
    _montar()
    try:
        post = lambda **c: chamar("admin", "POST", f"{R}/itens", c)
        status(post(nome="BAT EPI Sem CA", tipo="EPI"), 400, "EPI sem CA")
        status(post(nome="BAT EPI Botina " + TAG, tipo="EPI", ca="1"), 400, "nome repetido")
        status(post(nome="BAT EPI Prazo", tipo="UNIFORME", troca_meses=0), 400, "prazo zero")
        status(post(nome="BAT EPI Prazo", tipo="UNIFORME", troca_meses="abc"), 400, "prazo não numérico")
        status(post(nome="BAT EPI Tipo", tipo="FERRAMENTA"), 400, "tipo inválido")
        u = status(post(nome="BAT EPI Calca " + TAG, tipo="UNIFORME", ca="777"), 200, "uniforme")
        igual(u["ca"], "", "uniforme não guarda CA")
        igual(status(chamar("admin", "DELETE", f"{R}/itens/{u['id']}"), 200, "excluir sem uso")["inativado"], False, "sem entrega: apagado")
        status(_entregar("admin", [{"item_id": EST["mascara"], "quantidade": 2, "mer": 4}]), 200, "entrega")
        igual(status(chamar("admin", "DELETE", f"{R}/itens/{EST['mascara']}"), 200, "excluir com uso")["inativado"], True, "com entrega: inativado")
        igual(sql1("select ativo from rh.epi_itens where id=$1::uuid", EST["mascara"])["ativo"], False, "continua no banco, inativo")
        status(_entregar("admin", [{"item_id": EST["mascara"], "quantidade": 1, "mer": 1}]), 400, "item inativo não se entrega")
    finally:
        _limpar()


@teste("EPI", "situação: básico sem entrega é pendência; entregue fica em dia; com prazo de troca vence; específico nunca é pendência")
def situacao():
    _montar()
    try:
        f = _ficha()
        igual((_exig(f, "botina")["situacao"], _exig(f, "luva")["situacao"], _exig(f, "mascara")["situacao"]), ("nunca", "nunca", "eventual"), "antes de entregar")
        pend = lambda: [c for c in status(chamar("admin", "GET", f"{R}/colaboradores"), 200, "lista") if c["id"] == EST["col"]][0]["pendentes"]
        igual(pend(), 2, "duas pendências na lista")
        igual(sum(1 for x in f["exigidos"] if x["item_id"] == EST["camisa"]), 0, "item não marcado para o cargo não é exigido")
        velha = HOJE - dt.timedelta(days=200)        # luva tem troca a cada 6 meses: entrega de 200 dias atrás já venceu
        status(_entregar("admin", [{"item_id": EST["botina"], "quantidade": 1, "mer": 4}, {"item_id": EST["luva"], "quantidade": 1, "mer": 4}], velha), 200, "entrega antiga")
        f = _ficha()
        igual((_exig(f, "botina")["situacao"], _exig(f, "botina")["proxima"]), ("em_dia", None), "sem prazo: em dia, sem próxima troca")
        igual(_exig(f, "luva")["situacao"], "vencido", "com prazo de 6 meses: vencido")
        igual(pend(), 1, "uma pendência")
        status(_entregar("admin", [{"item_id": EST["luva"], "quantidade": 1, "mer": 1}]), 200, "troca hoje")
        igual(_exig(_ficha(), "luva")["situacao"], "em_dia", "trocou: em dia")
        igual(pend(), 0, "sem pendência")
        status(chamar("admin", "PUT", f"{R}/exigencias/{CARGO}", {"item_id": EST["botina"], "classe": "X"}), 400, "classificação inválida")
        status(chamar("admin", "PUT", f"{R}/exigencias/{CARGO}", {"item_id": EST["botina"], "classe": ""}), 200, "tirar a exigência")
        igual(sum(1 for x in _ficha()["exigidos"] if x["item_id"] == EST["botina"]), 0, "saiu dos exigidos")
    finally:
        _limpar()


@teste("EPI", "entrega: recusa data futura, M.E.R 3, quantidade zero, item repetido e colaborador desligado; cada entrega é uma folha numerada")
def entrega():
    _montar()
    try:
        um = [{"item_id": EST["botina"], "quantidade": 1, "mer": 4, "tamanho": "41"}]
        status(_entregar("admin", um, HOJE + dt.timedelta(days=1)), 400, "data futura")
        status(_entregar("admin", [{"item_id": EST["botina"], "quantidade": 1, "mer": 3}]), 400, "M.E.R 3 é devolução, não entrega")
        status(_entregar("admin", [{"item_id": EST["botina"], "quantidade": 0, "mer": 4}]), 400, "quantidade zero")
        status(_entregar("admin", um + um), 400, "item repetido")
        status(_entregar("admin", []), 400, "sem item")
        status(_entregar("admin", um, col=EST["deslig"]), 400, "desligado")
        f1 = status(_entregar("admin", um), 200, "primeira entrega")["folha"]
        f2 = status(_entregar("admin", [{"item_id": EST["camisa"], "quantidade": "2,0", "mer": 4}]), 200, "segunda entrega")["folha"]
        igual((f1, f2), (1, 2), "folhas numeradas por colaborador")
        ent = _ficha()["entregas"]
        igual(len(ent), 2, "duas entregas na ficha")
        bot = [e for e in ent if e["folha"] == 1][0]["itens"][0]
        igual((bot["ca"], bot["unidade"], bot["classe"], bot["tamanho"], bot["mer"]), ("12345", "PAR", "B", "41", 4), "linha guarda CA, unidade, classe do cargo e tamanho do dia")
        cam = [e for e in ent if e["folha"] == 2][0]["itens"][0]
        igual((cam["quantidade"], cam["classe"], cam["ca"]), (2.0, "", ""), "uniforme fora da exigência: sem classe e sem CA")
        igual(sorted(_ficha()["folha"]), ["cidade", "empresa"], "dados da folha impressa vêm junto")
        status(chamar("admin", "PUT", f"{R}/colaborador/{EST['col']}/tamanhos", {"calcado": "41", "camisa": "G"}), 200, "tamanhos")
        igual(_ficha()["tamanhos"], {"calcado": "41", "camisa": "G", "calca": "", "luva": ""}, "tamanhos gravados")
    finally:
        _limpar()


@teste("EPI", "só quem registrou exclui a entrega ou desfaz a devolução; devolução não pode ser antes da entrega nem futura")
def so_quem_registrou():
    _montar()
    try:
        status(chamar("admin", "POST", f"/permissoes/usuario/{usuario('op1')['id']}", {"rh_epi": True}), 200, "marcar op1")
        ontem = HOJE - dt.timedelta(days=1)
        eid = status(_entregar("op1", [{"item_id": EST["botina"], "quantidade": 1, "mer": 4}], ontem), 200, "op1 registra")["id"]
        status(chamar("admin", "DELETE", f"{R}/entregas/{eid}"), 403, "outra pessoa (mesmo Master) não exclui")
        f = _ficha("admin"); igual(f["entregas"][0]["minha"], False, "para o Master a entrega não é dele")
        lid = f["entregas"][0]["itens"][0]["id"]
        dev = lambda papel, d: chamar(papel, "POST", f"{R}/entrega-itens/{lid}/devolucao", {"data": d.isoformat() if d else None})
        status(dev("admin", ontem - dt.timedelta(days=1)), 400, "devolução antes da entrega")
        status(dev("admin", HOJE + dt.timedelta(days=1)), 400, "devolução futura")
        status(dev("admin", HOJE), 200, "Master registra a devolução")
        status(dev("admin", HOJE), 400, "devolução em dobro")
        igual(_ficha("op1")["entregas"][0]["itens"][0]["data_devolucao"], HOJE.isoformat(), "data da devolução na linha")
        status(chamar("op1", "DELETE", f"{R}/entregas/{eid}"), 400, "entrega com devolução não se exclui")
        status(dev("op1", None), 403, "quem não registrou a devolução não desfaz")
        status(dev("admin", None), 200, "quem registrou desfaz")
        status(chamar("op1", "DELETE", f"{R}/entregas/{eid}"), 200, "quem registrou exclui")
        igual(_ficha()["entregas"], [], "entrega excluída")
    finally:
        _limpar()


@teste("EPI", "telas: a página do RH tem a aba, os três tópicos de Parametrizar e a folha no modelo da ficha (M.E.R e termo)")
def telas():
    import os
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ler = lambda *p: open(os.path.join(raiz, *p), encoding="utf-8").read()
    h, j = ler("rh", "static", "rh.html"), ler("operacional", "static", "js", "rh-epi.js")
    for trecho in ("rh-epi.js", "['epi', 'EPI e uniforme', 'epi']", 'data-p="epiitens"', 'data-p="epiexig"', 'data-p="epifolha"', 'id="t-epi"', "RhEpi.entregador("):
        igual(trecho in h, True, "rh.html tem " + trecho)
    for trecho in ("TERMO DE RESPONSABILIDADE", "1, SUBSTITUIÇÃO POR DANO JUSTIFICADO", "2, SUBSTITUIÇÃO POR DANO PRÓPRIO OU PERDA", "3, DEVOLUÇÃO / DEMISSÃO / MUDANÇA DE FUNÇÃO",
                   "4, PRIMEIRA ENTREGA / ADMISSÃO", "ASSINATURA DO COLABORADOR", "RESPONSÁVEL PELA ENTREGA", "size:A4 landscape"):
        igual(trecho in j, True, "a folha tem " + trecho)
    igual("R$" in j or "custo" in j.lower() or "valor_" in j, False, "nenhum valor em reais na tela de EPI")
    for arq, cam in (("admin-app.html", ("admin",)), ("mobile.html", ("operacional", "static"))):
        igual("'rh_epi'" in ler(*cam, arq), True, arq + " abre o RH para quem tem rh_epi")


@teste("EPI", "primeira abertura: duas chamadas ao mesmo tempo não derrubam a criação das tabelas (erro visto em produção em 05/12)")
def tabelas_em_paralelo():
    from concurrent.futures import ThreadPoolExecutor
    # deixa o servidor "sem saber" que as tabelas existem não é possível daqui; o que se garante é que 8 chamadas juntas respondem todas
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda _: chamar("admin", "GET", f"{R}/itens")[0], range(8)))
    igual(res, [200] * 8, "oito chamadas simultâneas")


# ── Etapa 2 (05/12/2026): Painel de EPI, folha assinada e o que devolver no desligamento ──────────────────────────
@teste("EPI", "painel: pendências dos básicos, necessidade de compra e folhas sem assinatura; só RH completo; Excel sai com as 4 abas")
def painel():
    _montar()
    try:
        status(chamar("admin", "POST", f"/permissoes/usuario/{usuario('op1')['id']}", {"rh_epi": True}), 200, "marcar op1")
        status(chamar("op1", "GET", f"{R}/painel"), 403, "quem só entrega não abre o painel")
        status(chamar("op1", "GET", f"{R}/painel.xlsx"), 403, "nem o Excel")
        meu = lambda p, chave: [x for x in p[chave] if x.get("colaborador_id") == EST["col"]]
        p = status(chamar("admin", "GET", f"{R}/painel"), 200, "painel")
        igual(sorted((x["item"], x["situacao"]) for x in meu(p, "pendencias")),
              sorted([("BAT EPI Botina " + TAG, "nunca"), ("BAT EPI Luva " + TAG, "nunca")]), "dois básicos nunca entregues; o específico não entra")
        igual(any(x["colaborador_id"] == EST["deslig"] for x in p["pendencias"]), False, "desligado não gera pendência")
        compra = {x["item"]: x for x in p["compra"]}
        igual((compra["BAT EPI Botina " + TAG]["pendentes"], compra["BAT EPI Luva " + TAG]["pendentes"]), (1, 1), "necessidade: 1 botina e 1 luva")
        velha = HOJE - dt.timedelta(days=170)        # luva troca a cada 6 meses: entregue há 170 dias, vence nos próximos 30
        eid = status(_entregar("op1", [{"item_id": EST["botina"], "quantidade": 1, "mer": 4}, {"item_id": EST["luva"], "quantidade": 1, "mer": 4}], velha), 200, "entrega")["id"]
        p = status(chamar("admin", "GET", f"{R}/painel?de={velha.isoformat()}&ate={HOJE.isoformat()}"), 200, "painel depois")
        igual([(x["item"], x["situacao"]) for x in meu(p, "pendencias")], [("BAT EPI Luva " + TAG, "vence")], "só a luva, que troca em até 30 dias")
        luva = {x["item"]: x for x in p["compra"]}["BAT EPI Luva " + TAG]
        igual((luva["pendentes"], luva["a_vencer"]), (0, 1), "necessidade passa para a coluna dos próximos 30 dias")
        sem = [x for x in p["sem_folha"] if x["entrega_id"] == eid]
        igual((len(sem), sem[0]["itens"], sem[0]["dias"]), (1, 2, 170), "a entrega aparece como folha sem assinatura")
        igual(sum(1 for x in p["entregas"] if x["nome"].startswith("BAT EPI Fulano")), 2, "duas linhas nas entregas do período")
        fora = status(chamar("admin", "GET", f"{R}/painel?de={HOJE.isoformat()}&ate={HOJE.isoformat()}"), 200, "período sem a entrega")
        igual(sum(1 for x in fora["entregas"] if x["nome"].startswith("BAT EPI Fulano")), 0, "fora do período não aparece")
        status(chamar("admin", "GET", f"{R}/painel?de={HOJE.isoformat()}&ate={velha.isoformat()}"), 400, "datas invertidas")
        import io, urllib.request, openpyxl
        from bat_base import URL, token
        r = urllib.request.urlopen(urllib.request.Request(URL + f"{R}/painel.xlsx?de={velha.isoformat()}&ate={HOJE.isoformat()}", headers={"Authorization": "Bearer " + token("admin")}), timeout=30)
        wb = openpyxl.load_workbook(io.BytesIO(r.read()))
        igual(wb.sheetnames, ["Pendências", "Necessidade", "Folhas sem assinatura", "Entregas"], "abas do Excel")
        igual(any((ln[1] or "").startswith("BAT EPI Fulano") for ln in wb["Entregas"].iter_rows(min_row=4, values_only=True)), True, "a entrega está no Excel")
    finally:
        _limpar()


@teste("EPI", "folha assinada: entrega com a folha anexada não se exclui; trocar ou tirar o anexo é só do RH completo; desligamento lista o que devolver")
def folha_assinada_e_desligamento():
    _montar()
    try:
        status(chamar("admin", "POST", f"/permissoes/usuario/{usuario('op1')['id']}", {"rh_epi": True}), 200, "marcar op1")
        ontem = HOJE - dt.timedelta(days=1)
        e1 = status(_entregar("op1", [{"item_id": EST["botina"], "quantidade": 1, "mer": 4}, {"item_id": EST["camisa"], "quantidade": 2, "mer": 4}], ontem), 200, "entrega 1")["id"]
        e2 = status(_entregar("op1", [{"item_id": EST["botina"], "quantidade": 1, "mer": 1}]), 200, "troca da botina")["id"]
        f = _ficha("op1"); igual([e["assinada"] for e in f["entregas"]], [False, False], "nascem sem a folha assinada")
        status(chamar("op1", "GET", f"{R}/entregas/{e1}/folha"), 404, "sem folha anexada não há o que abrir")
        # o envio do arquivo depende do armazenamento (fora do laboratório); a regra é conferida gravando o vínculo direto
        sql("update rh.epi_entregas set folha_path='garra-rh:bat/folha.pdf', folha_nome='folha.pdf', folha_em=now(), folha_por='BAT' where id=$1::uuid", e1)
        igual([e["assinada"] for e in _ficha("op1")["entregas"] if e["id"] == e1], [True], "a ficha mostra a folha anexada")
        status(chamar("op1", "DELETE", f"{R}/entregas/{e1}"), 400, "entrega com folha assinada não se exclui, nem por quem registrou")
        status(chamar("op1", "DELETE", f"{R}/entregas/{e1}/folha"), 403, "quem só entrega não tira o anexo")
        status(chamar("admin", "DELETE", f"{R}/entregas/{e1}/folha"), 200, "RH completo tira o anexo")
        igual(sql1("select folha_path from rh.epi_entregas where id=$1::uuid", e1)["folha_path"], None, "vínculo removido")
        # desligamento: o último de cada item, sem devolução
        d = status(chamar("admin", "GET", f"/rh/api/colaboradores/{EST['col']}/desligamento"), 200, "prévia do desligamento")
        igual(sorted((x["descricao"], x["quantidade"], x["data"]) for x in d["epi"]),
              sorted([("BAT EPI Botina " + TAG, 1.0, HOJE.isoformat()), ("BAT EPI Camisa " + TAG, 2.0, ontem.isoformat())]), "a botina trocada conta uma vez só (a última)")
        lid = [i["id"] for e in _ficha()["entregas"] if e["id"] == e2 for i in e["itens"]][0]
        status(chamar("admin", "POST", f"{R}/entrega-itens/{lid}/devolucao", {"data": HOJE.isoformat()}), 200, "devolve a botina")
        d = status(chamar("admin", "GET", f"/rh/api/colaboradores/{EST['col']}/desligamento"), 200, "prévia depois da devolução")
        igual([x["descricao"] for x in d["epi"]], ["BAT EPI Camisa " + TAG], "devolvido sai da lista")
    finally:
        _limpar()
