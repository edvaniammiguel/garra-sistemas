# ══════════════════════════════════════════════════════════════════════════
# Impressão da OT — ficha completa de uma ou de várias OTs (16/12/2026)
#
# A tela de OTs só imprimia a lista. Faltava a ficha da OT com todas as partes
# (pedido da Edvania, modelo "Imprimir OT › Ficha" do ManWinWin).
#
# Uma chamada devolve tudo que a ficha precisa de cada OT, na ordem pedida:
# cabeçalho, programação, tarefas, peças (planejado × realizado), mão de obra,
# outros custos/serviços, ordens de compra e registros do mecânico.
# Só leitura: reutiliza as leituras que a janela da OT já faz, sem regra nova.
# O HTML é montado na tela (manutencao.html › imprimirOtsHTML).
# ══════════════════════════════════════════════════════════════════════════
from fastapi import APIRouter, Depends, HTTPException, Request

from core.db import ajard_query
from routers import manutencao as M

router = APIRouter()

LIMITE_OTS = 150   # uma ficha por página: acima disso o navegador não aguenta a pré-visualização


async def _outros(ot_id: str):
    """Linhas da aba Outros (serviços externos e outros custos), planejadas e realizadas."""
    await M._garantir_tabela("ot-outros")
    rows = await ajard_query(
        """SELECT t.id, t.data, t.descricao, t.documento, t.rubrica, t.valor, t.planejado, t.horas, t.oc_numero,
                  (SELECT nome FROM public.fornecedores f WHERE f.id = t.fornecedor_id) AS fornecedor_nome
           FROM manutencao.ot_outros t
           WHERE t.ot_id = %s AND t.ativo = true
           ORDER BY t.data, t.criado_em""", (ot_id,)) or []
    return [{"id": str(r["id"]), "data": r["data"].isoformat() if r["data"] else None,
             "descricao": r["descricao"], "documento": r["documento"], "rubrica": r["rubrica"],
             "valor": float(r["valor"]) if r["valor"] is not None else None,
             "horas": float(r["horas"]) if r["horas"] is not None else None,
             "planejado": bool(r["planejado"]), "oc_numero": r["oc_numero"],
             "fornecedor_nome": r["fornecedor_nome"]} for r in rows]


async def _mo_previsto(ot_id: str):
    """Mão de obra prevista (quadro Planejado da aba Mão de obra)."""
    await M._garantir_tabela("ot-mo-previsto")
    rows = await ajard_query(
        """SELECT funcao_codigo, funcao_nome, hh, custo_hh, observacao
           FROM manutencao.ot_mo_previsto
           WHERE ot_id = %s AND ativo = true ORDER BY criado_em""", (ot_id,)) or []
    return [{"funcao_codigo": r["funcao_codigo"], "funcao_nome": r["funcao_nome"],
             "hh": float(r["hh"]) if r["hh"] is not None else None,
             "custo_hh": float(r["custo_hh"]) if r["custo_hh"] is not None else None,
             "observacao": r["observacao"]} for r in rows]


async def _parte(fn, padrao):
    """Uma parte que falha não derruba a ficha inteira: sai vazia."""
    try:
        return await fn
    except HTTPException:
        raise
    except Exception:
        return padrao


async def _ficha(ot_id: str, auth):
    ot = await M.detalhe_ot(ot_id, auth)          # 404 se a OT não existe
    ot.pop("historico", None)                     # histórico fica na página de Logs
    fmp = None
    if ot.get("plano_id"):
        pl = await ajard_query("SELECT codigo, descricao FROM manutencao.planos WHERE id=%s", (ot["plano_id"],), fetch="one")
        if pl:
            fmp = {"codigo": pl["codigo"], "descricao": pl["descricao"]}
    return {
        "ot": ot,
        "fmp": fmp,
        "pecas_previstas": await _parte(M.ot_pecas_previstas(ot_id, auth), {"origem": None, "itens": []}),
        "pecas_realizadas": await _parte(M.ot_consumos(ot_id, auth), {"itens": [], "total": 0}),
        "mo_prevista": await _parte(_mo_previsto(ot_id), []),
        "mo_realizada": await _parte(M.ot_mao_obra_listar(ot_id, auth), {"itens": []}),
        "outros": await _parte(_outros(ot_id), []),
        "ocs": await _parte(M.ot_ocs(ot_id, auth), []),
    }


@router.post("/manutencao/api/ots-impressao")
async def ots_impressao(request: Request, auth=Depends(M.verificar_manutencao)):
    """Corpo: {"ids": [...]} — devolve {"itens": [ficha de cada OT], "nao_encontradas": n}."""
    d = await request.json()
    ids = []
    for x in (d.get("ids") or []):
        s = str(x or "").strip()
        if s and s not in ids:
            ids.append(s)
    if not ids:
        raise HTTPException(status_code=400, detail="Escolha ao menos uma OT para imprimir")
    if len(ids) > LIMITE_OTS:
        raise HTTPException(status_code=400,
                            detail=f"São {len(ids)} OTs. A ficha completa imprime até {LIMITE_OTS} por vez: filtre a lista ou marque menos linhas.")
    itens, faltou = [], 0
    for ot_id in ids:
        try:
            itens.append(await _ficha(ot_id, auth))
        except HTTPException as e:
            if e.status_code != 404:
                raise
            faltou += 1
        except Exception:
            faltou += 1          # id que não é de OT (texto inválido) conta como não encontrada
    return {"itens": itens, "nao_encontradas": faltou}
