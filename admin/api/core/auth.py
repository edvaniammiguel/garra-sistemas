"""core.auth — JWT, verificadores de perfil, rate limiter e validação de senha."""
# Extraído do main.py na Refatoração Fase 1 (03/07/2026) — código idêntico ao original.

import time
import jwt as pyjwt
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Optional
from fastapi import HTTPException, Header, Depends
from .config import JWT_SECRET, JWT_EXPIRY_HOURS
from .db import ajard_query
from .permissions import perfil_modulos_padrao

# ── RATE LIMITER ──────────────────────────────────────────────
_login_attempts: dict = defaultdict(list)
MAX_ATTEMPTS = 10
WINDOW_SECS  = 300

def check_rate_limit(ip: str):
    now  = time.time()
    reqs = [t for t in _login_attempts[ip] if now - t < WINDOW_SECS]
    _login_attempts[ip] = reqs
    if len(reqs) >= MAX_ATTEMPTS:
        raise HTTPException(status_code=429,
            detail=f"Muitas tentativas. Aguarde {WINDOW_SECS//60} minutos.")
    _login_attempts[ip].append(now)



# ── ACESSO ENCERRADO (02/12/2026) ─────────────────────────────
# Usuário desativado (desligado da empresa ou removido no Admin) não usa mais NENHUMA rota, mesmo com a sessão
# ainda aberta no celular. Antes só os módulos de trabalho recusavam; Mural e avisos seguiam até a sessão vencer.
# Para não consultar o banco a cada pedido, a lista de desativados é lida no máximo a cada 30 segundos;
# quem desativa alguém chama esquecer_inativos() e o corte vale na hora.
_INATIVOS = {"em": 0.0, "logins": frozenset(), "ids": frozenset()}

def esquecer_inativos():
    _INATIVOS["em"] = 0.0

async def acesso_encerrado(payload) -> bool:
    agora = time.time()
    if agora - _INATIVOS["em"] > 30:
        try:
            rows = await ajard_query("SELECT login, id::text AS id FROM public.usuarios_garra WHERE ativo=false") or []
            _INATIVOS.update(em=agora, logins=frozenset((r["login"] or "").lower() for r in rows if r.get("login")),
                             ids=frozenset(r["id"] for r in rows))
        except Exception:
            _INATIVOS["em"] = agora - 20   # banco fora do ar: mantém a última lista e tenta de novo em 10 s
    sub = str(payload.get("sub") or "")
    return bool(sub) and (sub.lower() in _INATIVOS["logins"] or sub in _INATIVOS["ids"])

_MSG_ENCERRADO = "Acesso encerrado. Fale com a gestão."


def gerar_token_jard(usuario: dict) -> str:
    return pyjwt.encode({
        "sub":    str(usuario["id"]),
        "nome":   usuario["nome"],
        "perfil": usuario["perfil"],
        "email":  usuario.get("email",""),
        "exp":    datetime.utcnow() + timedelta(hours=JWT_EXPIRY_HOURS)
    }, JWT_SECRET, algorithm="HS256")

async def verificar_token_jard(authorization: Optional[str] = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Não autenticado")
    token = authorization[7:]
    try:
        payload = pyjwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        if await acesso_encerrado(payload):   # (02/12/2026) usuário desativado
            raise HTTPException(status_code=401, detail=_MSG_ENCERRADO)
        # Se sub não é UUID (token do auth central tem sub=login), busca o UUID
        sub = payload.get("sub", "")
        import re as _re
        uuid_pattern = _re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', _re.I)
        if sub and not uuid_pattern.match(str(sub)):
            # sub é login — busca UUID no banco
            row = await ajard_query(
                "SELECT id FROM public.usuarios_garra WHERE (login=%s OR email=%s) AND ativo=true",
                (sub, sub), fetch="one"
            )
            if row:
                payload["sub"] = str(row["id"])
        return payload
    except pyjwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Sessão expirada")
    except pyjwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token inválido")

async def exigir_acesso_jardinagem(payload=Depends(verificar_token_jard)):
    """Garante que o usuário tem permissão de jardinagem (banco tem prioridade
    sobre o padrão do perfil). Bloqueia operador/motorista/bruna."""
    perfil = (payload.get("perfil") or "").lower()
    uid = payload.get("sub")
    # 1. Permissão explícita no banco (admin marcou)
    permitido = None
    try:
        row = await ajard_query(
            "SELECT permitido FROM public.permissoes_colaborador "
            "WHERE usuario_id=%s AND modulo IN ('jardinagem_mobile','jardinagem_desktop') "
            "ORDER BY permitido DESC LIMIT 1",
            (uid,), fetch="one"
        )
        if row is not None:
            permitido = bool(row["permitido"])
    except Exception:
        permitido = None
    # 2. Sem registro no banco → usa padrão do perfil
    if permitido is None:
        padrao = await perfil_modulos_padrao(perfil)
        permitido = ("jardinagem_mobile" in padrao) or ("jardinagem_desktop" in padrao)
    if permitido:   # (21/11/2026) política de acesso fora da empresa (aparelho + horário)
        from .acesso_politica import contexto_permite
        permitido = (await contexto_permite(payload, "jardinagem_mobile")) or (await contexto_permite(payload, "jardinagem_desktop"))
    if not permitido:
        raise HTTPException(status_code=403, detail="Sem acesso ao módulo de Jardinagem")
    return payload

def validar_senha(senha: str) -> Optional[str]:
    if len(senha) < 6: return "Senha deve ter no mínimo 6 caracteres."
    return None

# ══════════════════════════════════════════════════════════════
# ROTAS CHECKLIST
# ══════════════════════════════════════════════════════════════

# ── VERIFICADORES JWT CHECKLIST ───────────────────────────────
async def verificar_token(authorization: Optional[str] = Header(None)):
    """Exige login válido. Retorna o payload do JWT."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Não autenticado")
    token = authorization[7:]
    try:
        payload = pyjwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except pyjwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Sessão expirada")
    except pyjwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token inválido")
    if await acesso_encerrado(payload):   # (02/12/2026) usuário desativado: nenhuma rota, mesmo com a sessão aberta
        raise HTTPException(status_code=401, detail=_MSG_ENCERRADO)
    return payload

def verificar_admin(payload=Depends(verificar_token)):
    """Exige login válido E perfil admin."""
    if payload.get("perfil") != "admin":
        raise HTTPException(status_code=403, detail="Acesso restrito a administradores")
    return payload

async def verificar_gestor(payload=Depends(verificar_token)):
    """(21/10/2026) "Gestão" = módulo Painel de Gestão (admin_master) na tela de Permissões,
    não mais a lista fixa de perfis (admin/gestor/luana) — a exceção "Bloqueado" passa a valer
    por URL direta. Perfil admin (Master) sempre passa."""
    from core.permissions import tem_modulo
    if await tem_modulo(payload, {"admin_master"}):
        return payload
    raise HTTPException(status_code=403, detail="Acesso restrito à gestão (módulo Painel de Gestão)")

