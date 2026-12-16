# ══════════════════════════════════════════════════════════════════════════
# Impressão de Materiais — ficha de um ou de vários itens (16/12/2026)
#
# A tela de Materiais só imprimia a lista que estava na tela. Faltava a
# "Ficha do item" dos marcados (pedido da Edvania, modelo "Imprimir Materiais"
# do ManWinWin: registro atual · selecionados · listados × Ficha · Simples ·
# Agrupados).
#
# Uma chamada devolve o cadastro de cada item pedido, na ordem pedida, com
# classe, família, subfamília, códigos, características e o saldo por local.
# Só leitura, em três consultas (itens, famílias/classes, saldos), para dar
# conta de uma lista grande. O HTML é montado na tela
# (manutencao.html › imprimirPecasHTML).
# ══════════════════════════════════════════════════════════════════════════
import json

from fastapi import APIRouter, Depends, HTTPException, Request

from core.db import ajard_query
from routers import manutencao as M

router = APIRouter()

LIMITE_ITENS = 2000   # lista simples de um acervo filtrado; a ficha (uma por página) a tela limita em 300


def _lista(raw):
    try:
        v = raw if isinstance(raw, list) else (json.loads(raw) if raw else [])
    except Exception:
        v = []
    return [{"k": str(x.get("k") or "").strip(), "v": str(x.get("v") or "").strip()}
            for x in v if isinstance(x, dict) and (x.get("k") or x.get("v"))]


@router.post("/manutencao/api/pecas-impressao")
async def pecas_impressao(request: Request, _auth=Depends(M.verificar_manutencao)):
    """Corpo: {"codigos": [...]} — devolve {"itens": [...], "nao_encontrados": n}."""
    d = await request.json()
    cods = []
    for x in (d.get("codigos") or []):
        s = str(x or "").strip()
        if s and s not in cods:
            cods.append(s)
    if not cods:
        raise HTTPException(status_code=400, detail="Escolha ao menos um item para imprimir")
    if len(cods) > LIMITE_ITENS:
        raise HTTPException(status_code=400,
                            detail=f"São {len(cods)} itens. A impressão vai até {LIMITE_ITENS} por vez: filtre a lista ou marque menos linhas.")
    await M._garantir_peca_cols()
    await M._garantir_estoque_cols()
    rows = await ajard_query(
        f"""SELECT p.id, p.codigo, p.descricao, p.unidade, p.classe, p.familia_codigo, p.custo_medio,
                   p.codigo_estruturado, p.codigo_fabricante, p.codigo_externo, p.caracteristicas,
                   p.observacoes, p.espec_compra, p.ativo, {M._fam_efetiva('p')} AS familia_efetiva
            FROM manutencao.pecas p WHERE p.codigo = ANY(%s)""", (cods,)) or []
    por_cod = {r["codigo"]: r for r in rows}
    fams, classes = {}, {}
    try:
        for f in await ajard_query("SELECT codigo, nome, classe FROM manutencao.familias") or []:
            fams[f["codigo"]] = f
        for c in await ajard_query("SELECT codigo, nome FROM manutencao.classes_materiais") or []:
            classes[c["codigo"]] = c["nome"]
    except Exception:
        pass          # sem as listas de apoio a ficha sai só com os códigos
    saldos = {}
    ids = [r["id"] for r in rows]
    if ids:
        for s in await ajard_query(
                """SELECT e.peca_id, a.codigo AS almox, a.nome, e.quantidade, e.minimo, e.maximo, e.localizacao
                   FROM manutencao.estoque e JOIN manutencao.almoxarifados a ON a.id = e.almoxarifado_id
                   WHERE e.peca_id = ANY(%s) AND a.ativo = true
                     AND (COALESCE(e.quantidade,0) <> 0 OR e.minimo IS NOT NULL OR COALESCE(e.localizacao,'') <> '')
                   ORDER BY a.codigo""", (ids,)) or []:
            saldos.setdefault(s["peca_id"], []).append({
                "almox": s["almox"], "nome": s["nome"], "quantidade": float(s["quantidade"] or 0),
                "minimo": float(s["minimo"]) if s["minimo"] is not None else None,
                "maximo": float(s["maximo"]) if s["maximo"] is not None else None,
                "localizacao": s["localizacao"]})
    itens = []
    for c in cods:
        r = por_cod.get(c)
        if not r:
            continue
        fe = (r["familia_efetiva"] or "").strip()
        raiz = fe.split(".")[0] if fe else ""
        f_raiz, f_sub = fams.get(raiz) or {}, (fams.get(fe) or {}) if "." in fe else {}
        cl = (r["classe"] or "").strip() or (f_raiz.get("classe") or "").strip()
        locais = saldos.get(r["id"], [])
        itens.append({
            "codigo": r["codigo"], "descricao": r["descricao"], "unidade": r["unidade"] or "UN",
            "ativo": bool(r["ativo"]),
            "classe": cl, "classe_nome": classes.get(cl),
            "familia": raiz, "familia_nome": f_raiz.get("nome"),
            "subfamilia": fe.split(".", 1)[1] if "." in fe else "", "subfamilia_nome": f_sub.get("nome"),
            "codigo_estruturado": r["codigo_estruturado"], "codigo_fabricante": r["codigo_fabricante"],
            "codigo_externo": r["codigo_externo"],
            "custo_medio": float(r["custo_medio"]) if r["custo_medio"] is not None else None,
            "caracteristicas": _lista(r["caracteristicas"]),
            "espec_compra": r["espec_compra"], "observacoes": r["observacoes"],
            "locais": locais, "existencia": round(sum(x["quantidade"] for x in locais), 3)})
    return {"itens": itens, "nao_encontrados": len(cods) - len(itens)}
