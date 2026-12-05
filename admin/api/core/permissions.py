"""core.permissions — módulos disponíveis e módulos-padrão por perfil."""
# Extraído do main.py na Refatoração Fase 1 (03/07/2026) — código idêntico ao original.

from .db import ajard_query

# ═══════════════════════════════════════════════════════════════════════════

# (15/11/2026) "grupo" organiza a tela de Permissões (matriz por perfil e exceções). Módulo novo: informe o grupo;
# sem grupo ele aparece em "Outros". A ordem dos grupos na tela é a de GRUPOS_ORDEM (admin-app.html).
MODULOS_DISPONIVEIS = [
    {"id": "admin_master",        "grupo": "Gestão", "label": "Painel de Gestão",      "desc": "Admin: Ordens de Serviço, Controle Mensal, Agenda e Cadastros (não é o perfil Master)"},
    {"id": "jardinagem_desktop",  "grupo": "Jardinagem", "label": "Jardinagem Desktop",    "desc": "Relatórios e fotos"},
    {"id": "jardinagem_mobile",   "grupo": "Jardinagem", "label": "Jardinagem Mobile",     "desc": "Campo — fotos e KM"},
    {"id": "operacional_mobile",  "grupo": "Operação em campo", "label": "Operacional Mobile",    "desc": "OS e horímetro"},
    # (15/11/2026) a aba Histórico do app (horas do mês e OS concluídas) passa a ter permissão própria — só para quem tem comissão.
    # Nasce marcada para quem já tinha OS (ver garantir_modulo_historico); a gestão desmarca por perfil ou por pessoa.
    {"id": "operacional_historico", "grupo": "Operação em campo", "label": "OS — Histórico e horas", "desc": "Aba Histórico do app: horas do mês, dias, apontamentos e OS concluídas"},
    # (22/11/2026) Despacho: quem fecha o serviço em campo manda a OS direto para o operador, pelo próprio app de OS.
    # NÃO entra no padrão de nenhum perfil (nem do Master): liga-se por pessoa, na tela de Permissões.
    {"id": "operacional_despacho", "grupo": "Operação em campo", "label": "OS — Despacho",        "desc": "No app de OS: vê todas as OS em aberto e envia a OS para um operador ou motorista. Ligue por pessoa (não vale para o perfil Master)"},
    {"id": "checklist",           "grupo": "Operação em campo", "label": "Checklist",             "desc": "Checklist de máquinas"},
    {"id": "checklist_logistica", "grupo": "Operação em campo", "label": "Logística (Checklist)", "desc": "Aba de carros de apoio dentro do Checklist"},
    {"id": "checklist_gestao",    "grupo": "Operação em campo", "label": "Gestão do Checklist",   "desc": "Vê e trata os envios de todos os operadores (não só os próprios)"},
    {"id": "manutencao",          "grupo": "Manutenção", "label": "Manutenção Desktop",    "desc": "Módulo completo — frota, OTs, materiais (gestão)"},
    {"id": "pedir_ot",            "grupo": "Manutenção", "label": "Manutenção — Pedir OT", "desc": "Solicitar OT pelo mobile e acompanhar as próprias (operadores e mecânicos)"},
    # (14/10/2026) Separa quem só PEDE (operador) de quem EXECUTA (mecânico): a aba
    # 🔧 OTs do app e o apontamento em OT de outros exigem este módulo.
    {"id": "ot_executar",         "grupo": "Manutenção", "label": "Manutenção — Executar OT", "desc": "Vê todas as OTs em aberto no app e registra execução em qualquer uma (mecânicos)"},
    # (17/11/2026) Pedido que já nasce OT emitida (número na hora, sem esperar a triagem). Marcar POR PESSOA.
    {"id": "pedir_ot_direto",     "grupo": "Manutenção", "label": "Manutenção — Pedir OT (emite direto)", "desc": "O pedido feito no app já vira OT emitida, com número e registro de execução; a gestão confere depois. Marcar só para pessoas escolhidas"},
    {"id": "abastecimento",       "grupo": "Operação em campo", "label": "Abastecimento (mobile)", "desc": "Registrar abastecimento com fotos — leitura alimenta FMD/preventivas"},
    {"id": "abastecimento_notas", "grupo": "Manutenção", "label": "Notas de Abastecimento", "desc": "Conferência financeira das notinhas (foto, valores, lançado na MAIS) — sem acesso à Manutenção"},
    {"id": "manutencao_notas",    "grupo": "Manutenção", "label": "Notas de Manutenção", "desc": "Conferência financeira das notinhas das OTs (foto, valor digitado, lançado na MAIS) — sem acesso à Manutenção"},
    # (13/10/2026) Compras estava só na lista do front, que é SOBRESCRITA por esta
    # ao abrir Permissões — os 4 módulos sumiam do painel e uma exceção dada a um
    # operador não tinha onde ser revogada. Esta lista é a fonte da verdade.
    {"id": "compras_solicitar", "grupo": "Compras", "label": "Compras — Solicitar",   "desc": "Criar cotações e OCs, enviar e receber"},
    {"id": "compras_aprovar",   "grupo": "Compras", "label": "Compras — Aprovar",     "desc": "Aprovar/rejeitar OCs (limitado pela alçada)"},
    {"id": "compras_alcadas",   "grupo": "Compras", "label": "Compras — Alçadas",     "desc": "Configurar alçadas, setores e condições (gestão)"},
    {"id": "compras_ver_todas", "grupo": "Compras", "label": "Compras — Visão geral", "desc": "Vê todas as OCs e confere recebimentos/devoluções (financeiro, recebedor) — sem aprovar"},
    # (26/10/2026) Atendimento WhatsApp (substitui o BotConversa). Quem atende qual setor fica na tela de
    # configuração do próprio módulo; aqui é só a porta de entrada.
    {"id": "atendimento",        "grupo": "Atendimento WhatsApp", "label": "Atendimento WhatsApp",           "desc": "Inbox do número interno — responde os setores em que está cadastrado (app e desktop)"},
    {"id": "atendimento_gestao", "grupo": "Atendimento WhatsApp", "label": "Atendimento WhatsApp — Gerência", "desc": "Vê e atende todos os setores, configura menu e textos, libera acesso entre setores, conexão"},
    # (09/11/2026) Mural: publicar cards/avisos (com imagem) e ver quem confirmou leitura. Antes era só o
    # perfil admin; agora é módulo — ligue para Gestor na matriz ou para uma pessoa nas Exceções.
    {"id": "mural_publicar",     "grupo": "Gestão", "label": "Mural — Publicar avisos",        "desc": "Publica, edita e remove avisos do Mural (com imagem) e vê quem confirmou leitura — item Mural no Admin"},
    # (15/11/2026) RH: cadastro de colaboradores, função/HH, NRs e treinamentos, logins das plataformas EAD.
    {"id": "rh",                 "grupo": "RH", "label": "RH — Completo",                  "desc": "Fichas dos colaboradores (CPF, função e custo da hora), NRs e treinamentos, logins/senhas das plataformas EAD"},
    # (02/12/2026) Fechamento mensal (comissões e, depois, recibos): dado financeiro pessoal. "so_pessoa" = fica fora da
    # matriz por perfil. (03/12/2026) O Master já vem liberado e pode ser BLOQUEADO por pessoa; os demais perfis só
    # entram marcados em Permissões › Por pessoa.
    {"id": "rh_fechamento",      "grupo": "RH", "so_pessoa": True, "label": "RH — Fechamento mensal",  "desc": "Remuneração dos operadores e conferência das comissões do mês (valores em reais). Master já vem liberado e pode ser bloqueado aqui; os demais só entram marcados por pessoa"},
    # (05/12/2026) Entrega de EPI e uniforme: para o almoxarife e os encarregados, que não têm o RH completo. Por pessoa.
    {"id": "rh_epi",             "grupo": "RH", "so_pessoa": True, "label": "RH — Entregar EPI",       "desc": "Só o controle de EPI e uniforme de cada colaborador: registrar entrega e devolução e imprimir a folha para assinatura (sem CPF, documentos, custo da hora ou valores). Quem tem RH — Completo já pode."},
    {"id": "rh_nr",              "grupo": "RH", "label": "RH — Ver NRs",                   "desc": "Só a situação das NRs de cada colaborador e o painel geral (sem CPF, custo da hora ou senhas)"},
]

PERFIL_MODULOS_PADRAO = {
    "admin":     ["admin_master","jardinagem_desktop","jardinagem_mobile","operacional_mobile","operacional_historico","checklist","checklist_logistica","abastecimento","abastecimento_notas","manutencao_notas","compras_solicitar","compras_aprovar","compras_alcadas","compras_ver_todas"],
    "gestor":    ["admin_master","jardinagem_desktop","operacional_mobile","operacional_historico","checklist_gestao","manutencao","abastecimento","abastecimento_notas","manutencao_notas","compras_solicitar","compras_aprovar","compras_alcadas","compras_ver_todas"],
    "luana":     ["admin_master","jardinagem_desktop","operacional_mobile","operacional_historico","abastecimento_notas","manutencao_notas","compras_solicitar","compras_aprovar","compras_alcadas","compras_ver_todas"],
    "bruna":     ["admin_master","checklist","checklist_gestao","manutencao","pedir_ot","ot_executar","abastecimento","compras_solicitar","compras_aprovar","rh_nr"],
    "operador":  ["operacional_mobile","operacional_historico","checklist","abastecimento"],
    "motorista": ["operacional_mobile","operacional_historico","checklist","abastecimento"],
    "campo":     ["jardinagem_mobile"],
}

PERFIL_LABEL_SEED = {
    "admin": "Administrador", "gestor": "Gestor", "luana": "Comercial",
    "bruna": "Mecânica", "operador": "Operador", "motorista": "Motorista", "campo": "Campo",
}

PERFIS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS public.perfis_customizados (
    nome TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    modulos TEXT DEFAULT '',
    ativo BOOLEAN DEFAULT true,
    criado_em TIMESTAMP DEFAULT NOW(),
    atualizado_em TIMESTAMP DEFAULT NOW()
)
"""

async def tem_modulo(payload, modulos) -> bool:
    """(21/10/2026) Resolução OFICIAL de permissão para TODAS as rotas (antes vivia em
    routers/manutencao._tem_modulo e cada router tinha a sua lista de perfis "livres",
    que passava por cima da tela de Permissões — brecha por URL direta).
    Ordem: exceção individual (permissoes_colaborador) > padrão do perfil (perfis_customizados).
    Perfil admin = Master: tudo. Qualquer módulo do conjunto libera.
    (21/11/2026) Depois da permissão, a política de acesso (aparelho + horário) decide o modo:
    core.acesso_politica.contexto_permite. Desligada / pessoa sem política = como antes."""
    modulos = set(modulos)
    perfil_tok = (payload.get("perfil") or "").lower()
    if perfil_tok == "admin":
        return True
    u = await ajard_query(
        "SELECT id, perfil FROM public.usuarios_garra WHERE login=%s AND ativo=true",
        (payload.get("sub", ""),), fetch="one")
    if not u:
        return False
    perfil = (u.get("perfil") or perfil_tok or "").lower()
    if perfil == "admin":
        return True
    rows = await ajard_query(
        "SELECT modulo, permitido FROM public.permissoes_colaborador WHERE usuario_id=%s", (u["id"],))
    individuais = {r["modulo"]: r["permitido"] for r in (rows or [])}
    padrao = set(await perfil_modulos_padrao(perfil))
    from .acesso_politica import contexto_permite   # (21/11/2026) política de acesso fora da empresa
    for m in sorted(modulos):
        liberado = individuais[m] if m in individuais else (m in padrao)
        if liberado and await contexto_permite(payload, m):
            return True
    return False


_HIST_OK = False


async def garantir_modulo_historico():
    """(15/11/2026) Migração única do módulo operacional_historico: nasce MARCADO para quem já tinha OS no app
    (perfis com operacional_mobile e pessoas com exceção liberando operacional_mobile) — nada muda no dia do
    deploy. Roda uma vez (marca em public.permissoes_migracoes); depois disso vale o que a gestão marcar."""
    global _HIST_OK
    if _HIST_OK:
        return
    try:
        await ajard_query("""CREATE TABLE IF NOT EXISTS public.permissoes_migracoes (
                                 chave TEXT PRIMARY KEY, em TIMESTAMPTZ DEFAULT now())""", fetch="none")
        novo = await ajard_query("""INSERT INTO public.permissoes_migracoes (chave) VALUES ('operacional_historico_v1')
                                    ON CONFLICT (chave) DO NOTHING RETURNING chave""", fetch="one")
        if novo:
            await ajard_query("""UPDATE public.perfis_customizados
                                    SET modulos = modulos || ',operacional_historico', atualizado_em = now()
                                  WHERE (',' || replace(COALESCE(modulos,''), ' ', '') || ',') LIKE '%%,operacional_mobile,%%'
                                    AND (',' || replace(COALESCE(modulos,''), ' ', '') || ',') NOT LIKE '%%,operacional_historico,%%'""",
                              fetch="none")
            await ajard_query("""INSERT INTO public.permissoes_colaborador (usuario_id, modulo, permitido)
                                 SELECT pc.usuario_id, 'operacional_historico', true
                                   FROM public.permissoes_colaborador pc
                                  WHERE pc.modulo = 'operacional_mobile' AND pc.permitido
                                    AND NOT EXISTS (SELECT 1 FROM public.permissoes_colaborador x
                                                     WHERE x.usuario_id = pc.usuario_id AND x.modulo = 'operacional_historico')""",
                              fetch="none")
        _HIST_OK = True
    except Exception as e:
        print("permissões: migração do módulo operacional_historico falhou (tenta de novo no próximo acesso):", e)


async def perfil_modulos_padrao(perfil: str):
    """Fonte da verdade: banco. Se o perfil não existir lá (ex: banco fora do ar),
    cai no dict hardcoded como rede de segurança.
    EXCEÇÃO (03/09/2026): perfil admin é MASTER — recebe SEMPRE todos os módulos,
    ignorando perfis_customizados. É dele que as permissões são configuradas;
    um admin trancado para fora é paradoxo de lockout (aconteceu: o registro
    'admin' no banco nasceu antes dos módulos de abastecimento existirem)."""
    if perfil == "admin":
        return [m["id"] for m in MODULOS_DISPONIVEIS]
    await garantir_modulo_historico()
    try:
        row = await ajard_query(
            "SELECT modulos FROM public.perfis_customizados WHERE nome=%s AND ativo=true",
            (perfil,), fetch="one"
        )
        if row is not None:
            modulos_str = row.get("modulos") or ""
            return [m.strip() for m in modulos_str.split(",") if m.strip()]
    except Exception:
        pass
    return PERFIL_MODULOS_PADRAO.get(perfil, [])
