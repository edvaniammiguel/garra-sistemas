# Bateria — MONTAGEM SEMPRE COM REGISTRO E COM PARTIDA (18/12/2026)
# Pneus apareciam no desenho do caminhão e nunca contavam km. Cada cenário abaixo é um dos furos fechados.
from bat_base import teste, chamar, sql, sql1, status, igual, perto, equipamento_bat

EST = {}
CAM, PRA, P1, P2, P3, P4 = "BAT-MP-CAM", "BAT-MP-PRANCHA", "BAT-MP-P1", "BAT-MP-P2", "BAT-MP-P3", "BAT-MP-P4"


def _sub(k):
    return status(chamar("admin", "GET", f"/manutencao/api/equipamentos/{EST[k]}/subsistemas"), 200, "abrir subsistemas de " + k)


def _montagens(k):
    return sql("select leitura_pai_montagem as partida, data_desmontagem as saiu, observacao from manutencao.montagens where equipamento_id=$1::uuid order by data_montagem", EST[k])


def _km(v, k="cam"):
    sql("update operacional.equipamentos set km_atual=$1 where id=$2::uuid", v, EST[k])


def _limpar():
    for k in ("cam", "pra", "p1", "p2", "p3", "p4"):
        sql("delete from manutencao.montagens where equipamento_id=$1::uuid or pai_id=$1::uuid", EST[k])
        sql("delete from operacional.abastecimentos where equipamento_id=$1::uuid", EST[k])
    for k in ("p1", "p2", "p3", "p4"):
        sql("update operacional.equipamentos set equipamento_pai=null, posicao=null, categoria='componente', km_atual=null, horimetro_atual=null where id=$1::uuid", EST[k])
    sql("update operacional.equipamentos set categoria='caminhao', medicao='km', km_atual=null, horimetro_atual=null, equipamento_pai=null where id=$1::uuid", EST["cam"])
    sql("update operacional.equipamentos set categoria='prancha', medicao='km', km_atual=null, horimetro_atual=null, equipamento_pai=null where id=$1::uuid", EST["pra"])


@teste("Montagem e partida", "Pai gravado pela ficha do objeto cria o registro de montagem com a leitura do dia, e o rodado conta")
def pai_pela_ficha():
    EST["cam"], EST["pra"] = equipamento_bat(CAM), equipamento_bat(PRA)
    for k, c in (("p1", P1), ("p2", P2), ("p3", P3), ("p4", P4)):
        EST[k] = equipamento_bat(c)
    _sub("cam"); _limpar()
    _km(134798)
    status(chamar("admin", "PATCH", f"/manutencao/api/equipamentos/{EST['p1']}/ficha", {"equipamento_pai": EST["cam"], "posicao": "Dianteiro direito"}), 200, "gravar o Pai pela ficha")
    m = _montagens("p1")
    igual(len(m), 1, "registros de montagem criados pela ficha")
    perto(float(m[0]["partida"]), 134798, "partida = leitura do caminhão no dia")
    _km(149338)
    r = _sub("p1")
    perto(r["vida_acumulada"], 14540, "rodado do pneu (149338 − 134798)")
    igual(r["aguardando_leitura"], False, "não está aguardando leitura")
    # tirar o Pai pela ficha fecha o período com a leitura do dia
    status(chamar("admin", "PATCH", f"/manutencao/api/equipamentos/{EST['p1']}/ficha", {"equipamento_pai": None, "posicao": None}), 200, "tirar o Pai pela ficha")
    m = _montagens("p1")
    assert m[0]["saiu"] is not None, "o período não foi fechado ao tirar o Pai"
    perto(_sub("p1")["vida_acumulada"], 14540, "vida depois de sair do caminhão")


@teste("Montagem e partida", "vínculo que já existia sem registro ganha o registro sozinho e passa a contar dali")
def vinculo_sem_registro():
    _km(150000)
    sql("update operacional.equipamentos set equipamento_pai=$1::uuid, posicao='Pneu dianteiro esquerdo' where id=$2::uuid", EST["cam"], EST["p2"])
    igual(len(_montagens("p2")), 0, "começa sem registro (como os pneus antigos)")
    r = _sub("p2")
    m = _montagens("p2")
    igual(len(m), 1, "registro criado ao abrir a janela")
    perto(float(m[0]["partida"]), 150000, "partida = leitura atual do caminhão")
    assert "sem registro de montagem" in (m[0]["observacao"] or ""), "o registro automático não explica de onde veio"
    igual(len(r["historico"]), 1, "histórico já aparece na janela")
    _km(150800)
    perto(_sub("p2")["vida_acumulada"], 800, "rodado depois do registro")
    _sub("p2")
    igual(len(_montagens("p2")), 1, "abrir de novo não duplica o registro")


@teste("Montagem e partida", "equipamento sem leitura na montagem: o pneu aguarda e conta a partir da primeira leitura que chegar")
def sem_leitura_na_montagem():
    _limpar()
    for vazio in (None, 0):
        sql("delete from manutencao.montagens where equipamento_id=$1::uuid", EST["p3"])
        sql("delete from operacional.abastecimentos where equipamento_id=$1::uuid", EST["cam"])
        sql("update operacional.equipamentos set equipamento_pai=null, posicao=null where id=$1::uuid", EST["p3"])
        _km(vazio)
        status(chamar("admin", "POST", f"/manutencao/api/equipamentos/{EST['cam']}/montar", {"componente_id": EST["p3"], "posicao": "Dianteiro direito", "forcar": True}), 200, "montar sem leitura")
        igual(_montagens("p3")[0]["partida"], None, f"partida fica em aberto (leitura do caminhão = {vazio})")
        r = _sub("p3")
        igual(r["aguardando_leitura"], True, "a janela avisa que aguarda a primeira leitura")
        perto(r["vida_acumulada"], 0, "ainda não conta")
        # chega a primeira leitura: caminhão usado, hodômetro alto — o pneu NÃO herda os 509 mil km
        sql("insert into operacional.abastecimentos (equipamento_id, data, leitura) values ($1::uuid, now() + interval '1 minute', 509216)", EST["cam"])
        _km(509216)
        r = _sub("p3")
        perto(float(_montagens("p3")[0]["partida"]), 509216, "partida = primeira leitura depois da montagem")
        perto(r["vida_acumulada"], 0, "não herdou o hodômetro inteiro")
        igual(r["aguardando_leitura"], False, "parou de aguardar")
        _km(509900)
        perto(_sub("p3")["vida_acumulada"], 684, "passa a contar dali (509900 − 509216)")


@teste("Montagem e partida", "cadastro vazio com leitura conhecida antes (a da OT): prancha e pneu contam o trecho, sem herdar o hodômetro")
def cadastro_vazio_com_leitura_anterior():
    _limpar()
    # cavalo com cadastro vazio, mas com uma leitura conhecida de 508.850 (como a OT do CR-07 em 16/11)
    sql("insert into operacional.abastecimentos (equipamento_id, data, leitura) values ($1::uuid, now() - interval '30 days', 508850)", EST["cam"])
    status(chamar("admin", "POST", f"/manutencao/api/equipamentos/{EST['cam']}/montar", {"componente_id": EST["pra"], "posicao": "Engate", "forcar": True}), 200, "engatar a prancha")
    status(chamar("admin", "POST", f"/manutencao/api/equipamentos/{EST['pra']}/montar", {"componente_id": EST["p4"], "posicao": "Eixo 1 esquerdo", "forcar": True}), 200, "pneu na prancha")
    status(chamar("admin", "POST", f"/manutencao/api/equipamentos/{EST['cam']}/montar", {"componente_id": EST["p3"], "posicao": "Dianteiro direito", "forcar": True}), 200, "pneu no cavalo")
    sql("insert into operacional.abastecimentos (equipamento_id, data, leitura) values ($1::uuid, now() + interval '1 minute', 509216)", EST["cam"])
    _km(509216)
    perto(float(sql1("select km_atual from operacional.equipamentos where id=$1::uuid", EST["pra"])["km_atual"]), 366, "km da prancha (509216 − 508850)")
    perto(_sub("p4")["vida_acumulada"], 366, "pneu da prancha")
    perto(_sub("p3")["vida_acumulada"], 366, "pneu do cavalo: partida = última leitura conhecida antes da montagem")
    # leitura anterior de outra grandeza (horímetro 12.603,8 num cadastro de km): não serve de base
    _limpar()
    sql("insert into operacional.abastecimentos (equipamento_id, data, leitura) values ($1::uuid, now() - interval '30 days', 12603.8)", EST["cam"])
    status(chamar("admin", "POST", f"/manutencao/api/equipamentos/{EST['cam']}/montar", {"componente_id": EST["pra"], "posicao": "Engate", "forcar": True}), 200, "engatar a prancha")
    _km(509216)
    perto(float(sql1("select coalesce(km_atual,0) as km_atual from operacional.equipamentos where id=$1::uuid", EST["pra"])["km_atual"]), 0, "prancha não herda o hodômetro")


@teste("Montagem e partida", "pneu de prancha: partida zero, e o rodado é o que a prancha somou do cavalo")
def pneu_de_prancha():
    _limpar()
    status(chamar("admin", "POST", f"/manutencao/api/equipamentos/{EST['pra']}/montar", {"componente_id": EST["p4"], "posicao": "Eixo 1 esquerdo", "forcar": True}), 200, "montar na prancha sem km")
    perto(float(_montagens("p4")[0]["partida"]), 0, "partida do pneu da prancha")
    igual(_sub("p4")["aguardando_leitura"], False, "prancha não aguarda leitura própria")
    # engata no cavalo e o cavalo roda 300 km (duas leituras): a prancha soma a diferença
    _km(1000)
    status(chamar("admin", "POST", f"/manutencao/api/equipamentos/{EST['cam']}/montar", {"componente_id": EST["pra"], "posicao": "Engate", "forcar": True}), 200, "engatar a prancha")
    _km(1300)
    perto(float(sql1("select km_atual from operacional.equipamentos where id=$1::uuid", EST["pra"])["km_atual"]), 300, "km da prancha")
    perto(_sub("p4")["vida_acumulada"], 300, "rodado do pneu da prancha")
    _limpar()


@teste("Montagem e partida", "estepe não roda: na posição Estepe o km do caminhão não conta, e trocar a posição separa os períodos")
def estepe_nao_conta_km():
    # (21/12/2026) o estepe está no caminhão mas parado; antes somava km como qualquer pneu montado
    EST["cam"] = equipamento_bat(CAM)
    for k, c in (("p1", P1), ("p2", P2)):
        EST[k] = equipamento_bat(c)
    EST["pra"], EST["p3"], EST["p4"] = equipamento_bat(PRA), equipamento_bat(P3), equipamento_bat(P4)
    _limpar()
    ficha = lambda k, corpo: status(chamar("admin", "PATCH", f"/manutencao/api/equipamentos/{EST[k]}/ficha", corpo), 200, "gravar a ficha de " + k)
    _km(1000)
    status(chamar("admin", "POST", f"/manutencao/api/equipamentos/{EST['cam']}/montar", {"componente_id": EST["p1"], "posicao": "Dianteiro direito", "forcar": True}), 200, "montar na roda")
    status(chamar("admin", "POST", f"/manutencao/api/equipamentos/{EST['cam']}/montar", {"componente_id": EST["p2"], "posicao": "Estepe", "forcar": True}), 200, "montar como estepe")
    _km(1500)
    perto(_sub("p1")["vida_acumulada"], 500, "pneu na roda roda os 500 km")
    r = _sub("p2")
    perto(r["vida_acumulada"], 0, "estepe não soma km")
    igual(r["aguardando_leitura"], False, "estepe não fica aguardando leitura")
    assert r["historico"][0].get("estepe") is True, "o período de estepe não veio marcado"
    # o pneu da roda vira estepe pela ficha: o período de roda fecha com 500 e abre outro, de estepe
    ficha("p1", {"posicao": "Estepe"})
    m = _montagens("p1")
    igual(len(m), 2, "trocar a posição abriu um segundo período")
    assert m[0]["saiu"] is not None and m[1]["saiu"] is None, "o período de roda não foi fechado"
    _km(2500)
    r = _sub("p1")
    perto(r["vida_acumulada"], 500, "vida parada enquanto é estepe (caminhão rodou mais 1000)")
    perto(sum(float(h["rodado"] or 0) for h in r["historico"] if not h["estepe"]), 500, "km só no período de roda")
    # o estepe entra em uso: volta a contar a partir da leitura do dia
    ficha("p1", {"posicao": "Dianteiro esquerdo"})
    _km(2700)
    r = _sub("p1")
    perto(r["vida_acumulada"], 700, "voltou para a roda: 500 + 200")
    igual(len(_montagens("p1")), 3, "três períodos: roda, estepe, roda")
    # gravar a ficha de novo sem mudar a posição não cria período
    ficha("p1", {"posicao": "Dianteiro esquerdo"})
    igual(len(_montagens("p1")), 3, "regravar a mesma posição não duplica")
    _limpar()
