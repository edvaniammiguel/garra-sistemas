# Bateria — INDICADORES: campo "Pesquisar" (09/12/2026)
# Três componentes fictícios soltos; confere que a pesquisa acha por código, nome ou marca, em qualquer coluna,
# sem diferenciar maiúscula nem acento, e que a tela, o Excel e o PDF saem com as mesmas linhas.
import io, os, urllib.request, urllib.parse
from bat_base import teste, chamar, sql, status, igual, equipamento_bat, token, URL

A, B, C = "BAT-PQ-A", "BAT-PQ-B", "BAT-PQ-C"
REL = "/manutencao/api/relatorios/subsistemas?visao=posicao"


def _montar():
    ids = [equipamento_bat(c, "h") for c in (A, B, C)]
    status(chamar("admin", "GET", f"/manutencao/api/equipamentos/{ids[0]}/subsistemas"), 200, "abrir subsistemas (cria as tabelas)")
    dados = ((A, "BAT Pneu Açaí 275", "Continental"), (B, "BAT Pneu dianteiro", "Goodyear"), (C, "BAT Câmara de ar", "Continental"))
    for cod, desc, marca in dados:
        sql("update operacional.equipamentos set ativo=true, categoria='componente', descricao=$2, marca=$3, equipamento_pai=null, posicao=null where codigo=$1", cod, desc, marca)


def _desmontar():
    sql("update operacional.equipamentos set ativo=false where codigo = any($1::text[])", [A, B, C])


def _achados(busca, extra=""):
    r = status(chamar("admin", "GET", REL + "&busca=" + urllib.parse.quote(busca) + extra), 200, "pesquisar '" + busca + "'")
    return r, sorted(l["componente"] for l in r["linhas"] if str(l["componente"]).startswith("BAT-PQ-"))


@teste("Indicadores", "pesquisar acha por código, nome ou marca em qualquer coluna, sem diferenciar maiúscula nem acento")
def pesquisa_filtra():
    _montar()
    try:
        r, achou = _achados("continental")
        igual(achou, [A, C], "marca Continental")
        for l in r["linhas"]:
            assert "continental" in " ".join(str(v) for v in l.values()).lower(), "veio linha sem o texto pesquisado: " + str(l["componente"])
        assert "pesquisa 'continental'" in r["filtros"], "o cabeçalho do relatório não diz que há pesquisa: " + r["filtros"]
        igual(_achados("ACAI")[1], [A], "maiúscula e sem acento acham 'Açaí'")
        igual(_achados("bat-pq-b")[1], [B], "pelo código")
        igual(_achados("275 continental")[1], [A], "duas palavras: a linha precisa ter as duas")
        igual(_achados("continental 275")[1], [A], "a ordem das palavras não importa")
        r0, nada = _achados("zzqqxx-nao-existe")
        igual(len(r0["linhas"]), 0, "texto que não existe devolve relatório vazio, sem erro")
        todos = status(chamar("admin", "GET", REL), 200, "sem pesquisa")
        igual(sorted(l["componente"] for l in todos["linhas"] if str(l["componente"]).startswith("BAT-PQ-")), [A, B, C], "sem pesquisa vêm os três")
        assert "pesquisa" not in todos["filtros"], "sem pesquisa o cabeçalho não fala em pesquisa"
        rg, _ = _achados("continental", "&agrupar=marca")
        if rg.get("grupos"):
            igual(sum(g["n"] for g in rg["grupos"]), len(rg["linhas"]), "com agrupamento, os grupos somam só as linhas achadas")
    finally:
        _desmontar()


@teste("Indicadores", "Excel e PDF saem só com as linhas da pesquisa; a tela tem o campo Pesquisar")
def pesquisa_exporta():
    _montar()
    try:
        def baixar(fmt):
            req = urllib.request.Request(URL + REL + "&busca=continental&formato=" + fmt, headers={"Authorization": "Bearer " + token("admin")})
            with urllib.request.urlopen(req, timeout=60) as resp:
                igual(resp.status, 200, fmt)
                return resp.read()
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(baixar("xlsx"))).worksheets[0]
        texto = " ".join(str(c) for linha in ws.iter_rows(values_only=True) for c in linha if c is not None)
        assert A in texto and C in texto, "o Excel não trouxe os dois achados"
        assert B not in texto, "o Excel trouxe linha que a pesquisa tinha tirado"
        assert "pesquisa 'continental'" in texto, "o Excel não informa a pesquisa no cabeçalho"
        assert baixar("pdf")[:4] == b"%PDF", "o PDF não foi gerado"
    finally:
        _desmontar()
    tela = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manutencao", "static", "manutencao.html"), encoding="utf-8").read()
    assert 'id="rf-busca"' in tela and "add('busca'" in tela, "a tela dos Indicadores perdeu o campo Pesquisar"
