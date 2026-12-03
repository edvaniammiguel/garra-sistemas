"""routers.comissoes — RH › Comissões (02/12/2026), entrega 1: remuneração do operador e conferência do mês.

O que faz: a partir dos registros diários das OSs, calcula as HORAS DE COMISSÃO e os METROS de cada operador no mês,
mostra as pendências e deixa a gestão fixar o que o sistema não sabe (horas de um registro, valor de um dia).
Ainda NÃO fecha o mês, não guarda salário nem desconto e não gera recibo (entregas 2 e 3).

Regras (decididas pela Edvania em 02/12/2026 — proposta em claude/PROPOSTA-fechamento-comissoes-2026-12-02.md).
Vale a primeira que servir:
  1. a gestão digitou o VALOR DO DIA  → paga o valor; as horas daquele dia ficam zeradas (não paga duas vezes);
  2. a gestão digitou as horas do registro → usa as horas digitadas;
  3. registro com metros → paga pelos metros; as horas dele não somam;
  4. registro por hora (relógio ou horímetro) → horas TRABALHADAS (as cobradas aparecem só para conferência);
  5. diária de segunda a sexta → horas da diária × quantidade ("Considerar horas/dia" da OS; sem isso, 9 h de segunda
     a quinta e 8 h na sexta); diária em sábado, domingo ou feriado → zero, com pendência "informar o valor do dia";
  6. viagem (ou km) → zero, com pendência "informar as horas";
  7. APOIO/COMBINADO → horas lançadas no registro.
  Operador terceiro nunca entra.

Acesso: permissão "RH — Fechamento mensal" (rh_fechamento). (03/12/2026) O Master já vem liberado e pode ser bloqueado
por pessoa; os demais perfis só entram com marcação individual — o padrão de um perfil nunca dá esta permissão.
O servidor confere em todas as rotas.
Proteção de dados: valores em reais não vão para o aplicativo do operador; a página de Logs registra quem alterou
(rota e hora), nunca os valores (o corpo dos pedidos não é guardado).
"""
import calendar
from datetime import date as _date, timedelta as _td

from fastapi import APIRouter, Depends, HTTPException, Request

from core.auth import verificar_token
from core.db import ajard_query

router = APIRouter()
MODULO = "rh_fechamento"

# Feriados nacionais de data fixa. Os móveis e os municipais são cadastrados na própria tela (rh.comissao_feriados).
FERIADOS_FIXOS = {(1, 1): "Confraternização Universal", (4, 21): "Tiradentes", (5, 1): "Dia do Trabalho",
                  (9, 7): "Independência", (10, 12): "Nossa Senhora Aparecida", (11, 2): "Finados",
                  (11, 15): "Proclamação da República", (11, 20): "Consciência Negra", (12, 25): "Natal"}
DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
PEND_TXT = {"valor_dia": "Diária em sábado, domingo ou feriado: informar o valor do dia",
            "informar_horas": "Viagem ou km: informar as horas de comissão",
            "sem_leitura": "Registro por hora sem horas (falta leitura ou horário final)",
            "apoio_sem_horas": "Apoio sem horas lançadas: informar as horas"}


# ══════════════════════════════════════════════════════════════
# ACESSO — só por pessoa
# ══════════════════════════════════════════════════════════════
_MARCO_MASTER = "rh_fechamento_master_2026_12_03"
_MIGROU = False


async def _bloqueio_inicial_dos_master():
    """(03/12/2026) Roda UMA vez, quando a regra muda para "Master já vem liberado".
    Para a mudança não abrir os valores a quem nunca foi autorizado, todo Master que ainda não tem marcação própria
    começa BLOQUEADO — menos a conta da sócia-administradora, reconhecida pelo nome "Edvania". Se não houver exatamente
    uma conta assim, bloqueia todos (ela se libera na tela de Permissões, como era antes). Quem já estava marcado fica."""
    global _MIGROU
    if _MIGROU:
        return
    await ajard_query("CREATE TABLE IF NOT EXISTS public.marcos_sistema (chave TEXT PRIMARY KEY, em TIMESTAMPTZ NOT NULL DEFAULT now())", fetch="none")
    novo = await ajard_query("INSERT INTO public.marcos_sistema (chave) VALUES (%s) ON CONFLICT (chave) DO NOTHING RETURNING chave", (_MARCO_MASTER,), fetch="one")
    if novo:
        masters = await ajard_query(
            """SELECT u.id, u.nome FROM public.usuarios_garra u WHERE lower(u.perfil)='admin'
               AND NOT EXISTS (SELECT 1 FROM public.permissoes_colaborador p WHERE p.usuario_id=u.id AND p.modulo=%s)""", (MODULO,)) or []
        donas = [m for m in masters if (m.get("nome") or "").strip().lower().startswith("edvania")]
        poupar = {str(donas[0]["id"])} if len(donas) == 1 else set()
        for m in masters:
            if str(m["id"]) not in poupar:
                await ajard_query("""INSERT INTO public.permissoes_colaborador (usuario_id, modulo, permitido) VALUES (%s, %s, false)
                                     ON CONFLICT (usuario_id, modulo) DO NOTHING""", (m["id"], MODULO), fetch="none")
    _MIGROU = True


def fechamento_permitido(perfil, marcacao) -> bool:
    """A regra, num lugar só (o Admin › Permissões usa a mesma). marcacao: True, False ou None (sem marcação).
    Master: liberado, a não ser que esteja bloqueado para a pessoa. Demais perfis: só com marcação individual."""
    if (perfil or "").lower() == "admin":
        return marcacao is not False
    return marcacao is True


async def tem_fechamento(payload) -> bool:
    """(03/12/2026) Master já vem liberado e pode ser bloqueado por pessoa; os demais só entram marcados
    individualmente — o padrão de um perfil nunca dá esta permissão."""
    await _bloqueio_inicial_dos_master()
    u = await ajard_query("SELECT id, perfil FROM public.usuarios_garra WHERE login=%s AND ativo=true",
                          (payload.get("sub", ""),), fetch="one")
    if not u:
        return False
    r = await ajard_query("SELECT permitido FROM public.permissoes_colaborador WHERE usuario_id=%s AND modulo=%s",
                          (u["id"], MODULO), fetch="one")
    if not fechamento_permitido(u.get("perfil"), r["permitido"] if r else None):
        return False
    from core.acesso_politica import contexto_permite   # aparelho e horário valem como em qualquer módulo de trabalho
    return await contexto_permite(payload, MODULO)


async def verificar_fechamento(payload=Depends(verificar_token)):
    if await tem_fechamento(payload):
        return payload
    raise HTTPException(status_code=403, detail="Sem permissão para o fechamento mensal (RH — Fechamento mensal)")


# ══════════════════════════════════════════════════════════════
# TABELAS
# ══════════════════════════════════════════════════════════════
_OK = False


async def garantir_comissoes():
    global _OK
    if _OK:
        return
    from routers.rh import garantir_rh
    await garantir_rh()
    await ajard_query("""
        CREATE TABLE IF NOT EXISTS rh.remuneracao (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            colaborador_id UUID NOT NULL REFERENCES rh.colaboradores(id) ON DELETE CASCADE,
            vigencia_de DATE NOT NULL,
            valor_hora NUMERIC(10,2) NOT NULL DEFAULT 0,
            valor_metro NUMERIC(10,2) NOT NULL DEFAULT 0,
            comissiona_hora BOOLEAN NOT NULL DEFAULT true,
            criado_por TEXT NOT NULL DEFAULT '',
            criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (colaborador_id, vigencia_de))""", fetch="none")
    await ajard_query("""
        CREATE TABLE IF NOT EXISTS rh.comissao_dias (
            colaborador_id UUID NOT NULL REFERENCES rh.colaboradores(id) ON DELETE CASCADE,
            data DATE NOT NULL,
            valor_dia NUMERIC(10,2) NOT NULL,
            digitado_por TEXT NOT NULL DEFAULT '',
            digitado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (colaborador_id, data))""", fetch="none")
    await ajard_query("""
        CREATE TABLE IF NOT EXISTS rh.comissao_feriados (
            data DATE PRIMARY KEY,
            descricao TEXT NOT NULL DEFAULT '',
            criado_por TEXT NOT NULL DEFAULT '',
            criado_em TIMESTAMPTZ NOT NULL DEFAULT now())""", fetch="none")
    # horas de comissão que a gestão fixou no registro (vazio = vale a sugestão do sistema)
    await ajard_query("ALTER TABLE operacional.partes_diarias ADD COLUMN IF NOT EXISTS horas_comissao_manual NUMERIC(6,2)", fetch="none")
    _OK = True


# ══════════════════════════════════════════════════════════════
# UTILIDADES
# ══════════════════════════════════════════════════════════════
def _num(v, rotulo, maximo, obrigatorio=False):
    """Aceita 10.5, "10,5" e "1.234,56". Vazio = None."""
    if v is None or (isinstance(v, str) and not v.strip()):
        if obrigatorio:
            raise HTTPException(status_code=400, detail=f"Informe {rotulo}")
        return None
    try:
        if isinstance(v, str):
            s = v.strip().replace("R$", "").replace(" ", "")
            if "," in s:
                s = s.replace(".", "").replace(",", ".")
            n = float(s)
        else:
            n = float(v)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"{rotulo.capitalize()}: número inválido")
    if n != n or n < 0 or n > maximo:
        raise HTTPException(status_code=400, detail=f"{rotulo.capitalize()}: deve ficar entre 0 e {maximo:g}")
    return round(n, 2)


def _dia(v, rotulo="a data"):
    try:
        return _date.fromisoformat(str(v or "")[:10])
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Informe {rotulo} (use o calendário)")


def _mes(v):
    """'2026-12' → (primeiro dia, último dia)."""
    try:
        ano, mes = int(str(v)[:4]), int(str(v)[5:7])
        ini = _date(ano, mes, 1)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Informe o mês (aaaa-mm)")
    return ini, _date(ano, mes, calendar.monthrange(ano, mes)[1])


def _quem(payload):
    return payload.get("nome") or payload.get("sub") or ""


def _f(v):
    return float(v) if v is not None else None


def _horas_trabalhadas(r):
    """Horas do registro; se vazias, calcula pelo relógio com o desconto de almoço (mesma conta do Controle Mensal)."""
    h = float(r.get("horas_trabalhadas") or 0)
    if h > 0 or not (r.get("hora_inicio") and r.get("hora_fim")):
        return round(h, 2)
    try:
        ph = lambda s: int(str(s)[:2]) * 60 + int(str(s)[3:5])
        im, fm = ph(r["hora_inicio"]), ph(r["hora_fim"])
        dm = fm - im
        if dm < 0:
            dm += 24 * 60
        bruto = dm / 60
        cruza = (im < 12 * 60) and (fm > 12 * 60 or fm < im)
        almoco = 1 if (not r.get("sem_almoco") and cruza and bruto > 6) else 0
        return round(max(0, bruto - almoco), 2)
    except (TypeError, ValueError):
        return 0.0


def horas_de_comissao(reg: dict, valor_dia=None, feriado=False, comissiona_hora=True) -> dict:
    """A REGRA, num lugar só. reg: tipo_medicao, horas_trabalhadas, qtd_metros, quantidade_diarias,
    horas_comissao_manual, equipamento_categoria, horas_padrao_dia, data (date).
    Devolve horas pagas, horas que o sistema sugere, metros, a origem e a pendência (ou None)."""
    med = (reg.get("tipo_medicao") or "horimetro").lower()
    metros = round(float(reg.get("qtd_metros") or 0), 2)
    trab = float(reg.get("horas_trabalhadas") or 0)
    manual = reg.get("horas_comissao_manual")
    d = reg["data"]
    sug, origem, pend = 0.0, "", None
    if metros > 0 or med == "metros":
        origem = "metros"
    elif (reg.get("equipamento_categoria") or "").lower() == "apoio":
        sug, origem = trab, "apoio"
        if trab <= 0:
            pend = "apoio_sem_horas"
    elif med in ("viagem", "km"):
        origem, pend = "viagem", "informar_horas"
    elif med == "diaria":
        origem = "diaria"
        if d.weekday() >= 5 or feriado:
            pend = "valor_dia"
        else:
            por_dia = float(reg.get("horas_padrao_dia") or 0) or (8.0 if d.weekday() == 4 else 9.0)
            sug = por_dia * (float(reg.get("quantidade_diarias") or 0) or 1.0)
    else:
        sug, origem = trab, "trabalhadas"
        if trab <= 0:
            pend = "sem_leitura"
    sug = round(sug, 2)
    if valor_dia is not None:                 # regra 1
        return {"horas": 0.0, "sugeridas": sug, "metros": metros, "origem": "valor_dia", "base": origem, "pendencia": None}
    if not comissiona_hora:                   # opção individual: esta pessoa não comissiona por hora
        return {"horas": 0.0, "sugeridas": sug, "metros": metros, "origem": "nao_comissiona", "base": origem, "pendencia": None}
    if manual is not None:                    # regra 2
        return {"horas": round(float(manual), 2), "sugeridas": sug, "metros": metros, "origem": "digitado", "base": origem, "pendencia": None}
    return {"horas": sug, "sugeridas": sug, "metros": metros, "origem": origem, "base": origem, "pendencia": pend}


async def _feriados(ini, fim):
    f = {}
    for ano in {ini.year, fim.year}:
        for (m, d), nome in FERIADOS_FIXOS.items():
            dia = _date(ano, m, d)
            if ini <= dia <= fim:
                f[dia] = nome
    for r in await ajard_query("SELECT data, descricao FROM rh.comissao_feriados WHERE data BETWEEN %s AND %s", (ini, fim)) or []:
        f[r["data"]] = r["descricao"] or "Feriado"
    return f


async def _taxas(cids, ate):
    """Remuneração em vigor no fim do mês: a de vigência mais recente que não passa de `ate`."""
    if not cids:
        return {}
    rows = await ajard_query(
        """SELECT DISTINCT ON (colaborador_id) colaborador_id, id, vigencia_de, valor_hora, valor_metro, comissiona_hora
           FROM rh.remuneracao WHERE colaborador_id = ANY(%s::uuid[]) AND vigencia_de <= %s
           ORDER BY colaborador_id, vigencia_de DESC""", (list(cids), ate))
    return {str(r["colaborador_id"]): {"id": str(r["id"]), "vigencia_de": str(r["vigencia_de"]), "valor_hora": float(r["valor_hora"]),
                                       "valor_metro": float(r["valor_metro"]), "comissiona_hora": bool(r["comissiona_hora"])} for r in rows or []}


async def _registros(usuario_ids, ini, fim):
    if not usuario_ids:
        return []
    return await ajard_query(
        """SELECT pd.id, pd.data, pd.operador_id, pd.tipo_medicao, pd.horas_trabalhadas, pd.horas_cobradas,
                  pd.hora_inicio, pd.hora_fim, pd.sem_almoco, pd.qtd_metros, pd.qtd_viagens, pd.quantidade_diarias,
                  pd.horas_comissao_manual, pd.equipamento_terceiro,
                  COALESCE(e.codigo, pd.equipamento_terceiro) AS equipamento_codigo, e.categoria AS equipamento_categoria,
                  os.numero AS os_numero, os.horas_padrao_dia, COALESCE(c.nome, os.cliente_nome_avulso) AS cliente_nome
           FROM operacional.partes_diarias pd
           LEFT JOIN operacional.equipamentos e ON e.id = pd.equipamento_id
           LEFT JOIN operacional.ordens_servico os ON os.id = pd.os_id
           LEFT JOIN public.clientes_garra c ON c.id = os.cliente_id
           WHERE pd.ativo = true AND pd.data BETWEEN %s AND %s
             AND pd.operador_id = ANY(%s::uuid[])
             AND COALESCE(pd.vinculo_operador, 'proprio') = 'proprio'
           ORDER BY pd.data, os.numero, pd.id""", (ini, fim, list(usuario_ids))) or []


def _montar(ini, fim, regs, valores_dia, feriados, taxa):
    """Monta os dias do mês de UM operador: registros, horas, pendências (impedem fechar), avisos e totais."""
    comissiona = True if not taxa else taxa["comissiona_hora"]
    por_dia = {}
    for r in regs:
        por_dia.setdefault(r["data"], []).append(r)
    dias, pendencias, avisos = [], [], []
    t_h = t_m = t_vd = 0.0
    d = ini
    while d <= fim:
        vd = valores_dia.get(d)
        fer = feriados.get(d)
        linhas, h_dia, m_dia, sug_dia = [], 0.0, 0.0, 0.0
        for r in por_dia.get(d, []):
            base = dict(r)
            base["horas_trabalhadas"] = _horas_trabalhadas(r)
            c = horas_de_comissao(base, valor_dia=vd, feriado=bool(fer), comissiona_hora=comissiona)
            h_dia += c["horas"]; m_dia += c["metros"]; sug_dia += c["sugeridas"]
            cobr = float(r.get("horas_cobradas") or 0)
            linhas.append({
                "id": str(r["id"]), "os_numero": r.get("os_numero") or "", "cliente": r.get("cliente_nome") or "",
                "equipamento": r.get("equipamento_codigo") or "", "tipo": (r.get("tipo_medicao") or "horimetro").lower(),
                "horas_trabalhadas": base["horas_trabalhadas"], "horas_cobradas": round(cobr, 2),
                "diarias": float(r.get("quantidade_diarias") or 0), "viagens": float(r.get("qtd_viagens") or 0),
                "metros": c["metros"], "horas": c["horas"], "horas_sugeridas": c["sugeridas"],
                "horas_manual": _f(r.get("horas_comissao_manual")), "origem": c["origem"], "base": c["base"],
                "pendencia": c["pendencia"]})
            if c["pendencia"]:
                pendencias.append({"data": str(d), "registro_id": str(r["id"]), "tipo": c["pendencia"],
                                   "texto": PEND_TXT[c["pendencia"]], "os_numero": r.get("os_numero") or ""})
            if c["base"] == "trabalhadas" and cobr > 0 and abs(cobr - base["horas_trabalhadas"]) >= 2:
                avisos.append({"data": str(d), "texto": f"OS {r.get('os_numero') or ''}: horas trabalhadas e cobradas diferem em {abs(cobr - base['horas_trabalhadas']):.1f} h".replace(".", ",")})
        if h_dia > 12:
            avisos.append({"data": str(d), "texto": f"Dia com {h_dia:.1f} horas de comissão somadas".replace(".", ",")})
        if not linhas and vd is None and d.weekday() < 5 and not fer:
            avisos.append({"data": str(d), "texto": "Dia útil sem registro"})
        t_h += h_dia; t_m += m_dia; t_vd += float(vd or 0)
        dias.append({"data": str(d), "semana": DIAS_SEMANA[d.weekday()], "fim_de_semana": d.weekday() >= 5, "feriado": fer,
                     "valor_dia": _f(vd), "horas": round(h_dia, 2), "horas_nao_pagas": round(sug_dia, 2) if vd is not None else 0.0,
                     "metros": round(m_dia, 2), "registros": linhas})
        d += _td(days=1)
    vh = (taxa or {}).get("valor_hora", 0.0)
    vm = (taxa or {}).get("valor_metro", 0.0)
    tot = {"horas": round(t_h, 2), "metros": round(t_m, 2), "valor_dias": round(t_vd, 2),
           "valor_horas": round(t_h * vh, 2), "valor_metros": round(t_m * vm, 2)}
    tot["total"] = round(tot["valor_horas"] + tot["valor_metros"] + tot["valor_dias"], 2)
    return dias, pendencias, avisos, tot


async def _colab(cid):
    try:
        c = await ajard_query("SELECT id, nome, apelido, usuario_id, situacao FROM rh.colaboradores WHERE id=%s::uuid AND ativo=true", (cid,), fetch="one")
    except Exception:
        c = None
    if not c:
        raise HTTPException(status_code=404, detail="Colaborador não encontrado")
    return c


# ══════════════════════════════════════════════════════════════
# ROTAS
# ══════════════════════════════════════════════════════════════
@router.get("/rh/api/comissoes/eu")
async def comissoes_eu(payload=Depends(verificar_token)):
    """A tela pergunta se mostra o que é do fechamento. Quem não tem recebe só 'pode: false'."""
    pode = await tem_fechamento(payload)
    if pode:
        await garantir_comissoes()
    return {"pode": pode}


# ── Remuneração do colaborador (aba da ficha) ──
@router.get("/rh/api/comissoes/remuneracao/{cid}")
async def remuneracao_listar(cid: str, payload=Depends(verificar_fechamento)):
    await garantir_comissoes()
    await _colab(cid)
    rows = await ajard_query("SELECT id, vigencia_de, valor_hora, valor_metro, comissiona_hora, criado_por FROM rh.remuneracao WHERE colaborador_id=%s::uuid ORDER BY vigencia_de DESC", (cid,))
    return [{"id": str(r["id"]), "vigencia_de": str(r["vigencia_de"]), "valor_hora": float(r["valor_hora"]), "valor_metro": float(r["valor_metro"]),
             "comissiona_hora": bool(r["comissiona_hora"])} for r in rows or []]


@router.post("/rh/api/comissoes/remuneracao/{cid}")
async def remuneracao_salvar(cid: str, request: Request, payload=Depends(verificar_fechamento)):
    """Grava a remuneração a partir de uma data. Mesma data = corrige a que existe; data nova = reajuste (a anterior fica)."""
    await garantir_comissoes()
    await _colab(cid)
    d = await request.json()
    vig = _dia(d.get("vigencia_de"), "a data de início (vale a partir de)")
    vh = _num(d.get("valor_hora"), "o valor da hora", 1000) or 0
    vm = _num(d.get("valor_metro"), "o valor do metro", 1000) or 0
    com = d.get("comissiona_hora", True) is not False
    if vh == 0 and vm == 0:
        raise HTTPException(status_code=400, detail="Informe o valor da hora ou o valor do metro")
    await ajard_query(
        """INSERT INTO rh.remuneracao (colaborador_id, vigencia_de, valor_hora, valor_metro, comissiona_hora, criado_por)
           VALUES (%s::uuid, %s, %s, %s, %s, %s)
           ON CONFLICT (colaborador_id, vigencia_de) DO UPDATE
           SET valor_hora=EXCLUDED.valor_hora, valor_metro=EXCLUDED.valor_metro, comissiona_hora=EXCLUDED.comissiona_hora, criado_por=EXCLUDED.criado_por, criado_em=now()""",
        (cid, vig, vh, vm, com, _quem(payload)), fetch="none")
    return {"ok": True}


@router.delete("/rh/api/comissoes/remuneracao-item/{rid}")
async def remuneracao_excluir(rid: str, payload=Depends(verificar_fechamento)):
    await garantir_comissoes()
    try:
        await ajard_query("DELETE FROM rh.remuneracao WHERE id=%s::uuid", (rid,), fetch="none")
    except Exception:
        raise HTTPException(status_code=404, detail="Registro não encontrado")
    return {"ok": True}


# ── Conferência do mês ──
@router.get("/rh/api/comissoes/operadores")
async def operadores_do_mes(mes: str, payload=Depends(verificar_fechamento)):
    """Quem aparece: colaborador com login que tem remuneração cadastrada OU registro próprio no mês."""
    await garantir_comissoes()
    ini, fim = _mes(mes)
    cols = await ajard_query(
        """SELECT c.id, c.nome, c.usuario_id FROM rh.colaboradores c
           WHERE c.ativo = true AND c.usuario_id IS NOT NULL
             AND (EXISTS (SELECT 1 FROM rh.remuneracao r WHERE r.colaborador_id = c.id)
               OR EXISTS (SELECT 1 FROM operacional.partes_diarias pd WHERE pd.operador_id = c.usuario_id AND pd.ativo = true
                          AND pd.data BETWEEN %s AND %s AND COALESCE(pd.vinculo_operador,'proprio') = 'proprio'))
           ORDER BY c.nome""", (ini, fim)) or []
    taxas = await _taxas([str(c["id"]) for c in cols], fim)
    regs = await _registros([c["usuario_id"] for c in cols], ini, fim)
    fer = await _feriados(ini, fim)
    vds = {}
    if cols:
        for r in await ajard_query("SELECT colaborador_id, data, valor_dia FROM rh.comissao_dias WHERE data BETWEEN %s AND %s AND colaborador_id = ANY(%s::uuid[])",
                                   (ini, fim, [str(c["id"]) for c in cols])) or []:
            vds.setdefault(str(r["colaborador_id"]), {})[r["data"]] = r["valor_dia"]
    saida = []
    for c in cols:
        cid, taxa = str(c["id"]), taxas.get(str(c["id"]))
        meus = [r for r in regs if str(r["operador_id"]) == str(c["usuario_id"])]
        _, pend, avis, tot = _montar(ini, fim, meus, vds.get(cid, {}), fer, taxa)
        saida.append({"colaborador_id": cid, "nome": c["nome"], "tem_remuneracao": bool(taxa), "registros": len(meus),
                      "pendencias": len(pend), "avisos": len(avis), "totais": tot})
    return {"mes": str(ini)[:7], "operadores": saida}


@router.get("/rh/api/comissoes/conferencia")
async def conferencia(colaborador_id: str, mes: str, payload=Depends(verificar_fechamento)):
    await garantir_comissoes()
    ini, fim = _mes(mes)
    c = await _colab(colaborador_id)
    cid = str(c["id"])
    taxa = (await _taxas([cid], fim)).get(cid)
    regs = await _registros([c["usuario_id"]], ini, fim) if c.get("usuario_id") else []
    vds = {r["data"]: r["valor_dia"] for r in await ajard_query(
        "SELECT data, valor_dia FROM rh.comissao_dias WHERE colaborador_id=%s::uuid AND data BETWEEN %s AND %s", (cid, ini, fim)) or []}
    dias, pend, avis, tot = _montar(ini, fim, regs, vds, await _feriados(ini, fim), taxa)
    return {"colaborador": {"id": cid, "nome": c["nome"], "tem_login": bool(c.get("usuario_id"))}, "mes": str(ini)[:7],
            "remuneracao": taxa, "dias": dias, "pendencias": pend, "avisos": avis, "totais": tot}


@router.put("/rh/api/comissoes/registro/{pid}")
async def registro_horas(pid: str, request: Request, payload=Depends(verificar_fechamento)):
    """Fixa as horas de comissão de um registro. Vazio = volta a valer a sugestão do sistema."""
    await garantir_comissoes()
    d = await request.json()
    h = _num(d.get("horas"), "as horas", 24)
    try:
        r = await ajard_query("UPDATE operacional.partes_diarias SET horas_comissao_manual=%s WHERE id=%s::uuid AND ativo=true RETURNING id", (h, pid), fetch="one")
    except Exception:
        r = None
    if not r:
        raise HTTPException(status_code=404, detail="Registro não encontrado")
    return {"ok": True, "horas": h}


@router.put("/rh/api/comissoes/dia")
async def valor_do_dia(request: Request, payload=Depends(verificar_fechamento)):
    """Valor do dia (plantão, diária diferenciada). Com ele, as horas daquele dia não são pagas. Vazio = apaga."""
    await garantir_comissoes()
    d = await request.json()
    c = await _colab(str(d.get("colaborador_id") or ""))
    dia = _dia(d.get("data"))
    v = _num(d.get("valor"), "o valor do dia", 100000)
    if v is None or v == 0:
        await ajard_query("DELETE FROM rh.comissao_dias WHERE colaborador_id=%s AND data=%s", (c["id"], dia), fetch="none")
        return {"ok": True, "valor": None}
    await ajard_query(
        """INSERT INTO rh.comissao_dias (colaborador_id, data, valor_dia, digitado_por) VALUES (%s, %s, %s, %s)
           ON CONFLICT (colaborador_id, data) DO UPDATE SET valor_dia=EXCLUDED.valor_dia, digitado_por=EXCLUDED.digitado_por, digitado_em=now()""",
        (c["id"], dia, v, _quem(payload)), fetch="none")
    return {"ok": True, "valor": v}


# ── Feriados (os de data fixa já vêm prontos; aqui entram os móveis e os da cidade) ──
@router.get("/rh/api/comissoes/feriados")
async def feriados_listar(ano: int, payload=Depends(verificar_fechamento)):
    await garantir_comissoes()
    if not 2000 <= ano <= 2100:
        raise HTTPException(status_code=400, detail="Ano inválido")
    cad = {r["data"]: r["descricao"] for r in await ajard_query(
        "SELECT data, descricao FROM rh.comissao_feriados WHERE data BETWEEN %s AND %s", (_date(ano, 1, 1), _date(ano, 12, 31))) or []}
    itens = [{"data": str(_date(ano, m, d)), "descricao": n, "fixo": True} for (m, d), n in FERIADOS_FIXOS.items() if _date(ano, m, d) not in cad]
    itens += [{"data": str(k), "descricao": v, "fixo": False} for k, v in cad.items()]
    return sorted(itens, key=lambda x: x["data"])


@router.post("/rh/api/comissoes/feriados")
async def feriado_salvar(request: Request, payload=Depends(verificar_fechamento)):
    await garantir_comissoes()
    d = await request.json()
    dia = _dia(d.get("data"))
    desc = str(d.get("descricao") or "").strip()[:80]
    if not desc:
        raise HTTPException(status_code=400, detail="Informe o nome do feriado")
    await ajard_query("""INSERT INTO rh.comissao_feriados (data, descricao, criado_por) VALUES (%s, %s, %s)
                         ON CONFLICT (data) DO UPDATE SET descricao=EXCLUDED.descricao""", (dia, desc, _quem(payload)), fetch="none")
    return {"ok": True}


@router.delete("/rh/api/comissoes/feriados/{data}")
async def feriado_excluir(data: str, payload=Depends(verificar_fechamento)):
    await garantir_comissoes()
    await ajard_query("DELETE FROM rh.comissao_feriados WHERE data=%s", (_dia(data),), fetch="none")
    return {"ok": True}
