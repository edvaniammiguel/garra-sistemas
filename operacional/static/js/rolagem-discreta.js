/* (04/12/2026) ROLAGEM DISCRETA — mostra, sem botões nem texto, que existe conteúdo escondido na tela do celular.
 *   • Faixa de abas ou de módulos que não cabe na largura: as bordas esmaecem do lado em que há mais itens e uma
 *     linha fina mostra a posição.
 *   • Tela (ou janela que sobe de baixo) mais alta que o aparelho: uma linha fina na lateral direita mostra a posição.
 * Nada disso aparece quando tudo cabe. Só atua em tela de toque; no computador a barra de rolagem normal já existe.
 * Um arquivo só, sem dependências, carregado pelas páginas do aplicativo (a principal e as que abrem dentro dela).
 * Não precisa marcar nada no HTML: o próprio arquivo acha o que rola. Estilos com prefixo "rdc-".
 * Substitui o ajuste manual "Subir / Descer" de 03/12/2026.
 */
(function () {
  'use strict';
  if (window.__rdc) return; window.__rdc = true;
  var toque = false;
  try { toque = window.matchMedia('(pointer: coarse)').matches; } catch (e) {}
  if (!toque) return;

  var COR = 'rgba(26,42,94,.38)', BORDA = 26;
  var FOLGA_V = 40;   // a linha lateral só aparece quando sobra mais que isto (px) para rolar: sobra mínima não é conteúdo escondido
  var st = document.createElement('style'); st.id = 'rdc-css';
  st.textContent =
      '.rdc-v{position:fixed;width:3px;border-radius:3px;background:' + COR + ';z-index:2147483000;pointer-events:none;opacity:0;transition:opacity .3s;top:0;left:0;will-change:transform}'
    + '.rdc-v.rdc-on{opacity:1}'
    + '.rdc-linha{background-image:linear-gradient(' + COR + ',' + COR + ') !important;background-repeat:no-repeat !important;background-size:var(--rdc-w,0px) 3px !important;background-position:var(--rdc-p,0px) var(--rdc-y,100%) !important}'
    + '.rdc-dir{-webkit-mask-image:linear-gradient(to left,transparent 0,#000 ' + BORDA + 'px);mask-image:linear-gradient(to left,transparent 0,#000 ' + BORDA + 'px)}'
    + '.rdc-esq{-webkit-mask-image:linear-gradient(to right,transparent 0,#000 ' + BORDA + 'px);mask-image:linear-gradient(to right,transparent 0,#000 ' + BORDA + 'px)}'
    + '.rdc-esq.rdc-dir{-webkit-mask-image:linear-gradient(to right,transparent 0,#000 ' + BORDA + 'px,#000 calc(100% - ' + BORDA + 'px),transparent 100%);mask-image:linear-gradient(to right,transparent 0,#000 ' + BORDA + 'px,#000 calc(100% - ' + BORDA + 'px),transparent 100%)}';
  (document.head || document.documentElement).appendChild(st);

  var faixas = [];        // faixas horizontais acompanhadas
  var vert = null;        // quem rola na vertical agora: um elemento, ou null = a página
  var linha = null;       // a linha lateral
  var pedido = false;

  function visivel(el) { return !!(el.offsetWidth || el.offsetHeight) && el.getClientRects().length > 0; }

  /* ── faixa horizontal ── */
  function pintarFaixa(el) {
    var sw = el.scrollWidth, cw = el.clientWidth, x = el.scrollLeft;
    var sobra = sw - cw > 8;
    el.classList.toggle('rdc-esq', sobra && x > 4);
    el.classList.toggle('rdc-dir', sobra && x < sw - cw - 4);
    if (!sobra) { el.style.removeProperty('--rdc-w'); el.style.removeProperty('--rdc-p'); return; }
    var w = Math.max(28, cw * cw / sw);
    el.style.setProperty('--rdc-w', w.toFixed(1) + 'px');
    el.style.setProperty('--rdc-p', ((cw - w) * x / (sw - cw)).toFixed(1) + 'px');
  }
  function adotarFaixa(el, cs) {
    if (el.__rdc) return;
    el.__rdc = true; faixas.push(el);
    // a linha é desenhada como fundo; se a faixa já tem imagem de fundo, ficam só as bordas esmaecidas
    if (cs.backgroundImage === 'none') {
      el.classList.add('rdc-linha');
      // faixa colada no fim da tela (barra de módulos): a linha vai em cima, longe dos botões do celular
      var r = el.getBoundingClientRect();
      el.style.setProperty('--rdc-y', r.bottom > window.innerHeight - 6 ? '0%' : '100%');
    }
    el.addEventListener('scroll', function () { pintarFaixa(el); }, { passive: true });
  }

  /* ── linha lateral ── */
  function pintarLinha() {
    if (!linha) { linha = document.createElement('div'); linha.className = 'rdc-v'; linha.setAttribute('aria-hidden', 'true'); (document.body || document.documentElement).appendChild(linha); }
    var topo, alto, total, pos, direita;
    if (vert && document.contains(vert) && visivel(vert)) {
      var r = vert.getBoundingClientRect();
      topo = Math.max(0, r.top); alto = Math.min(window.innerHeight, r.bottom) - topo; total = vert.scrollHeight; pos = vert.scrollTop;
      direita = Math.min(window.innerWidth, r.right);
      if (total - vert.clientHeight <= FOLGA_V) { linha.classList.remove('rdc-on'); return; }
      alto = Math.min(alto, vert.clientHeight);
      var max = total - vert.clientHeight;
    } else {
      vert = null;
      var d = document.documentElement;
      topo = 0; alto = window.innerHeight; total = Math.max(d.scrollHeight, document.body ? document.body.scrollHeight : 0);
      pos = window.pageYOffset || d.scrollTop || 0; direita = window.innerWidth;
      max = total - alto;
      if (max <= FOLGA_V) { linha.classList.remove('rdc-on'); return; }
    }
    var h = Math.max(36, alto * alto / total), folga = 6;
    var y = topo + folga + (alto - h - 2 * folga) * Math.min(1, Math.max(0, pos / max));
    linha.style.height = h.toFixed(0) + 'px';
    linha.style.transform = 'translate(' + (direita - 5) + 'px,' + y.toFixed(1) + 'px)';
    linha.classList.add('rdc-on');
  }

  /* ── procurar o que rola ── */
  function procurar() {
    window.__rdcN = (window.__rdcN || 0) + 1;   // quantas vezes procurou (os testes conferem que não fica em laço)
    pedido = false;
    var els = document.body ? document.body.querySelectorAll('div,nav,section,main,ul,ol,form,header,aside,article') : [];
    var achouV = null, n = Math.min(els.length, 6000);
    for (var i = 0; i < n; i++) {
      var el = els[i];
      if (el.scrollWidth - el.clientWidth <= 8 && el.scrollHeight - el.clientHeight <= 8) continue;   // nada sobrando: nem lê o estilo
      if (!visivel(el)) continue;
      var cs = getComputedStyle(el);
      if ((cs.overflowX === 'auto' || cs.overflowX === 'scroll') && el.scrollWidth - el.clientWidth > 8 && el.clientHeight <= 120) adotarFaixa(el, cs);
      if ((cs.overflowY === 'auto' || cs.overflowY === 'scroll') && el.scrollHeight - el.clientHeight > 8 && el.clientHeight >= 160) achouV = el;   // o último na página = o que está por cima
    }
    for (var k = faixas.length - 1; k >= 0; k--) {
      if (!document.contains(faixas[k])) { faixas.splice(k, 1); continue; }
      pintarFaixa(faixas[k]);
    }
    vert = achouV;
    pintarLinha();
  }
  function pedir() { if (pedido) return; pedido = true; setTimeout(procurar, 500); }

  function iniciar() {
    procurar();
    window.addEventListener('scroll', pintarLinha, { passive: true });
    // rolagem de qualquer caixa (não sobe na página, mas é vista na fase de captura)
    document.addEventListener('scroll', function (e) {
      var t = e.target;
      if (t && t.nodeType === 1 && t.scrollHeight - t.clientHeight > 8 && t.clientHeight >= 160) { vert = t; pintarLinha(); }
    }, { passive: true, capture: true });
    window.addEventListener('resize', pedir, { passive: true });
    window.addEventListener('orientationchange', pedir, { passive: true });
    // mudanças feitas por este próprio arquivo (a linha e as faixas) não contam, senão ele se chamaria sem parar
    var obs = function (regs) { for (var i = 0; i < regs.length; i++) { var t = regs[i].target; if (t !== linha && !(t && t.__rdc)) { pedir(); return; } } };
    try { new MutationObserver(obs).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'style', 'hidden'] }); } catch (e) {}
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
})();
