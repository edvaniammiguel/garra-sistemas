"""routers.rh_epi — RH › EPI e uniforme, etapa 1 (05/12/2026).

O que é: o controle de entrega de EPI e uniforme por colaborador, no modelo da ficha em papel que a Garra já usa
("Ficha de entrega de equipamento de proteção individual"): cada entrega tem data, unid/par, CA, equipamento,
M.E.R (motivo), classificação B/E do cargo, assinatura do colaborador e responsável pela entrega.

Decisões da Edvania (05/12/2026):
  • NÃO liga com o estoque de Materiais por enquanto — o item de EPI é um cadastro próprio do RH, sem baixa e sem valor.
  • Uma FOLHA por entrega, completa (termo + linhas daquela entrega), numerada por colaborador; assinada à mão.
  • Quem entrega: permissão por pessoa "RH — Entregar EPI" (rh_epi). Quem tem "RH — Completo" já pode.
  • Começa do zero: não há carga do que está nas fichas em papel.
  • O prazo de troca é opcional no item (a ficha de hoje só troca por dano ou perda).

M.E.R — motivos para entrega e recebimento (os mesmos números da ficha em papel):
  1 substituição por dano justificado · 2 substituição por dano próprio ou perda ·
  3 devolução / demissão / mudança de função · 4 primeira entrega / admissão.
  A entrega usa 1, 2 ou 4. O 3 é a devolução: grava a data da devolução na linha do item.

Classificação por cargo (coluna "Função" da ficha): B = básico, uso contínuo · E = específico, uso eventual.
Só o B gera pendência ("nunca entregue" ou, se o item tiver prazo de troca, "vencido").

Regras que o servidor recusa (a tela só avisa):
  • item do tipo EPI sem CA; entrega com data futura; quantidade ≤ 0; M.E.R fora de 1, 2, 4;
  • entrega para colaborador desligado; item inativo;
  • corrigir, excluir ou desfazer devolução: só quem registrou (regra de 21/11/2026).
Nenhuma rota devolve CPF, telefone, custo da hora ou qualquer valor em reais.
Toda gravação vai para a página de Logs pelo middleware do sistema (quem, quando, qual rota).

Tabelas (schema rh): epi_itens, epi_cargo, epi_tamanhos, epi_entregas, epi_entrega_itens.
Etapa 2 (não programada): Painel de EPI, anexar a folha assinada, itens a devolver no desligamento.
"""
import asyncio
from datetime import date as _date

from fastapi import APIRouter, Depends, HTTPException, Request

from core.auth import verificar_token
from core.db import ajard_query
from core.fuso import hoje as _hoje
from core.permissions import tem_modulo
from routers.rh import garantir_rh

router = APIRouter()
R = "/rh/api/epi"
MER = {1: "Substituição por dano justificado", 2: "Substituição por dano próprio ou perda",
       3: "Devolução / demissão / mudança de função", 4: "Primeira entrega / admissão"}
MER_ENTREGA = (1, 2, 4)
TIPOS = ("EPI", "UNIFORME")
UNIDADES = ("UNID", "PAR")
EMPRESA_PADRAO = "Garra Terraplenagem Ltda"
CIDADE_PADRAO = "Pará de Minas, MG"
AVISO_DIAS = 30


# ══════════════════════════════════════════════════════════════
# ACESSO
# ══════════════════════════════════════════════════════════════
async def pode_entregar(payload) -> bool:
    """RH completo ou a permissão por pessoa "RH — Entregar EPI"."""
    return await tem_modulo(payload, {"rh", "rh_epi"})


async def verificar_epi(payload=Depends(verificar_token)):
    if await pode_entregar(payload):
        return payload
    raise HTTPException(status_code=403, detail="Sem permissão para o controle de EPI (RH — Entregar EPI)")


async def verificar_epi_rh(payload=Depends(verificar_token)):
    """Parametrizar (itens, exigência por cargo, dados da folha): só RH completo."""
    if await tem_modulo(payload, {"rh"}):
        return payload
    raise HTTPException(status_code=403, detail="Só quem tem RH — Completo altera a parametrização de EPI")


# ══════════════════════════════════════════════════════════════
# TABELAS
# ══════════════════════════════════════════════════════════════
_OK = False
_TRAVA = asyncio.Lock()


async def garantir_epi():
    """Cria as tabelas no primeiro uso.
    (05/12/2026, correção) A aba faz duas chamadas ao mesmo tempo; na primeira vez em produção as duas tentaram criar
    as tabelas juntas e uma caiu com "duplicate key … pg_class" (erro na tela). Agora uma espera a outra (trava), e
    o "já existe" que outro processo do servidor possa causar no mesmo instante é tratado como criado."""
    global _OK
    if _OK:
        return
    async with _TRAVA:
        if _OK:
            return
        await _criar_tabelas()
        _OK = True


async def _criar_tabelas():
    await garantir_rh()
    for sql in (
        """CREATE TABLE IF NOT EXISTS rh.epi_itens (
               id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
               nome TEXT NOT NULL,
               tipo TEXT NOT NULL DEFAULT 'EPI' CHECK (tipo IN ('EPI','UNIFORME')),
               ca TEXT,
               ca_validade DATE,
               unidade TEXT NOT NULL DEFAULT 'UNID' CHECK (unidade IN ('UNID','PAR')),
               troca_meses INT CHECK (troca_meses IS NULL OR troca_meses BETWEEN 1 AND 120),
               ativo BOOLEAN NOT NULL DEFAULT true,
               criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
               criado_por TEXT)""",
        "CREATE UNIQUE INDEX IF NOT EXISTS epi_itens_nome ON rh.epi_itens (lower(nome))",
        """CREATE TABLE IF NOT EXISTS rh.epi_cargo (
               cargo_codigo TEXT NOT NULL,
               item_id UUID NOT NULL REFERENCES rh.epi_itens(id) ON DELETE CASCADE,
               classe TEXT NOT NULL CHECK (classe IN ('B','E')),
               PRIMARY KEY (cargo_codigo, item_id))""",
        """CREATE TABLE IF NOT EXISTS rh.epi_tamanhos (
               colaborador_id UUID PRIMARY KEY,
               calcado TEXT, camisa TEXT, calca TEXT, luva TEXT,
               atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(), atualizado_por TEXT)""",
        """CREATE TABLE IF NOT EXISTS rh.epi_entregas (
               id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
               colaborador_id UUID NOT NULL,
               folha INT NOT NULL,
               data DATE NOT NULL,
               cargo_nome TEXT,
               registrado_login TEXT NOT NULL,
               registrado_nome TEXT,
               criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
               UNIQUE (colaborador_id, folha))""",
        """CREATE TABLE IF NOT EXISTS rh.epi_entrega_itens (
               id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
               entrega_id UUID NOT NULL REFERENCES rh.epi_entregas(id) ON DELETE CASCADE,
               item_id UUID NOT NULL REFERENCES rh.epi_itens(id),
               descricao TEXT NOT NULL,
               ca TEXT,
               unidade TEXT NOT NULL,
               quantidade NUMERIC(8,2) NOT NULL CHECK (quantidade > 0),
               mer SMALLINT NOT NULL CHECK (mer IN (1,2,4)),
               classe TEXT,
               tamanho TEXT,
               data_devolucao DATE,
               devolucao_login TEXT,
               devolucao_nome TEXT)""",
        "CREATE INDEX IF NOT EXISTS epi_entregas_colab ON rh.epi_entregas (colaborador_id, data DESC)",
        "CREATE INDEX IF NOT EXISTS epi_entrega_itens_ent ON rh.epi_entrega_itens (entrega_id)",
    ):
        try:
            await ajard_query(sql, fetch="none")
        except Exception as e:
            # corrida com outro processo criando o mesmo objeto: o objeto existe, segue; qualquer outro erro sobe
            if "already exists" not in str(e) and "pg_class_relname_nsp_index" not in str(e) and "pg_type_typname_nsp_index" not in str(e):
                raise


# ══════════════════════════════════════════════════════════════
# AUXILIARES
# ══════════════════════════════════════════════════════════════
def _txt(v, n=120):
    return (str(v) if v is not None else "").strip()[:n]


def _data(v, rotulo="Data"):
    try:
        return _date.fromisoformat(str(v)[:10])
    except Exception:
        raise HTTPException(status_code=400, detail=f"{rotulo} inválida")


def _mais_meses(d: _date, meses: int) -> _date:
    m = d.month - 1 + meses
    ano, mes = d.year + m // 12, m % 12 + 1
    ult = [31, 29 if ano % 4 == 0 and (ano % 100 != 0 or ano % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mes - 1]
    return _date(ano, mes, min(d.day, ult))


def situacao_item(classe, ultima: _date, troca_meses, hoje: _date):
    """A regra da situação, num lugar só. Devolve (codigo, proxima_troca).
    E (eventual) nunca é pendência. B sem entrega = 'nunca'. Com prazo de troca: 'vencido' / 'vence' (30 dias)."""
    if classe != "B":
        return ("eventual", None)
    if not ultima:
        return ("nunca", None)
    if not troca_meses:
        return ("em_dia", None)
    prox = _mais_meses(ultima, int(troca_meses))
    if prox < hoje:
        return ("vencido", prox)
    if (prox - hoje).days <= AVISO_DIAS:
        return ("vence", prox)
    return ("em_dia", prox)


async def _colab(cid):
    try:
        c = await ajard_query(
            """SELECT c.id, c.nome, c.situacao, c.cargo_codigo, cg.nome AS cargo_nome, c.data_admissao, c.data_desligamento
                 FROM rh.colaboradores c LEFT JOIN rh.cargos cg ON cg.codigo = c.cargo_codigo
                WHERE c.id=%s::uuid AND c.ativo""", (cid,), fetch="one")
    except Exception:
        c = None
    if not c:
        raise HTTPException(status_code=404, detail="Colaborador não encontrado")
    return c


async def _config():
    rows = await ajard_query("SELECT chave, valor FROM rh.config WHERE chave IN ('epi_empresa','epi_cidade')") or []
    v = {r["chave"]: r["valor"] for r in rows}
    return {"empresa": v.get("epi_empresa") or EMPRESA_PADRAO, "cidade": v.get("epi_cidade") or CIDADE_PADRAO}


def _item_json(i):
    return {"id": str(i["id"]), "nome": i["nome"], "tipo": i["tipo"], "ca": i["ca"] or "",
            "ca_validade": i["ca_validade"].isoformat() if i["ca_validade"] else None,
            "unidade": i["unidade"], "troca_meses": i["troca_meses"], "ativo": i["ativo"]}


async def _exigidos(cargo_codigo, cid, hoje):
    """O que o cargo exige, com a última entrega e a situação de cada item para este colaborador."""
    if not cargo_codigo:
        return []
    rows = await ajard_query(
        """SELECT i.id, i.nome, i.tipo, i.ca, i.ca_validade, i.unidade, i.troca_meses, x.classe,
                  (SELECT max(e.data) FROM rh.epi_entrega_itens ei JOIN rh.epi_entregas e ON e.id = ei.entrega_id
                    WHERE e.colaborador_id = %s::uuid AND ei.item_id = i.id) AS ultima
             FROM rh.epi_cargo x JOIN rh.epi_itens i ON i.id = x.item_id
            WHERE x.cargo_codigo = %s AND i.ativo
            ORDER BY x.classe, i.tipo, lower(i.nome)""", (cid, cargo_codigo)) or []
    out = []
    for r in rows:
        sit, prox = situacao_item(r["classe"], r["ultima"], r["troca_meses"], hoje)
        out.append({"item_id": str(r["id"]), "nome": r["nome"], "tipo": r["tipo"], "ca": r["ca"] or "", "unidade": r["unidade"],
                    "classe": r["classe"], "troca_meses": r["troca_meses"],
                    "ultima": r["ultima"].isoformat() if r["ultima"] else None,
                    "proxima": prox.isoformat() if prox else None, "situacao": sit,
                    "ca_vencido": bool(r["ca_validade"] and r["ca_validade"] < hoje)})
    return out


async def _entregas(cid, login):
    ents = await ajard_query(
        """SELECT id, folha, data, cargo_nome, registrado_login, registrado_nome FROM rh.epi_entregas
            WHERE colaborador_id=%s::uuid ORDER BY data DESC, folha DESC""", (cid,)) or []
    if not ents:
        return []
    its = await ajard_query(
        """SELECT id, entrega_id, item_id, descricao, ca, unidade, quantidade, mer, classe, tamanho, data_devolucao, devolucao_login, devolucao_nome
             FROM rh.epi_entrega_itens WHERE entrega_id = ANY(%s) ORDER BY descricao""", ([e["id"] for e in ents],)) or []
    por = {}
    for i in its:
        por.setdefault(i["entrega_id"], []).append(
            {"id": str(i["id"]), "item_id": str(i["item_id"]), "descricao": i["descricao"], "ca": i["ca"] or "", "unidade": i["unidade"],
             "quantidade": float(i["quantidade"]), "mer": i["mer"], "classe": i["classe"] or "", "tamanho": i["tamanho"] or "",
             "data_devolucao": i["data_devolucao"].isoformat() if i["data_devolucao"] else None,
             "devolucao_nome": i["devolucao_nome"] or "",
             "devolucao_minha": (i["devolucao_login"] or "").lower() == login})
    return [{"id": str(e["id"]), "folha": e["folha"], "data": e["data"].isoformat(), "cargo_nome": e["cargo_nome"] or "",
             "registrado_nome": e["registrado_nome"] or e["registrado_login"],
             "minha": (e["registrado_login"] or "").lower() == login, "itens": por.get(e["id"], [])} for e in ents]


def _login(payload):
    return str(payload.get("sub") or "").lower()


# ══════════════════════════════════════════════════════════════
# QUEM SOU
# ══════════════════════════════════════════════════════════════
@router.get(R + "/eu")
async def epi_eu(payload=Depends(verificar_token)):
    return {"pode": await pode_entregar(payload), "rh": await tem_modulo(payload, {"rh"})}


# ══════════════════════════════════════════════════════════════
# PARAMETRIZAR — itens, exigência por cargo, dados da folha
# ══════════════════════════════════════════════════════════════
@router.get(R + "/itens")
async def itens_listar(payload=Depends(verificar_epi)):
    await garantir_epi()
    rows = await ajard_query("SELECT * FROM rh.epi_itens ORDER BY ativo DESC, tipo, lower(nome)") or []
    return {"itens": [_item_json(r) for r in rows], "mer": {str(k): v for k, v in MER.items()}}


@router.post(R + "/itens")
async def item_salvar(request: Request, payload=Depends(verificar_epi_rh)):
    await garantir_epi()
    d = await request.json()
    nome, tipo, unidade, ca = _txt(d.get("nome")), _txt(d.get("tipo"), 10).upper() or "EPI", _txt(d.get("unidade"), 5).upper() or "UNID", _txt(d.get("ca"), 20)
    if len(nome) < 3:
        raise HTTPException(status_code=400, detail="Informe o nome do item")
    if tipo not in TIPOS:
        raise HTTPException(status_code=400, detail="Tipo inválido (EPI ou Uniforme)")
    if unidade not in UNIDADES:
        raise HTTPException(status_code=400, detail="Unidade inválida (unidade ou par)")
    if tipo == "EPI" and not ca:
        raise HTTPException(status_code=400, detail="EPI precisa do número do CA (Certificado de Aprovação)")
    if tipo == "UNIFORME":
        ca = ""
    validade = _data(d["ca_validade"], "Validade do CA") if d.get("ca_validade") and tipo == "EPI" else None
    troca = d.get("troca_meses")
    try:
        troca = None if troca is None or str(troca).strip() == "" else int(str(troca).strip())
    except Exception:
        raise HTTPException(status_code=400, detail="Prazo de troca: informe os meses em número, ou deixe vazio")
    if troca is not None and not 1 <= troca <= 120:
        raise HTTPException(status_code=400, detail="Prazo de troca entre 1 e 120 meses, ou vazio")
    ativo = bool(d.get("ativo", True))
    igual = await ajard_query("SELECT id FROM rh.epi_itens WHERE lower(nome)=lower(%s)", (nome,), fetch="one")
    if igual and str(igual["id"]) != str(d.get("id") or ""):
        raise HTTPException(status_code=400, detail="Já existe um item com esse nome")
    if d.get("id"):
        r = await ajard_query(
            """UPDATE rh.epi_itens SET nome=%s, tipo=%s, ca=%s, ca_validade=%s, unidade=%s, troca_meses=%s, ativo=%s
                WHERE id=%s::uuid RETURNING *""", (nome, tipo, ca or None, validade, unidade, troca, ativo, d["id"]), fetch="one")
        if not r:
            raise HTTPException(status_code=404, detail="Item não encontrado")
    else:
        r = await ajard_query(
            """INSERT INTO rh.epi_itens (nome, tipo, ca, ca_validade, unidade, troca_meses, criado_por)
               VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""", (nome, tipo, ca or None, validade, unidade, troca, _login(payload)), fetch="one")
    return _item_json(r)


@router.delete(R + "/itens/{iid}")
async def item_excluir(iid: str, payload=Depends(verificar_epi_rh)):
    """Item já entregue não some (o histórico aponta para ele): fica inativo. Sem entrega, é apagado."""
    await garantir_epi()
    usado = await ajard_query("SELECT 1 AS x FROM rh.epi_entrega_itens WHERE item_id=%s::uuid LIMIT 1", (iid,), fetch="one")
    if usado:
        await ajard_query("UPDATE rh.epi_itens SET ativo=false WHERE id=%s::uuid", (iid,), fetch="none")
        return {"ok": True, "inativado": True}
    await ajard_query("DELETE FROM rh.epi_itens WHERE id=%s::uuid", (iid,), fetch="none")
    return {"ok": True, "inativado": False}


@router.get(R + "/exigencias")
async def exig_listar(payload=Depends(verificar_epi_rh)):
    await garantir_epi()
    rows = await ajard_query("SELECT cargo_codigo, item_id, classe FROM rh.epi_cargo") or []
    out = {}
    for r in rows:
        out.setdefault(r["cargo_codigo"], {})[str(r["item_id"])] = r["classe"]
    return out


@router.put(R + "/exigencias/{cargo}")
async def exig_marcar(cargo: str, request: Request, payload=Depends(verificar_epi_rh)):
    """Body: {item_id, classe}. classe 'B', 'E' ou '' (não se aplica)."""
    await garantir_epi()
    d = await request.json()
    classe = _txt(d.get("classe"), 2).upper()
    if classe not in ("B", "E", ""):
        raise HTTPException(status_code=400, detail="Classificação inválida: B (básico), E (específico) ou vazio")
    if not await ajard_query("SELECT 1 AS x FROM rh.cargos WHERE codigo=%s", (cargo,), fetch="one"):
        raise HTTPException(status_code=404, detail="Cargo não encontrado")
    if not await ajard_query("SELECT 1 AS x FROM rh.epi_itens WHERE id=%s::uuid", (_txt(d.get("item_id"), 40),), fetch="one"):
        raise HTTPException(status_code=404, detail="Item não encontrado")
    if classe:
        await ajard_query("""INSERT INTO rh.epi_cargo (cargo_codigo, item_id, classe) VALUES (%s, %s::uuid, %s)
                             ON CONFLICT (cargo_codigo, item_id) DO UPDATE SET classe=EXCLUDED.classe""", (cargo, d["item_id"], classe), fetch="none")
    else:
        await ajard_query("DELETE FROM rh.epi_cargo WHERE cargo_codigo=%s AND item_id=%s::uuid", (cargo, d["item_id"]), fetch="none")
    return {"ok": True, "classe": classe}


@router.get(R + "/folha-config")
async def folha_config(payload=Depends(verificar_epi)):
    await garantir_epi()
    return await _config()


@router.put(R + "/folha-config")
async def folha_config_salvar(request: Request, payload=Depends(verificar_epi_rh)):
    await garantir_epi()
    d = await request.json()
    empresa, cidade = _txt(d.get("empresa"), 120), _txt(d.get("cidade"), 60)
    if len(empresa) < 3 or len(cidade) < 3:
        raise HTTPException(status_code=400, detail="Informe a razão social e a cidade que saem na folha")
    for chave, valor in (("epi_empresa", empresa), ("epi_cidade", cidade)):
        await ajard_query("""INSERT INTO rh.config (chave, valor, atualizado_por, atualizado_em) VALUES (%s,%s,%s,now())
                             ON CONFLICT (chave) DO UPDATE SET valor=EXCLUDED.valor, atualizado_por=EXCLUDED.atualizado_por, atualizado_em=now()""",
                          (chave, valor, _login(payload)), fetch="none")
    return await _config()


# ══════════════════════════════════════════════════════════════
# COLABORADOR — lista enxuta, ficha de EPI, tamanhos
# ══════════════════════════════════════════════════════════════
@router.get(R + "/colaboradores")
async def epi_colaboradores(payload=Depends(verificar_epi)):
    """Lista enxuta para quem entrega: nome, cargo e quantos itens básicos estão pendentes. Sem dados pessoais."""
    await garantir_epi()
    hoje = _hoje()
    cols = await ajard_query(
        """SELECT c.id, c.nome, c.cargo_codigo, cg.nome AS cargo_nome
             FROM rh.colaboradores c LEFT JOIN rh.cargos cg ON cg.codigo = c.cargo_codigo
            WHERE c.ativo AND c.situacao <> 'desligado' ORDER BY lower(c.nome)""") or []
    basicos = await ajard_query(
        """SELECT x.cargo_codigo, i.id, i.troca_meses FROM rh.epi_cargo x JOIN rh.epi_itens i ON i.id = x.item_id
            WHERE x.classe='B' AND i.ativo""") or []
    ult = await ajard_query(
        """SELECT e.colaborador_id, ei.item_id, max(e.data) AS ultima
             FROM rh.epi_entrega_itens ei JOIN rh.epi_entregas e ON e.id = ei.entrega_id GROUP BY 1, 2""") or []
    ultima = {(str(u["colaborador_id"]), str(u["item_id"])): u["ultima"] for u in ult}
    por_cargo = {}
    for b in basicos:
        por_cargo.setdefault(b["cargo_codigo"], []).append(b)
    out = []
    for c in cols:
        pend = sum(1 for b in por_cargo.get(c["cargo_codigo"], [])
                   if situacao_item("B", ultima.get((str(c["id"]), str(b["id"]))), b["troca_meses"], hoje)[0] in ("nunca", "vencido"))
        out.append({"id": str(c["id"]), "nome": c["nome"], "cargo_nome": c["cargo_nome"] or "", "pendentes": pend})
    return out


@router.get(R + "/colaborador/{cid}")
async def epi_colaborador(cid: str, payload=Depends(verificar_epi)):
    await garantir_epi()
    c = await _colab(cid)
    t = await ajard_query("SELECT calcado, camisa, calca, luva FROM rh.epi_tamanhos WHERE colaborador_id=%s::uuid", (cid,), fetch="one") or {}
    return {"colaborador": {"id": str(c["id"]), "nome": c["nome"], "cargo_nome": c["cargo_nome"] or "", "situacao": c["situacao"],
                            "data_admissao": c["data_admissao"].isoformat() if c["data_admissao"] else None,
                            "data_desligamento": c["data_desligamento"].isoformat() if c["data_desligamento"] else None},
            "tamanhos": {k: (t.get(k) or "") for k in ("calcado", "camisa", "calca", "luva")},
            "exigidos": await _exigidos(c["cargo_codigo"], cid, _hoje()),
            "entregas": await _entregas(cid, _login(payload)),
            "folha": await _config(), "hoje": _hoje().isoformat()}


@router.put(R + "/colaborador/{cid}/tamanhos")
async def epi_tamanhos(cid: str, request: Request, payload=Depends(verificar_epi)):
    await garantir_epi()
    await _colab(cid)
    d = await request.json()
    v = [_txt(d.get(k), 12) or None for k in ("calcado", "camisa", "calca", "luva")]
    await ajard_query(
        """INSERT INTO rh.epi_tamanhos (colaborador_id, calcado, camisa, calca, luva, atualizado_por) VALUES (%s::uuid,%s,%s,%s,%s,%s)
           ON CONFLICT (colaborador_id) DO UPDATE SET calcado=EXCLUDED.calcado, camisa=EXCLUDED.camisa, calca=EXCLUDED.calca,
                 luva=EXCLUDED.luva, atualizado_por=EXCLUDED.atualizado_por, atualizado_em=now()""", (cid, *v, _login(payload)), fetch="none")
    return {"ok": True}


# ══════════════════════════════════════════════════════════════
# ENTREGA E DEVOLUÇÃO
# ══════════════════════════════════════════════════════════════
@router.post(R + "/colaborador/{cid}/entregas")
async def entrega_registrar(cid: str, request: Request, payload=Depends(verificar_epi)):
    """Body: {data, itens: [{item_id, quantidade, mer, tamanho}]}. Uma entrega = uma folha para assinar."""
    await garantir_epi()
    c = await _colab(cid)
    if c["situacao"] == "desligado":
        raise HTTPException(status_code=400, detail="Colaborador desligado: não é possível registrar entrega")
    d = await request.json()
    data = _data(d.get("data"), "Data da entrega")
    if data > _hoje():
        raise HTTPException(status_code=400, detail="A data da entrega não pode ser futura")
    linhas = d.get("itens") or []
    if not isinstance(linhas, list) or not linhas:
        raise HTTPException(status_code=400, detail="Inclua ao menos um item na entrega")
    if len(linhas) > 20:
        raise HTTPException(status_code=400, detail="No máximo 20 itens por entrega (cabe numa folha)")
    classes = {str(r["item_id"]): r["classe"] for r in (await ajard_query(
        "SELECT item_id, classe FROM rh.epi_cargo WHERE cargo_codigo=%s", (c["cargo_codigo"] or "",)) or [])}
    prontas, vistos = [], set()
    for ln in linhas:
        iid = _txt((ln or {}).get("item_id"), 40)
        try:
            it = await ajard_query("SELECT * FROM rh.epi_itens WHERE id=%s::uuid", (iid,), fetch="one")
        except Exception:
            it = None
        if not it:
            raise HTTPException(status_code=400, detail="Item da entrega não encontrado no cadastro")
        if not it["ativo"]:
            raise HTTPException(status_code=400, detail=f"{it['nome']}: item inativo")
        if it["tipo"] == "EPI" and not (it["ca"] or "").strip():
            raise HTTPException(status_code=400, detail=f"{it['nome']}: EPI sem CA cadastrado")
        if iid in vistos:
            raise HTTPException(status_code=400, detail=f"{it['nome']}: item repetido na mesma entrega — some na quantidade")
        vistos.add(iid)
        try:
            qtd = float(str(ln.get("quantidade", "")).replace(",", "."))
        except Exception:
            qtd = 0
        if not 0 < qtd <= 999:
            raise HTTPException(status_code=400, detail=f"{it['nome']}: quantidade inválida")
        try:
            mer = int(ln.get("mer"))
        except Exception:
            mer = 0
        if mer not in MER_ENTREGA:
            raise HTTPException(status_code=400, detail=f"{it['nome']}: informe o M.E.R da entrega (1, 2 ou 4)")
        prontas.append((it, qtd, mer, _txt(ln.get("tamanho"), 12)))
    n = await ajard_query("SELECT COALESCE(max(folha),0)+1 AS n FROM rh.epi_entregas WHERE colaborador_id=%s::uuid", (cid,), fetch="one")
    e = await ajard_query(
        """INSERT INTO rh.epi_entregas (colaborador_id, folha, data, cargo_nome, registrado_login, registrado_nome)
           VALUES (%s::uuid,%s,%s,%s,%s,%s) RETURNING id, folha""",
        (cid, n["n"], data, c["cargo_nome"], _login(payload), payload.get("nome") or _login(payload)), fetch="one")
    for it, qtd, mer, tam in prontas:
        await ajard_query(
            """INSERT INTO rh.epi_entrega_itens (entrega_id, item_id, descricao, ca, unidade, quantidade, mer, classe, tamanho)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (e["id"], it["id"], it["nome"], it["ca"], it["unidade"], qtd, mer, classes.get(str(it["id"])), tam or None), fetch="none")
    return {"ok": True, "id": str(e["id"]), "folha": e["folha"]}


@router.delete(R + "/entregas/{eid}")
async def entrega_excluir(eid: str, payload=Depends(verificar_epi)):
    """Só quem registrou exclui (21/11/2026). Entrega com item já devolvido não se exclui."""
    await garantir_epi()
    try:
        e = await ajard_query("SELECT id, registrado_login FROM rh.epi_entregas WHERE id=%s::uuid", (eid,), fetch="one")
    except Exception:
        e = None
    if not e:
        raise HTTPException(status_code=404, detail="Entrega não encontrada")
    if (e["registrado_login"] or "").lower() != _login(payload):
        raise HTTPException(status_code=403, detail="Só quem registrou a entrega pode excluí-la")
    if await ajard_query("SELECT 1 AS x FROM rh.epi_entrega_itens WHERE entrega_id=%s AND data_devolucao IS NOT NULL LIMIT 1", (e["id"],), fetch="one"):
        raise HTTPException(status_code=400, detail="Esta entrega já tem item devolvido: não pode ser excluída")
    await ajard_query("DELETE FROM rh.epi_entregas WHERE id=%s", (e["id"],), fetch="none")
    return {"ok": True}


@router.post(R + "/entrega-itens/{lid}/devolucao")
async def devolucao(lid: str, request: Request, payload=Depends(verificar_epi)):
    """M.E.R 3. Body: {data} registra a devolução do item; {data: null} desfaz (só quem registrou a devolução)."""
    await garantir_epi()
    try:
        ln = await ajard_query(
            """SELECT ei.id, ei.data_devolucao, ei.devolucao_login, e.data FROM rh.epi_entrega_itens ei
                 JOIN rh.epi_entregas e ON e.id = ei.entrega_id WHERE ei.id=%s::uuid""", (lid,), fetch="one")
    except Exception:
        ln = None
    if not ln:
        raise HTTPException(status_code=404, detail="Item entregue não encontrado")
    d = await request.json()
    if not d.get("data"):
        if not ln["data_devolucao"]:
            return {"ok": True}
        if (ln["devolucao_login"] or "").lower() != _login(payload):
            raise HTTPException(status_code=403, detail="Só quem registrou a devolução pode desfazê-la")
        await ajard_query("UPDATE rh.epi_entrega_itens SET data_devolucao=NULL, devolucao_login=NULL, devolucao_nome=NULL WHERE id=%s", (ln["id"],), fetch="none")
        return {"ok": True}
    if ln["data_devolucao"]:
        raise HTTPException(status_code=400, detail="Este item já está com a devolução registrada")
    data = _data(d["data"], "Data da devolução")
    if data > _hoje():
        raise HTTPException(status_code=400, detail="A data da devolução não pode ser futura")
    if data < ln["data"]:
        raise HTTPException(status_code=400, detail="A devolução não pode ser anterior à entrega")
    await ajard_query("UPDATE rh.epi_entrega_itens SET data_devolucao=%s, devolucao_login=%s, devolucao_nome=%s WHERE id=%s",
                      (data, _login(payload), payload.get("nome") or _login(payload), ln["id"]), fetch="none")
    return {"ok": True}
