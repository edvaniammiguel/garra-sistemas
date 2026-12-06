"""routers.rh_desligamento — desligamento de colaborador num passo só (02/12/2026).

Antes eram dois passos manuais (Admin › remover o usuário; RH › situação Desligado) e havia duas falhas:
  • marcar "Desligado" no RH não desativava o login — a pessoa continuava entrando no aplicativo;
  • a sessão já aberta só era cortada nos módulos de trabalho — Mural e avisos seguiam visíveis até a sessão vencer.
Agora: a ficha do RH tem "Desligar da empresa". O servidor marca a situação e a data, desativa o login, revoga os
aparelhos, a biometria e os avisos no celular, e mostra o que ficou em aberto no nome da pessoa (OS e OT).
O corte da sessão é do core.auth: usuário desativado recebe 401 em qualquer rota.
Nada é apagado: o histórico (OS, checklists, treinamentos) continua ligado ao nome.

Quem pode: "RH — Completo". Travas: só um Master desliga outro Master; ninguém desliga a si mesmo.
"""
from datetime import date as _date

from fastapi import APIRouter, Depends, HTTPException, Request

from core.auth import esquecer_inativos
from core.db import ajard_query
from routers.rh import verificar_rh, garantir_rh

router = APIRouter()
_OS_FECHADA = ("concluida_completa", "concluida_sem_erp", "cancelada")
_OT_FECHADA = ("concluida", "cancelada")


async def _tentar(sql, params=(), fetch="all"):
    """Tabelas de aparelho, biometria e avisos só existem depois do primeiro uso: se faltar, não há o que revogar."""
    try:
        return await ajard_query(sql, params, fetch=fetch)
    except Exception:
        return None


async def _colab(cid):
    try:
        c = await ajard_query("SELECT id, nome, situacao, data_desligamento, usuario_id FROM rh.colaboradores WHERE id=%s::uuid AND ativo=true", (cid,), fetch="one")
    except Exception:
        c = None
    if not c:
        raise HTTPException(status_code=404, detail="Colaborador não encontrado")
    return c


async def conferir_travas(usuario_id, payload):
    """Só um Master desliga outro Master; ninguém desliga a si mesmo. Devolve o usuário ligado à ficha (ou None)."""
    if not usuario_id:
        return None
    u = await ajard_query("SELECT id, login, nome, perfil, ativo FROM public.usuarios_garra WHERE id=%s", (usuario_id,), fetch="one")
    if not u:
        return None
    if (u.get("login") or "").lower() == str(payload.get("sub") or "").lower():
        raise HTTPException(status_code=400, detail="Você não pode desligar o seu próprio acesso")
    if (u.get("perfil") or "").lower() == "admin" and (payload.get("perfil") or "").lower() != "admin":
        raise HTTPException(status_code=403, detail="Só um Master pode desligar outro Master")
    return u


async def encerrar_acesso(usuario_id, quem):
    """Desativa o login e revoga o que dá acesso sem senha (aparelhos, biometria, avisos no celular)."""
    if not usuario_id:
        return
    await ajard_query("UPDATE public.usuarios_garra SET ativo=false WHERE id=%s", (usuario_id,), fetch="none")
    await _tentar("UPDATE public.acesso_dispositivos SET ativo=false, revogado_em=now(), revogado_por=%s WHERE usuario_id=%s AND ativo=true", (quem, usuario_id), fetch="none")
    await _tentar("UPDATE public.credenciais_webauthn SET ativo=false WHERE usuario_id=%s AND ativo=true", (usuario_id,), fetch="none")
    await _tentar("UPDATE public.push_assinaturas SET ativo=false WHERE usuario_id=%s AND ativo=true", (usuario_id,), fetch="none")
    esquecer_inativos()   # o corte da sessão vale já, sem esperar a próxima leitura


async def _em_aberto(usuario_id):
    if not usuario_id:
        return {"os": [], "ot": [], "aparelhos": []}
    os_ = await _tentar(
        "SELECT numero, obra FROM operacional.ordens_servico WHERE ativo=true AND operador_id=%s AND COALESCE(status,'') <> ALL(%s) ORDER BY numero",
        (usuario_id, list(_OS_FECHADA))) or []
    ot = await _tentar(
        """SELECT o.numero, o.descricao, e.codigo AS equipamento FROM manutencao.ot o LEFT JOIN operacional.equipamentos e ON e.id=o.equipamento_id
           WHERE o.ativo=true AND o.responsavel_id=%s AND COALESCE(o.status,'') <> ALL(%s) ORDER BY o.numero""",
        (usuario_id, list(_OT_FECHADA))) or []
    ap = await _tentar("SELECT apelido, classificacao FROM public.acesso_dispositivos WHERE usuario_id=%s AND ativo=true ORDER BY ultimo_uso DESC", (usuario_id,)) or []
    return {"os": [{"numero": r["numero"], "obra": r.get("obra") or ""} for r in os_],
            "ot": [{"numero": r["numero"], "descricao": (r.get("descricao") or "")[:80], "equipamento": r.get("equipamento") or ""} for r in ot],
            "aparelhos": [{"apelido": r.get("apelido") or "sem nome", "da_empresa": r.get("classificacao") == "corporativo"} for r in ap]}


@router.get("/rh/api/colaboradores/{cid}/desligamento")
async def desligamento_previa(cid: str, payload=Depends(verificar_rh)):
    """O que a tela mostra antes de confirmar: se há login e o que está em aberto no nome da pessoa."""
    await garantir_rh()
    c = await _colab(cid)
    u = await conferir_travas(c.get("usuario_id"), payload)
    from routers.rh_epi import epi_a_devolver   # (05/12/2026) EPI e uniforme que estão com a pessoa
    return {"nome": c["nome"], "situacao": c["situacao"], "tem_login": bool(u), "login_ativo": bool(u and u.get("ativo")),
            "em_aberto": await _em_aberto(c.get("usuario_id")), "epi": await epi_a_devolver(c["id"])}


@router.post("/rh/api/colaboradores/{cid}/desligar")
async def desligar(cid: str, request: Request, payload=Depends(verificar_rh)):
    await garantir_rh()
    c = await _colab(cid)
    d = await request.json()
    try:
        dia = _date.fromisoformat(str((d or {}).get("data") or "")[:10])
    except ValueError:
        raise HTTPException(status_code=400, detail="Informe a data do desligamento (use o calendário)")
    from core.fuso import hoje as hoje_sp
    if dia > hoje_sp():
        raise HTTPException(status_code=400, detail="A data do desligamento não pode ser futura: o acesso é encerrado agora")
    u = await conferir_travas(c.get("usuario_id"), payload)
    await ajard_query("UPDATE rh.colaboradores SET situacao='desligado', data_desligamento=%s, atualizado_em=now() WHERE id=%s", (dia, c["id"]), fetch="none")
    if u:
        await encerrar_acesso(u["id"], payload.get("nome") or payload.get("sub") or "")
    return {"ok": True, "acesso_encerrado": bool(u), "em_aberto": await _em_aberto(c.get("usuario_id"))}
