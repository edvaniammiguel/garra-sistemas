# Bateria — TELA: aplicativo no celular mostra, de forma discreta, quando há módulo ou conteúdo escondido (04/12/2026)
# Substituiu o ajuste manual "Subir / Descer" de 03/12, que a Edvania considerou antiprofissional: nenhum botão nem
# texto de ajuste pode voltar para "Minha conta". Abre um navegador de verdade, em modo celular (tela de toque).
# Precisa do Playwright instalado; sem ele o teste é pulado (não falha).
import threading
from bat_base import teste, usuario, igual, token, URL, Pular

_NAV = """()=>{const n=document.querySelector('.bottom-nav'), l=document.querySelector('.rdc-v');
  return {sobra:n.scrollWidth-n.clientWidth, classes:[...n.classList].filter(c=>c.startsWith('rdc')).sort().join(' '),
          largura:n.style.getPropertyValue('--rdc-w'), pos:parseFloat(n.style.getPropertyValue('--rdc-p')||'0'),
          lateral:!!(l&&l.classList.contains('rdc-on')), procurou:window.__rdcN||0}}"""


@teste("Tela", "app no celular: barra de módulos indica o que está escondido, linha lateral nas janelas longas, sem botões de ajuste")
def rolagem_discreta():
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        raise Pular("Playwright não instalado")
    u, tok = usuario("admin"), token("admin")
    falha = []

    def _navegar():
        try:
            _passos(sync_playwright, u, tok)
        except BaseException as ex:   # noqa: BLE001
            falha.append(ex)

    th = threading.Thread(target=_navegar)
    th.start()
    th.join(120)
    assert not th.is_alive(), "a tela não respondeu em 120 s"
    if falha:
        raise falha[0]


def _passos(sync_playwright, u, tok):
    with sync_playwright() as pw:
        nav = pw.chromium.launch()
        try:
            erros = []
            cx = nav.new_context(viewport={"width": 390, "height": 800}, has_touch=True, is_mobile=True)
            pg = cx.new_page()
            pg.set_default_timeout(8000)
            pg.on("pageerror", lambda e: erros.append(str(e)))
            pg.goto(URL + "/mobile")
            pg.evaluate("([t,u])=>{localStorage.setItem('garra_nav_extra','48');localStorage.setItem('garra_token',t);localStorage.setItem('garra_usuario',JSON.stringify(u));}",
                        [tok, {"login": u["login"], "nome": "Teste", "perfil": u["perfil"], "token": tok}])
            pg.reload()
            pg.wait_for_function("typeof ir === 'function' && !!document.querySelector('.bottom-nav')")
            pg.wait_for_timeout(3000)
            pg.evaluate("document.querySelectorAll('.gpm-cab .x,.gpm-x').forEach(x=>x.click())")
            igual(pg.evaluate("localStorage.getItem('garra_nav_extra')"), None, "ajuste manual antigo guardado no aparelho é apagado")
            igual(pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--nav-extra')"), "", "variável do ajuste manual não existe mais")
            assert "viewport-fit=cover" in pg.evaluate("document.querySelector('meta[name=viewport]').content"), "a página não pede a tela inteira (viewport-fit=cover)"

            # Master tem todos os módulos: não cabem na largura → borda direita esmaece e a linha aparece
            a = pg.evaluate(_NAV)
            assert a["sobra"] > 8, f"o teste precisa de módulos sobrando na barra: {a}"
            igual(a["classes"], "rdc-dir rdc-linha", "início: indica que há mais módulos à direita")
            assert a["largura"], "a linha de posição da barra de módulos não foi desenhada"
            pg.evaluate("document.querySelector('.bottom-nav').scrollLeft=99999")
            pg.wait_for_timeout(300)
            b = pg.evaluate(_NAV)
            igual(b["classes"], "rdc-esq rdc-linha", "fim: indica que há módulos à esquerda")
            assert b["pos"] > a["pos"], f"a linha de posição não andou com a rolagem: {a['pos']} → {b['pos']}"
            pg.wait_for_timeout(2500)
            assert pg.evaluate("window.__rdcN") - b["procurou"] <= 1, "o indicador ficou se chamando sem parar com a tela parada"

            # Minha conta: nenhum botão ou texto de ajuste; a janela é longa → linha lateral, que anda ao rolar
            pg.click("#user-avatar")
            pg.wait_for_selector("#modal-conta")
            pg.wait_for_timeout(1200)
            txt = pg.inner_text("#modal-conta")
            for proibido in ("Subir", "Descer", "coberta pelos botões", "Posição:"):
                assert proibido not in txt, f"o ajuste manual voltou para Minha conta (“{proibido}”)"
            if pg.evaluate("(()=>{const f=document.querySelector('#modal-conta > div');return f.scrollHeight-f.clientHeight})()") > 60:
                assert pg.evaluate("document.querySelector('.rdc-v').classList.contains('rdc-on')"), "janela longa sem a linha lateral"
                t1 = pg.evaluate("document.querySelector('.rdc-v').style.transform")
                pg.evaluate("document.querySelector('#modal-conta > div').scrollTop=300")
                pg.wait_for_timeout(300)
                assert pg.evaluate("document.querySelector('.rdc-v').style.transform") != t1, "a linha lateral não andou com a rolagem da janela"
            assert not erros, f"erro de JavaScript no aplicativo: {erros}"
            cx.close()

            # no computador (sem toque) o arquivo não atua: a barra de rolagem normal já existe
            pc = nav.new_page(viewport={"width": 1300, "height": 800})
            pc.goto(URL + "/rh?sso=" + tok)
            pc.wait_for_timeout(1500)
            igual(pc.evaluate("!!document.getElementById('rdc-css')"), False, "no computador o indicador não é ligado")
        finally:
            nav.close()
