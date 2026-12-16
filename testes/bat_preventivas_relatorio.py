# Bateria — INDICADORES › PREVENTIVAS: OT programada não esconde preventiva vencida (14/12/2026)
# Pelo encadeamento, toda FMP com última execução tem sempre uma OT programada. O relatório mostrava todas como
# "OT programada" e "Preventivas vencidas e a vencer" saía vazio (EH-39 em 14/12/2026: quatro revisões atrasadas, zero linha).
import datetime as dt
from bat_base import teste, chamar, sql, sql1, status, igual, equipamento_bat, HOJE

EQ = "BAT-PV-1"


def _limpar(eq):
    sql("update manutencao.ot set ativo=false where equipamento_id=$1::uuid", eq)
    sql("update manutencao.planos set ativo=false where equipamento_id=$1::uuid", eq)


def _fmp_com_ot(eq, nome, data=None, leitura=None):
    """Cria uma FMP mensal e a OT programada dela, com a programação pedida."""
    p = status(chamar("admin", "POST", "/manutencao/api/planos", {"equipamento_id": eq, "tipo_trabalho": "A1", "descricao": nome,
                                                                  "periodo_codigo": "2", "periodo_qtd": 1}), 200, "criar FMP " + nome)
    pid = p.get("id") or sql1("select id::text as id from manutencao.planos where equipamento_id=$1::uuid and descricao=$2 and ativo order by criado_em desc limit 1", eq, nome)["id"]
    sql("update manutencao.planos set ultima_data=$2 where id=$1::uuid", pid, HOJE - dt.timedelta(days=200))
    corpo = {}
    if data is not None:
        corpo["data_prevista"] = (HOJE + dt.timedelta(days=data)).isoformat()
    if leitura is not None:
        corpo["horimetro_previsto"] = leitura
    o = status(chamar("admin", "POST", f"/manutencao/api/previsoes/{pid}/gerar-ot", corpo), 200, "gerar OT de " + nome)
    oid = sql1("select id::text as id, numero from manutencao.ot where plano_id=$1::uuid and status='programada' and ativo", pid)
    if data is None:
        sql("update manutencao.ot set data_prevista=null, horimetro_previsto=$2 where id=$1::uuid", oid["id"], leitura)
    return pid, oid["id"], oid["numero"]


@teste("Indicadores", "preventiva com OT programada atrasada aparece como Vencida; 'vencidas e a vencer' não sai mais vazio")
def preventivas_vencidas_com_ot():
    eq = equipamento_bat(EQ, "h")
    _limpar(eq)
    sql("update operacional.equipamentos set ativo=true, horimetro_atual=1000 where id=$1::uuid", eq)
    try:
        _, _, n_atr = _fmp_com_ot(eq, "BAT revisão atrasada 30 dias", data=-30)
        _, _, n_ave = _fmp_com_ot(eq, "BAT revisão em 3 dias", data=3)
        _, _, n_ok = _fmp_com_ot(eq, "BAT revisão em 60 dias", data=60)
        _, _, n_lei = _fmp_com_ot(eq, "BAT revisão por leitura passada", leitura=900)
        p5, o5, n_sol = _fmp_com_ot(eq, "BAT revisão migrada sem FMP", data=-10)
        sql("update manutencao.ot set plano_id=null where id=$1::uuid", o5)
        sql("update manutencao.planos set ativo=false where id=$1::uuid", p5)

        todas = status(chamar("admin", "GET", "/manutencao/api/relatorios/aderencia-fmp?equipamento_id=" + eq), 200, "Aderência das FMPs")["linhas"]
        por_ot = {l["ot"]: l for l in todas}
        igual({n: por_ot[n]["situacao"] for n in (n_atr, n_ave, n_ok, n_lei, n_sol)},
              {n_atr: "Vencida", n_ave: "A vencer", n_ok: "Programada", n_lei: "Vencida", n_sol: "Vencida"}, "situação de cada preventiva")
        igual(por_ot[n_atr]["atraso"], 30, "dias de atraso pela data da OT")
        igual(por_ot[n_sol]["atraso"], 10, "atraso da OT preventiva sem FMP")
        igual(por_ot[n_sol]["fmp"], "", "OT migrada entra sem código de FMP")
        igual(str(por_ot[n_atr]["proxima"])[:10], (HOJE - dt.timedelta(days=30)).isoformat(), "a data mostrada é a programada na OT")
        igual(por_ot[n_lei]["leitura_alvo"], 900.0, "leitura alvo é a da OT")
        igual([l["situacao"] for l in todas][:3], ["Vencida", "Vencida", "Vencida"], "as vencidas vêm primeiro")

        acao = status(chamar("admin", "GET", "/manutencao/api/relatorios/preventivas-vencidas?equipamento_id=" + eq), 200, "Preventivas vencidas e a vencer")["linhas"]
        igual(sorted(l["ot"] for l in acao), sorted([n_atr, n_ave, n_lei, n_sol]), "lista de ação imediata: as três vencidas e a que vence em 3 dias")
        assert n_ok not in [l["ot"] for l in acao], "preventiva em dia entrou na lista de ação imediata"
    finally:
        _limpar(eq)
        sql("update operacional.equipamentos set ativo=false where id=$1::uuid", eq)
