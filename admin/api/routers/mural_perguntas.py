"""routers.mural_perguntas — Mural › PERGUNTA com resposta Sim / Não (01/12/2026).

Para que serve: confirmar presença em confraternização, treinamento, hora extra, interesse em algo — qualquer
situação em que a gestão precisa de uma resposta de cada pessoa e do total. Com "resposta certa" vira QUIZ
(ex.: questão de NR): a pessoa responde uma vez só e vê na hora se acertou; o relatório traz o acerto.
Cada pergunta tem um ASSUNTO (segurança ou empresa), que decide em qual relatório mensal ela entra.

Regras (o servidor é quem decide; a tela só avisa):
  · quem publica: quem tem o módulo "Mural — Publicar avisos" (mesma permissão dos avisos);
  · quem responde: só quem está no público da pergunta (todos, por perfil ou uma pessoa), como nos avisos;
  · uma resposta por pessoa; pode trocar até o prazo; depois do prazo o servidor recusa;
  · QUIZ (tem resposta certa): vale a primeira resposta — o servidor recusa a troca e a gestão não lança por ninguém;
  · a gestão pode lançar a resposta de quem avisou por fora (com ou sem login) — fica marcado "lançado por";
  · cada pessoa enxerga só a própria resposta; a lista completa é só de quem publica;
  · no relatório mensal do Mural a pergunta entra conforme o assunto: "seguranca" vai para o de Alertas de
    Segurança (PGR); "empresa" fica fora dele.
Rotas sob /api/mural-perguntas (prefixo próprio, para não colidir com /api/mural/{id}).
"""
import io
import re
from datetime import datetime, date
from fastapi import APIRouter, Request, HTTPException, Depends
from fastapi.responses import StreamingResponse

from core.db import ajard_query
from core.auth import verificar_token
from core.notificar import notificar as _notificar
from routers.sistema import _aviso_para, _publico_do_aviso, _login_de, verificar_mural_publicar

router = APIRouter()
_OK = False
_HOJE_SQL = "(now() AT TIME ZONE 'America/Sao_Paulo')::date"   # o prazo vale pelo dia de Brasília


async def _garantir():
    """Tabelas da pergunta e das respostas. Idempotente, roda 1x por processo."""
    global _OK
    if _OK:
        return
    for sql in (
        """CREATE TABLE IF NOT EXISTS public.mural_perguntas (
               id SERIAL PRIMARY KEY,
               titulo TEXT NOT NULL,
               mensagem TEXT NOT NULL DEFAULT '',
               perfis TEXT NOT NULL DEFAULT '',
               destinatario TEXT NOT NULL DEFAULT '',
               rotulo_sim TEXT NOT NULL DEFAULT 'Sim',
               rotulo_nao TEXT NOT NULL DEFAULT 'Não',
               pede_quantidade BOOLEAN NOT NULL DEFAULT false,
               rotulo_quantidade TEXT NOT NULL DEFAULT '',
               prazo DATE NOT NULL,
               criado_por TEXT NOT NULL DEFAULT '',
               criado_por_login TEXT NOT NULL DEFAULT '',
               criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
               ativo BOOLEAN NOT NULL DEFAULT true)""",
        """CREATE TABLE IF NOT EXISTS public.mural_respostas (
               id SERIAL PRIMARY KEY,
               pergunta_id INTEGER NOT NULL REFERENCES public.mural_perguntas(id) ON DELETE CASCADE,
               usuario_login TEXT NOT NULL,
               usuario_id UUID,
               nome_manual TEXT NOT NULL DEFAULT '',
               resposta BOOLEAN NOT NULL,
               quantidade INTEGER,
               respondido_em TIMESTAMPTZ NOT NULL DEFAULT now(),
               lancado_por TEXT NOT NULL DEFAULT '',
               UNIQUE (pergunta_id, usuario_login))""",
        "ALTER TABLE public.mural_perguntas ADD COLUMN IF NOT EXISTS imagem_path TEXT NOT NULL DEFAULT ''",   # arte do convite (opcional)
        "ALTER TABLE public.mural_perguntas ADD COLUMN IF NOT EXISTS assunto TEXT NOT NULL DEFAULT 'empresa'",       # seguranca | empresa
        "ALTER TABLE public.mural_perguntas ADD COLUMN IF NOT EXISTS resposta_certa BOOLEAN",                        # preenchida = quiz
        "ALTER TABLE public.mural_perguntas ADD COLUMN IF NOT EXISTS bloqueia_checklist BOOLEAN NOT NULL DEFAULT false",  # exigir antes do checklist
    ):
        try:
            await ajard_query(sql, fetch="none")
        except Exception as e:
            print(f"[mural perguntas] {e}")
    _OK = True


def _img_url(path):
    """Endereço da imagem no Storage (mesmo lugar das imagens dos avisos: POST /api/mural/imagem)."""
    if not path:
        return ""
    try:
        from core.storage import storage_url
        return storage_url(path) or ""
    except Exception:
        return ""


def _txt(v, limite):
    return str(v or "").strip()[:limite]


def _data(v, o_que):
    try:
        return datetime.strptime(str(v or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{o_que} inválido — escolha a data no calendário")


async def _hoje() -> date:
    r = await ajard_query(f"SELECT {_HOJE_SQL} AS d", fetch="one")
    return r["d"]


async def _pergunta(pid, so_ativa=True):
    await _garantir()
    r = await ajard_query("SELECT * FROM public.mural_perguntas WHERE id=%s" + (" AND ativo=true" if so_ativa else ""), (pid,), fetch="one")
    if not r:
        raise HTTPException(status_code=404, detail="Pergunta não encontrada")
    return r


def _resp_txt(b):
    return "sim" if b else "nao"


def _campos(d, hoje, novo):
    titulo = _txt(d.get("titulo"), 200)
    if not titulo:
        raise HTTPException(status_code=400, detail="Escreva a pergunta (título)")
    prazo = _data(d.get("prazo"), "Prazo de resposta")
    if novo and prazo < hoje:
        raise HTTPException(status_code=400, detail="O prazo de resposta não pode ser uma data que já passou")
    certa = str(d.get("resposta_certa") or "").strip().lower()
    if certa not in ("", "sim", "nao", "não"):
        raise HTTPException(status_code=400, detail="Resposta certa inválida — escolha Sim, Não ou deixe sem (não é quiz)")
    certa = None if not certa else (certa == "sim")
    assunto = str(d.get("assunto") or "empresa").strip().lower()
    if assunto not in ("seguranca", "empresa"):
        raise HTTPException(status_code=400, detail="Assunto inválido — escolha Segurança ou Empresa")
    pede = bool(d.get("pede_quantidade")) and certa is None   # quiz não pede quantidade
    rq = _txt(d.get("rotulo_quantidade"), 120)
    if pede and not rq:
        raise HTTPException(status_code=400, detail="Escreva a pergunta da quantidade (ex.: Quantas pessoas no total, contando você?)")
    return {
        "titulo": titulo, "mensagem": _txt(d.get("mensagem"), 4000),
        "perfis": _txt(d.get("perfis"), 500), "destinatario": _txt(d.get("destinatario"), 200),
        "rotulo_sim": _txt(d.get("rotulo_sim"), 30) or "Sim", "rotulo_nao": _txt(d.get("rotulo_nao"), 30) or "Não",
        "pede_quantidade": pede, "rotulo_quantidade": rq if pede else "", "prazo": prazo,
        "imagem_path": _txt(d.get("imagem_path"), 400),
        "assunto": assunto, "resposta_certa": certa, "bloqueia_checklist": bool(d.get("bloqueia_checklist")),
    }


def _acertou(p, resposta):
    """None quando não é quiz ou não há resposta."""
    if p.get("resposta_certa") is None or resposta is None:
        return None
    return bool(resposta) == bool(p["resposta_certa"])


def _quantidade(p, resposta, bruto):
    """Quantidade só existe em resposta Sim de pergunta que pede quantidade (1 a 99)."""
    if not (p["pede_quantidade"] and resposta):
        return None
    try:
        q = int(str(bruto if bruto not in (None, "") else 1).strip())
    except ValueError:
        raise HTTPException(status_code=400, detail="Quantidade inválida — use um número inteiro")
    if q < 1 or q > 99:
        raise HTTPException(status_code=400, detail="Quantidade deve ficar entre 1 e 99")
    return q


def _ler_resposta(d):
    r = str(d.get("resposta") or "").strip().lower()
    if r not in ("sim", "nao", "não"):
        raise HTTPException(status_code=400, detail="Resposta inválida — escolha Sim ou Não")
    return r == "sim"


# ─── Para QUALQUER pessoa logada (mesmo sem nenhum módulo) ────────────────────────────────────────────
@router.get("/api/mural-perguntas/minhas")
async def minhas_perguntas(entrada: int = 0, payload=Depends(verificar_token)):
    """Perguntas abertas (ativas e dentro do prazo) que são para mim, com a minha resposta, se já dei.
    É o que o aplicativo consulta ao entrar para mostrar a pergunta na tela.
    (02/12/2026) entrada=1 é a consulta do POPUP: para quem está afastado (férias, atestado) vem vazia — a pergunta
    continua em Minha conta › Mural, mas não salta na tela de quem está de descanso."""
    await _garantir()
    login, perfil = _login_de(payload), payload.get("perfil", "")
    if entrada:
        from core.acesso_politica import esta_afastado
        if await esta_afastado(login):
            return []
    rows = await ajard_query(
        f"""SELECT p.*, r.resposta AS r_resposta, r.quantidade AS r_quantidade, r.respondido_em AS r_quando
              FROM public.mural_perguntas p
              LEFT JOIN public.mural_respostas r ON r.pergunta_id = p.id AND r.usuario_login = %s
             WHERE p.ativo = true AND p.prazo >= {_HOJE_SQL}
             ORDER BY p.prazo, p.id""", (login,)) or []
    out = []
    for p in rows:
        if not _aviso_para(p, perfil, login):
            continue
        out.append({
            "id": p["id"], "titulo": p["titulo"], "mensagem": p["mensagem"],
            "rotulo_sim": p["rotulo_sim"], "rotulo_nao": p["rotulo_nao"],
            "pede_quantidade": bool(p["pede_quantidade"]), "rotulo_quantidade": p["rotulo_quantidade"],
            "prazo": p["prazo"].isoformat(), "criado_por": p["criado_por"], "imagem_url": _img_url(p.get("imagem_path")),
            "assunto": p["assunto"], "quiz": p["resposta_certa"] is not None, "bloqueia_checklist": bool(p["bloqueia_checklist"]),
            # a resposta certa só vai para a tela de quem JÁ respondeu
            "minha": None if p["r_resposta"] is None else {
                "resposta": _resp_txt(p["r_resposta"]), "quantidade": p["r_quantidade"],
                "quando": p["r_quando"].isoformat() if p["r_quando"] else "",
                "acertou": _acertou(p, p["r_resposta"]),
                "resposta_certa": None if p["resposta_certa"] is None else _resp_txt(p["resposta_certa"])},
        })
    return out


@router.post("/api/mural-perguntas/{pid}/responder")
async def responder(pid: int, request: Request, payload=Depends(verificar_token)):
    """Minha resposta (Sim/Não). Pode trocar até o prazo; depois dele o servidor recusa."""
    d = await request.json()
    p = await _pergunta(pid)
    login = _login_de(payload)
    if not _aviso_para(p, payload.get("perfil", ""), login):
        raise HTTPException(status_code=403, detail="Esta pergunta não é para o seu perfil")
    if p["prazo"] < await _hoje():
        raise HTTPException(status_code=400, detail=f"Prazo encerrado em {p['prazo']:%d/%m/%Y} — fale com quem publicou")
    resposta = _ler_resposta(d)
    qtd = _quantidade(p, resposta, d.get("quantidade"))
    quiz = p["resposta_certa"] is not None
    if quiz and await ajard_query("SELECT 1 AS x FROM public.mural_respostas WHERE pergunta_id=%s AND usuario_login=%s", (pid, login), fetch="one"):
        raise HTTPException(status_code=400, detail="Você já respondeu. No quiz vale a primeira resposta.")
    u = await ajard_query("SELECT id FROM public.usuarios_garra WHERE login=%s AND ativo=true", (login,), fetch="one")
    await ajard_query(
        """INSERT INTO public.mural_respostas (pergunta_id, usuario_login, usuario_id, resposta, quantidade)
           VALUES (%s,%s,%s,%s,%s)
           ON CONFLICT (pergunta_id, usuario_login) DO UPDATE
              SET resposta=EXCLUDED.resposta, quantidade=EXCLUDED.quantidade, respondido_em=now(), lancado_por=''""",
        (pid, login, (u or {}).get("id"), resposta, qtd), fetch="none")
    return {"ok": True, "resposta": _resp_txt(resposta), "quantidade": qtd, "quiz": quiz,
            "acertou": _acertou(p, resposta), "resposta_certa": _resp_txt(p["resposta_certa"]) if quiz else None}


# ─── Gestão (módulo "Mural — Publicar avisos") ───────────────────────────────────────────────────────
@router.get("/api/mural-perguntas")
async def listar(payload=Depends(verificar_mural_publicar)):
    """Todas as perguntas (abertas e encerradas), da mais nova para a mais antiga, com a contagem."""
    await _garantir()
    hoje = await _hoje()
    rows = await ajard_query(
        """SELECT p.*,
                  (SELECT count(*) FROM public.mural_respostas r WHERE r.pergunta_id=p.id AND r.resposta)::int AS sim,
                  (SELECT count(*) FROM public.mural_respostas r WHERE r.pergunta_id=p.id AND NOT r.resposta)::int AS nao,
                  (SELECT coalesce(sum(coalesce(r.quantidade,1)),0) FROM public.mural_respostas r WHERE r.pergunta_id=p.id AND r.resposta)::int AS total_pessoas,
                  (SELECT count(*) FROM public.mural_respostas r WHERE r.pergunta_id=p.id AND r.resposta = p.resposta_certa)::int AS acertos
             FROM public.mural_perguntas p WHERE p.ativo=true ORDER BY p.criado_em DESC""") or []
    return [{
        "id": p["id"], "titulo": p["titulo"], "mensagem": p["mensagem"], "perfis": p["perfis"], "destinatario": p["destinatario"],
        "rotulo_sim": p["rotulo_sim"], "rotulo_nao": p["rotulo_nao"], "pede_quantidade": bool(p["pede_quantidade"]),
        "rotulo_quantidade": p["rotulo_quantidade"], "prazo": p["prazo"].isoformat(), "encerrada": p["prazo"] < hoje,
        "criado_por": p["criado_por"], "criado_em": p["criado_em"].isoformat() if p["criado_em"] else "",
        "imagem_path": p.get("imagem_path") or "", "imagem_url": _img_url(p.get("imagem_path")),
        "assunto": p["assunto"], "bloqueia_checklist": bool(p["bloqueia_checklist"]),
        "quiz": p["resposta_certa"] is not None, "resposta_certa": None if p["resposta_certa"] is None else _resp_txt(p["resposta_certa"]),
        "sim": p["sim"], "nao": p["nao"], "total_pessoas": p["total_pessoas"], "acertos": p["acertos"],
    } for p in rows]


@router.post("/api/mural-perguntas")
async def criar(request: Request, payload=Depends(verificar_mural_publicar)):
    await _garantir()
    c = _campos(await request.json(), await _hoje(), novo=True)
    row = await ajard_query(
        """INSERT INTO public.mural_perguntas (titulo, mensagem, perfis, destinatario, rotulo_sim, rotulo_nao,
                                                pede_quantidade, rotulo_quantidade, prazo, criado_por, criado_por_login, imagem_path,
                                                assunto, resposta_certa, bloqueia_checklist)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (c["titulo"], c["mensagem"], c["perfis"], c["destinatario"], c["rotulo_sim"], c["rotulo_nao"],
         c["pede_quantidade"], c["rotulo_quantidade"], c["prazo"], payload.get("nome", ""), _login_de(payload), c["imagem_path"],
         c["assunto"], c["resposta_certa"], c["bloqueia_checklist"]), fetch="one")
    pid = (row or {}).get("id")
    try:   # sino/push para o público; o link abre a pergunta no aplicativo
        ids = [u["id"] for u in await _publico_do_aviso(c)]
        if ids:
            await _notificar("mural_novo", "📌 Pergunta no Mural",
                             f"{c['titulo']} — responda até {c['prazo']:%d/%m}", f"/mobile?pergunta={pid}",
                             apenas=ids, chave=f"mural-pergunta:{pid}")
    except Exception as e:
        print(f"[mural pergunta nova] notificação falhou: {e}")
    return {"ok": True, "id": pid}


@router.put("/api/mural-perguntas/{pid}")
async def editar(pid: int, request: Request, payload=Depends(verificar_mural_publicar)):
    """Edita a pergunta. As respostas já dadas ficam; se a quantidade deixar de ser pedida, ela é limpa."""
    await _pergunta(pid)
    c = _campos(await request.json(), await _hoje(), novo=False)
    await ajard_query(
        """UPDATE public.mural_perguntas SET titulo=%s, mensagem=%s, perfis=%s, destinatario=%s, rotulo_sim=%s, rotulo_nao=%s,
                  pede_quantidade=%s, rotulo_quantidade=%s, prazo=%s, imagem_path=%s,
                  assunto=%s, resposta_certa=%s, bloqueia_checklist=%s WHERE id=%s""",
        (c["titulo"], c["mensagem"], c["perfis"], c["destinatario"], c["rotulo_sim"], c["rotulo_nao"],
         c["pede_quantidade"], c["rotulo_quantidade"], c["prazo"], c["imagem_path"],
         c["assunto"], c["resposta_certa"], c["bloqueia_checklist"], pid), fetch="none")
    if not c["pede_quantidade"]:
        await ajard_query("UPDATE public.mural_respostas SET quantidade=NULL WHERE pergunta_id=%s", (pid,), fetch="none")
    return {"ok": True}


@router.delete("/api/mural-perguntas/{pid}")
async def remover(pid: int, payload=Depends(verificar_mural_publicar)):
    """Tira a pergunta do ar (as respostas ficam guardadas no banco)."""
    await _pergunta(pid)
    await ajard_query("UPDATE public.mural_perguntas SET ativo=false WHERE id=%s", (pid,), fetch="none")
    return {"ok": True}


async def _relatorio(pid):
    p = await _pergunta(pid, so_ativa=False)
    publico = await _publico_do_aviso(p)
    resp = await ajard_query("SELECT * FROM public.mural_respostas WHERE pergunta_id=%s", (pid,)) or []
    por_login = {r["usuario_login"]: r for r in resp}
    linhas, vistos = [], set()

    def _linha(nome, perfil, login, r, com_login=True):
        return {"nome": nome, "perfil": perfil, "login": login if com_login else "", "com_login": com_login,
                "resposta": None if r is None else _resp_txt(r["resposta"]),
                "quantidade": None if r is None else r["quantidade"],
                "quando": r["respondido_em"].isoformat() if r and r["respondido_em"] else "",
                "acertou": None if r is None else _acertou(p, r["resposta"]),
                "lancado_por": (r or {}).get("lancado_por") or "", "resposta_id": (r or {}).get("id")}

    for u in publico:
        vistos.add(u["login"])
        linhas.append(_linha(u["nome"], u.get("perfil") or "", u["login"], por_login.get(u["login"])))
    for r in resp:   # respondeu e já não está no público (mudou de perfil/desativado) ou foi lançado sem login
        if r["usuario_login"] in vistos:
            continue
        manual = r["usuario_login"].startswith("manual:")
        linhas.append(_linha(r["nome_manual"] or r["usuario_login"], "sem login" if manual else "", r["usuario_login"], r, com_login=not manual))
    linhas.sort(key=lambda x: ({"sim": 0, "nao": 1, None: 2}[x["resposta"]], (x["nome"] or "").lower()))
    sim = [x for x in linhas if x["resposta"] == "sim"]
    quiz = p["resposta_certa"] is not None
    acertos = sum(1 for x in linhas if x["acertou"] is True)
    respondidas = sum(1 for x in linhas if x["resposta"] is not None)
    return {
        "pergunta": {"id": p["id"], "titulo": p["titulo"], "mensagem": p["mensagem"], "rotulo_sim": p["rotulo_sim"],
                     "rotulo_nao": p["rotulo_nao"], "pede_quantidade": bool(p["pede_quantidade"]),
                     "rotulo_quantidade": p["rotulo_quantidade"], "prazo": p["prazo"].isoformat(),
                     "encerrada": p["prazo"] < await _hoje(), "ativo": bool(p["ativo"]), "criado_por": p["criado_por"],
                     "assunto": p["assunto"], "quiz": quiz, "resposta_certa": _resp_txt(p["resposta_certa"]) if quiz else None},
        "resumo": {"sim": len(sim), "nao": sum(1 for x in linhas if x["resposta"] == "nao"),
                   "sem_resposta": sum(1 for x in linhas if x["resposta"] is None),
                   "total_pessoas": sum((x["quantidade"] or 1) for x in sim), "publico": len(publico),
                   "acertos": acertos if quiz else None, "erros": (respondidas - acertos) if quiz else None,
                   "pct_acerto": (round(100 * acertos / respondidas) if respondidas else 0) if quiz else None},
        "linhas": linhas,
    }


@router.get("/api/mural-perguntas/{pid}/respostas")
async def respostas(pid: int, payload=Depends(verificar_mural_publicar)):
    """Relatório da pergunta: quem disse Sim, quem disse Não, quem não respondeu e o total de pessoas."""
    return await _relatorio(pid)


@router.post("/api/mural-perguntas/{pid}/lancar")
async def lancar(pid: int, request: Request, payload=Depends(verificar_mural_publicar)):
    """A gestão registra a resposta de quem avisou por fora: alguém do público (login) ou um nome sem login.
    Vale mesmo depois do prazo. Fica marcado quem lançou."""
    d = await request.json()
    p = await _pergunta(pid)
    if p["resposta_certa"] is not None:
        raise HTTPException(status_code=400, detail="Quiz: só a própria pessoa responde")
    resposta = _ler_resposta(d)
    qtd = _quantidade(p, resposta, d.get("quantidade"))
    quem = payload.get("nome") or _login_de(payload)
    login = _txt(d.get("usuario_login"), 200)
    if login:
        u = next((x for x in await _publico_do_aviso(p) if x["login"] == login), None)
        if not u:
            raise HTTPException(status_code=400, detail="Essa pessoa não está no público desta pergunta")
        chave, uid, nome = login, u["id"], ""
    else:
        nome = re.sub(r"\s+", " ", _txt(d.get("nome"), 120))
        if len(nome) < 3:
            raise HTTPException(status_code=400, detail="Escolha a pessoa ou escreva o nome de quem não tem login")
        chave, uid = "manual:" + nome.lower(), None
    await ajard_query(
        """INSERT INTO public.mural_respostas (pergunta_id, usuario_login, usuario_id, nome_manual, resposta, quantidade, lancado_por)
           VALUES (%s,%s,%s,%s,%s,%s,%s)
           ON CONFLICT (pergunta_id, usuario_login) DO UPDATE
              SET resposta=EXCLUDED.resposta, quantidade=EXCLUDED.quantidade, respondido_em=now(), lancado_por=EXCLUDED.lancado_por""",
        (pid, chave, uid, nome, resposta, qtd, quem), fetch="none")
    return {"ok": True}


@router.delete("/api/mural-perguntas/{pid}/respostas/{rid}")
async def apagar_lancada(pid: int, rid: int, payload=Depends(verificar_mural_publicar)):
    """Desfaz uma resposta LANÇADA pela gestão (erro de digitação). A resposta dada pela própria pessoa não se apaga aqui."""
    r = await ajard_query("SELECT lancado_por FROM public.mural_respostas WHERE id=%s AND pergunta_id=%s", (rid, pid), fetch="one")
    if not r:
        raise HTTPException(status_code=404, detail="Resposta não encontrada")
    if not (r["lancado_por"] or "").strip():
        raise HTTPException(status_code=400, detail="Esta resposta foi dada pela própria pessoa — só ela pode trocar")
    await ajard_query("DELETE FROM public.mural_respostas WHERE id=%s", (rid,), fetch="none")
    return {"ok": True}


@router.get("/api/mural-perguntas/{pid}/excel")
async def excel(pid: int, payload=Depends(verificar_mural_publicar)):
    import openpyxl
    from openpyxl.styles import Font, Alignment, PatternFill
    d = await _relatorio(pid)
    p, rs = d["pergunta"], d["resumo"]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Respostas"
    ws.append([p["titulo"]])
    ws["A1"].font = Font(bold=True, size=12, color="1A2A5E")
    ws.append([f"Prazo: {p['prazo'][8:10]}/{p['prazo'][5:7]}/{p['prazo'][:4]} · {p['rotulo_sim']}: {rs['sim']} · {p['rotulo_nao']}: {rs['nao']} · "
               f"Sem resposta: {rs['sem_resposta']} · Total de pessoas: {rs['total_pessoas']}"
               + (f" · Resposta certa: {p['rotulo_sim'] if p['resposta_certa'] == 'sim' else p['rotulo_nao']} · Acertos: {rs['acertos']} ({rs['pct_acerto']}%)" if p["quiz"] else "")])
    cab = ["Nome", "Perfil", "Resposta", "Quantidade", "Respondido em", "Lançado por"] + (["Acertou"] if p["quiz"] else [])
    ws.append(cab)
    for i in range(1, len(cab) + 1):
        c = ws.cell(row=3, column=i)
        c.fill = PatternFill("solid", fgColor="1A2A5E")
        c.font = Font(bold=True, color="FFFFFF", size=10)
        c.alignment = Alignment(horizontal="center")
    rot = {"sim": p["rotulo_sim"], "nao": p["rotulo_nao"], None: "Sem resposta"}
    for x in d["linhas"]:
        quando = ""
        if x["quando"]:
            try:
                from zoneinfo import ZoneInfo
                quando = datetime.fromisoformat(x["quando"]).astimezone(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M")
            except Exception:
                quando = x["quando"][:16].replace("T", " ")
        ws.append([x["nome"], x["perfil"], rot[x["resposta"]],
                   (x["quantidade"] or 1) if x["resposta"] == "sim" else None, quando, x["lancado_por"]]
                  + ([{True: "Sim", False: "Não", None: ""}[x["acertou"]]] if p["quiz"] else []))
    for col, larg in zip("ABCDEF", (36, 18, 16, 12, 18, 24)):
        ws.column_dimensions[col].width = larg
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="pergunta-mural-{pid}.xlsx"'})


# ─── Para o relatório mensal do Mural (routers.sistema › /api/mural/relatorio) ───────────────────────
async def perguntas_do_mes(ini, fim, assunto):
    """Perguntas publicadas no período, no mesmo formato dos avisos do relatório mensal: público, quem respondeu
    (com data), quem falta e, no quiz, o acerto. assunto: 'seguranca' | 'empresa' | 'todos'."""
    await _garantir()
    rows = await ajard_query(
        "SELECT * FROM public.mural_perguntas WHERE criado_em >= %s AND criado_em < %s"
        + ("" if assunto == "todos" else " AND assunto = %s") + " ORDER BY criado_em",
        (ini, fim) if assunto == "todos" else (ini, fim, assunto)) or []
    out = []
    for p in rows:
        publico = await _publico_do_aviso(p)
        resp = {r["usuario_login"]: r for r in await ajard_query("SELECT * FROM public.mural_respostas WHERE pergunta_id=%s", (p["id"],)) or []}
        quiz = p["resposta_certa"] is not None
        confs, pend = [], []
        for u in publico:
            r = resp.get(u["login"])
            if r:
                confs.append({"login": u["login"], "nome": u["nome"], "perfil": u.get("perfil") or "",
                              "quando": r["respondido_em"].isoformat(), "acertou": _acertou(p, r["resposta"])})
            else:
                pend.append({"login": u["login"], "nome": u["nome"], "perfil": u.get("perfil") or ""})
        acertos = sum(1 for c in confs if c["acertou"])
        out.append({
            "id": p["id"], "tipo": "quiz" if quiz else "pergunta", "assunto": p["assunto"], "titulo": p["titulo"],
            "criado_em": p["criado_em"].isoformat(), "criado_por": p["criado_por"],
            "perfis": (p["perfis"] or "").strip() or "todos", "destinatario": (p["destinatario"] or "").strip(),
            "ativo": bool(p["ativo"]), "bloqueia_checklist": bool(p["bloqueia_checklist"]),
            "tem_imagem": bool(p.get("imagem_path")), "tem_audio": False,
            "publico": len(publico), "confirmados": len(confs), "pct": round(100 * len(confs) / len(publico)) if publico else 0,
            "confirmaram": confs, "pendentes": pend,
            "acertos": acertos if quiz else None, "pct_acerto": (round(100 * acertos / len(confs)) if confs else 0) if quiz else None,
        })
    return out


# ─── Lembrete: quem não respondeu é avisado uma vez na véspera e uma vez no dia do prazo ─────────────
async def lembretes_pendentes():
    await _garantir()
    rows = await ajard_query(
        f"""SELECT *, (prazo - {_HOJE_SQL}) AS faltam FROM public.mural_perguntas
             WHERE ativo=true AND prazo - {_HOJE_SQL} IN (0, 1)""") or []
    n = 0
    for p in rows:
        ja = {r["usuario_login"] for r in await ajard_query("SELECT usuario_login FROM public.mural_respostas WHERE pergunta_id=%s", (p["id"],)) or []}
        quando = "hoje" if int(p["faltam"]) == 0 else "amanhã"
        for u in await _publico_do_aviso(p):
            if u["login"] in ja:
                continue
            n += await _notificar("mural_confirmar", "📌 Pergunta aguardando sua resposta",
                                  f"{p['titulo']} — o prazo termina {quando}", f"/mobile?pergunta={p['id']}",
                                  apenas=[u["id"]], chave=f"mural-pergunta-lembrete:{p['id']}:{u['id']}:{p['faltam']}") or 0
    return n


async def _lembretes_loop():
    import asyncio
    await asyncio.sleep(120)   # deixa o startup terminar
    while True:
        try:
            # só no horário comercial de Brasília, para o lembrete não chegar de madrugada
            h = await ajard_query("SELECT extract(hour FROM now() AT TIME ZONE 'America/Sao_Paulo')::int AS h", fetch="one")
            if h and 8 <= h["h"] <= 17:
                await lembretes_pendentes()
        except Exception as e:
            print(f"[mural perguntas lembretes] {e}")
        await asyncio.sleep(3600)


@router.on_event("startup")
async def _lembretes_startup():
    import asyncio
    asyncio.create_task(_lembretes_loop())
