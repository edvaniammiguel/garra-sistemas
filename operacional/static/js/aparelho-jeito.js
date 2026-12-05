/* (05/12/2026) JEITO DO APARELHO — ajuda o servidor a reconhecer o mesmo celular quando os dados do navegador são
 * apagados (limpeza automática, "otimizador"). Sem isso, a pessoa virava "aparelho novo" a cada poucos dias.
 *
 * O que faz: grava o cookie "garra_jeito" com quatro dados técnicos que o próprio navegador informa —
 *   modelo do aparelho | sistema | tamanho da tela | densidade da tela.   Ex.: v1|SM-A155M|Android|384x832|2.81
 * Não lê localização, contatos, arquivos nem identificador de hardware (IMEI, série). O valor não é guardado aqui:
 * é calculado de novo a cada abertura (e reposto no primeiro toque se sumir), por isso volta sozinho depois de uma limpeza.
 *
 * Quem usa: admin/api/core/acesso_politica.py (login e renovação da sessão). É um sinal FRACO — o servidor só o usa
 * para reconhecer aparelho "Pessoal" ou "Não classificado"; nunca para dar acesso de aparelho "Da empresa".
 * Carregado pelas páginas que fazem login. Não tem tela nem estilo.
 */
(function () {
  'use strict';
  if (window.__garraJeito) return; window.__garraJeito = true;

  function limpo(s, n) { return String(s || '').replace(/[^\w .\-+()/]/g, '').trim().slice(0, n); }
  var valor = null;      // calculado uma vez por abertura da página
  function escrever() {
    try { if (valor) document.cookie = 'garra_jeito=' + encodeURIComponent(valor) + ';path=/;max-age=34560000;samesite=lax' + (location.protocol === 'https:' ? ';secure' : ''); } catch (e) {}
  }
  function gravar(modelo, sistema) {
    try {
      var a = Math.round(Math.min(screen.width, screen.height)), b = Math.round(Math.max(screen.width, screen.height));
      var d = Math.min(9.99, Math.max(0.5, window.devicePixelRatio || 1)).toFixed(2).replace(/\.?0+$/, '');
      valor = 'v1|' + limpo(modelo, 40) + '|' + limpo(sistema, 20).replace(/[^\w ]/g, '') + '|' + a + 'x' + b + '|' + d;
      escrever();
    } catch (e) {}
  }
  // Os dados do navegador podem ser apagados com o aplicativo aberto (limpeza em segundo plano). Se o cookie sumiu,
  // ele é regravado no primeiro toque — antes, portanto, de a pessoa conseguir apertar "Entrar".
  function repor() { try { if (valor && document.cookie.indexOf('garra_jeito=') < 0) escrever(); } catch (e) {} }
  document.addEventListener('pointerdown', repor, true);
  document.addEventListener('keydown', repor, true);
  document.addEventListener('visibilitychange', repor);
  function sistemaPeloUA() {
    var u = navigator.userAgent || '';
    return /Android/.test(u) ? 'Android' : /iPhone/.test(u) ? 'iOS' : /iPad/.test(u) ? 'iPadOS' : /Windows/.test(u) ? 'Windows' : /Mac OS/.test(u) ? 'macOS' : /Linux/.test(u) ? 'Linux' : '';
  }

  // O Chrome informa o modelo por uma consulta que demora alguns milissegundos. Só grava quando ela responde, para o
  // valor não mudar no meio do caminho; navegador sem essa consulta (iPhone, Firefox) grava na hora, sem modelo.
  var uad = navigator.userAgentData;
  if (uad && uad.getHighEntropyValues) {
    uad.getHighEntropyValues(['model']).then(function (r) { gravar(r && r.model, (r && r.platform) || uad.platform || sistemaPeloUA()); })
      .catch(function () { gravar('', uad.platform || sistemaPeloUA()); });
  } else {
    gravar('', sistemaPeloUA());
  }
})();
