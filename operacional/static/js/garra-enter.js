/* ═══════════════════════════════════════════════════════════════════════════════════════════════════
   GARRA · ENTER PULA PARA O PRÓXIMO CAMPO  (23/12/2026)
   Padrão do sistema para janelas e formulários de preenchimento/alteração: Enter leva ao próximo campo;
   no último campo, o foco vai para o botão principal (OK / Salvar / Registrar / Confirmar) e o Enter
   seguinte grava. Um arquivo só, incluído nas telas de gestão — nenhuma tela reimplementa a regra.

   ONDE AGE: campo (input / select) que esteja DENTRO de uma janela (camada fixa sobre a tela), de um
   <form>, ou de um bloco marcado data-enter="form" (formulário montado na própria página, ex.: Nova OC).
   Barra de filtros e campo de busca soltos na página ficam como estão.

   ONDE NÃO AGE (o Enter continua com a função que já tinha):
     · campo que já trata o Enter (onkeydown/onkeyup/onkeypress próprio, ou outro código já usou a tecla);
     · busca (type="search", ou "Buscar/Procurar/Pesquisar/Filtrar" no texto de exemplo);
     · textarea (Enter = nova linha), botão, senha/login, campo de período (calendário);
     · qualquer elemento dentro de [data-enter="nao"].
   Shift/Ctrl/Alt + Enter nunca são tocados.
   ═══════════════════════════════════════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';
  if (window.GarraEnter) return;

  var TIPOS_FORA = { hidden: 1, file: 1, button: 1, submit: 1, reset: 1, image: 1, checkbox: 1, radio: 1, range: 1, color: 1, search: 1, password: 1 };
  var RE_BUSCA = /^\s*(\uD83D\uDD0D\s*)?(buscar|procurar|pesquisar|filtrar|localizar)/i;
  var RE_PRINCIPAL = /^\s*(\S+\s+)?(ok|salvar|gravar|registrar|confirmar|aplicar|adicionar|incluir|lan\u00e7ar|criar|enviar|concluir)\b/i;

  function visivel(el) { return !!(el && el.offsetParent !== null && !el.disabled); }

  function ehCampo(el) {
    if (!el || !el.tagName) return false;
    if (el.tagName === 'SELECT') return true;
    if (el.tagName !== 'INPUT') return false;
    return !TIPOS_FORA[String(el.type || 'text').toLowerCase()];
  }

  function trataSozinho(el) {
    if (el.hasAttribute('onkeydown') || el.hasAttribute('onkeyup') || el.hasAttribute('onkeypress')) return true;
    if (el.hasAttribute('data-periodo-de') || el.hasAttribute('data-periodo-dia')) return true;
    if (RE_BUSCA.test(el.getAttribute('placeholder') || '')) return true;
    if (el.closest('[data-enter="nao"]')) return true;
    if (el.closest('[id*="login" i]')) return true;
    return false;
  }

  // a janela (camada fixa) ou o <form> que contém o campo; sem nenhum dos dois, não é formulário
  function recipiente(el) {
    for (var p = el.parentElement; p && p !== document.body; p = p.parentElement) {
      if (p.tagName === 'FORM' || p.tagName === 'DIALOG' || p.getAttribute('data-enter') === 'form') return p;
      if (getComputedStyle(p).position === 'fixed') return p;
    }
    return null;
  }

  function camposDe(rec) {
    return Array.prototype.filter.call(rec.querySelectorAll('input, select, textarea'), function (c) {
      if (!visivel(c) || c.readOnly) return false;
      if (c.tagName === 'TEXTAREA') return true;
      return ehCampo(c) || String(c.type).toLowerCase() === 'password';
    });
  }

  function botaoPrincipal(rec) {
    var bs = Array.prototype.filter.call(rec.querySelectorAll('button, input[type="submit"]'), visivel);
    for (var i = 0; i < bs.length; i++) if (bs[i].hasAttribute('data-enter-principal')) return bs[i];
    for (var j = 0; j < bs.length; j++) if (RE_PRINCIPAL.test(bs[j].textContent || bs[j].value || '')) return bs[j];
    return null;
  }

  function aoTeclar(e) {
    if (e.key !== 'Enter' || e.defaultPrevented || e.shiftKey || e.ctrlKey || e.altKey || e.metaKey || e.isComposing) return;
    var el = e.target;
    if (!ehCampo(el) || trataSozinho(el)) return;
    var rec = recipiente(el);
    if (!rec) return;
    var lista = camposDe(rec), i = lista.indexOf(el);
    if (i < 0) return;
    var prox = lista[i + 1] || botaoPrincipal(rec);
    if (!prox) return;
    e.preventDefault();
    prox.focus();
    if (prox.tagName === 'INPUT' && prox.select && !/^(date|datetime-local|time|month|week)$/i.test(prox.type)) {
      try { prox.select(); } catch (_) { /* tipos sem seleção */ }
    }
  }

  // fase normal (depois dos tratamentos da própria tela): quem já usou o Enter marca defaultPrevented e é respeitado
  document.addEventListener('keydown', aoTeclar);
  window.GarraEnter = { versao: '20261223-1' };
})();
