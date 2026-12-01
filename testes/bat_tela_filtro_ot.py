# Bateria — TELA: filtro da janela de OTs do equipamento guarda a última escolha (30/11/2026)
# Abre o sistema num navegador de verdade. O filtro vive só na tela, então a bateria do servidor não o enxerga:
# em 26/11/2026 uma mudança no menu passou a desfazer a escolha e nenhum teste avisou.
# Precisa do Playwright instalado; sem ele o teste é pulado (não falha).
import threading
from bat_base import teste, sql1, igual, token, URL, Pular

_EST = "[...document.querySelectorAll('#otw-de input')].map(i=>i.checked?1:0).join('')"
_TIP = "[...document.querySelectorAll('#otw-dt input')].map(i=>i.checked?1:0).join('')"


@teste("Tela", "filtro de OTs do equipamento guarda a última escolha (duas entradas do menu, recarregar e limpar)")
def filtro_ot_guarda_escolha():
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        raise Pular("Playwright não instalado")
    eq = sql1("select id::text as id from operacional.equipamentos where ativo and coalesce(categoria,'') <> 'componente' limit 1")
    if not eq:
        raise Pular("sem equipamento no banco")
    tok = token("admin")
    falha = []

    # Em linha de execução própria: o Playwright síncrono não roda dentro do laço assíncrono que a bateria usa.
    def _navegar():
        try:
            _passos(sync_playwright, eq, tok)
        except BaseException as ex:   # noqa: BLE001
            falha.append(ex)

    th = threading.Thread(target=_navegar)
    th.start()
    th.join(120)
    assert not th.is_alive(), "a tela não respondeu em 120 s"
    if falha:
        raise falha[0]


def _passos(sync_playwright, eq, tok):
    with sync_playwright() as pw:
        nav = pw.chromium.launch()
        try:
            pg = nav.new_page(viewport={"width": 1500, "height": 850})
            pg.set_default_timeout(8000)
            erros = []
            pg.on("pageerror", lambda e: erros.append(str(e)))

            def abrir(param):
                pg.evaluate(f"void otsDoEquip('{eq['id']}',{param})")
                pg.wait_for_selector("#otw-de input", state="attached")
                pg.wait_for_timeout(600)
                return pg.evaluate(_EST), pg.evaluate(_TIP)

            def recarregar():
                pg.reload()
                pg.wait_for_function("typeof otsDoEquip === 'function'")
                pg.wait_for_timeout(1500)

            pg.goto(URL + "/manutencao?sso=" + tok)
            pg.wait_for_function("typeof otsDoEquip === 'function'")
            pg.evaluate("localStorage.removeItem('garra_otw_filtro')")
            recarregar()

            e, t = abrir("true")
            igual(e, "111100", "sem escolha gravada abre só com as abertas")
            assert "0" not in t, "sem escolha gravada, todos os tipos marcados"

            pg.evaluate("otwFiltroEstado('programada',false); otwFiltroEstado('concluida',true)")
            cod = pg.evaluate("(_mntTiposTrab.filter(t=>String(t.codigo).length>1)[0]||{}).codigo||''")
            if cod:
                pg.evaluate(f"otwFiltroTipo('{cod}',false)")
            esperado = abrir("undefined")
            igual(esperado[0], "011110", "escolha aplicada na tela")
            if cod:
                assert esperado[1].count("0") == 1, "um tipo desmarcado"

            igual(abrir("true"), esperado, "Ordens Trabalho mantém a escolha")
            igual(abrir("false"), esperado, "Tarefas Pendentes mantém a escolha")
            recarregar()
            igual(abrir("false"), esperado, "depois de recarregar, Tarefas Pendentes")
            recarregar()
            igual(abrir("true"), esperado, "depois de recarregar, Ordens Trabalho")

            pg.evaluate("otwLimpar()")
            recarregar()
            e, t = abrir("true")
            igual(e, "111111", "Limpar Filtro marca tudo e fica gravado")
            assert "0" not in t, "Limpar Filtro volta todos os tipos"
            assert not erros, f"erro de JavaScript na tela: {erros[:2]}"
            pg.evaluate("localStorage.removeItem('garra_otw_filtro')")
        finally:
            nav.close()
