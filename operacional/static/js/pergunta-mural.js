/* (01/12/2026) Mural › PERGUNTA com resposta Sim / Não — arquivo único para o aplicativo e para as telas de mesa.
 * Uso:
 *   GarraPergunta.checar({ token, forcar, id })  → ao entrar: mostra na tela a pergunta aberta que a pessoa ainda não respondeu;
 *                                                  tem X — fechada sem resposta, volta na próxima entrada até responder
 *   GarraPergunta.checar({ token, obrigatoria:true }) → antes do checklist: só as marcadas "Exigir antes do checklist", sem X;
 *                                                  devolve uma promessa que termina quando todas foram respondidas
 *                                                  (forcar/id: abre mesmo já respondida, para trocar — é o que o link faz)
 *   GarraPergunta.lista(elemento, { token })     → dentro de Minha conta › Mural: perguntas abertas, com a minha resposta e "Trocar"
 *   GarraPergunta.respostas({ token, id })       → Admin › Mural: respostas de uma pergunta, lançar por quem avisou por fora, Excel, imprimir
 * token pode ser o texto do JWT ou uma função que o devolve. Regras (prazo, público, uma resposta) são do servidor:
 * a tela só mostra o que ele responde. */
/* (02/12/2026) Os estilos deste arquivo usam o prefixo "gpm-". Antes era "gp-", o mesmo do calendário (garra-periodo.js):
 * no Admin, onde os dois são carregados, ".gp-corpo" do calendário punha o conteúdo da janela de respostas lado a lado. */
(function () {
  'use strict';
  var API = '/api/mural-perguntas';
  var CSS = ''
    + '.gpm-fundo{position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:9000;display:flex;align-items:center;justify-content:center;padding:14px;font-family:system-ui,-apple-system,"Segoe UI",sans-serif}'
    + '.gpm-cx{background:#fff;color:#1E293B;border-radius:12px;width:100%;max-width:440px;max-height:92vh;overflow:auto;box-shadow:0 12px 40px rgba(15,23,42,.3)}'
    + '.gpm-cx.larga{max-width:920px}'
    + '.gpm-cab{padding:14px 18px 10px;border-bottom:1px solid #E2E8F0;display:flex;align-items:flex-start;gap:10px}'
    + '.gpm-cab .t{font-size:11px;font-weight:700;color:#556070;text-transform:uppercase;letter-spacing:.05em}'
    + '.gpm-cab .x{margin-left:auto;background:none;border:none;font-size:20px;line-height:1;color:#556070;cursor:pointer;padding:2px 6px}'
    + '.gpm-corpo{padding:16px 18px}'
    + '.gpm-tit{font-size:18px;font-weight:700;color:#1A2A5E;line-height:1.3}'
    + '.gpm-msg{margin-top:10px;font-size:14px;line-height:1.5;white-space:pre-wrap;word-break:break-word}'
    + '.gpm-prazo{margin-top:10px;font-size:12px;color:#556070}'
    + '.gpm-bts{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:16px}'
    + '.gpm-b{padding:14px 10px;border-radius:10px;font-size:16px;font-weight:700;cursor:pointer;border:2px solid #1A2A5E;background:#fff;color:#1A2A5E;font-family:inherit}'
    + '.gpm-b.sim{background:#1A2A5E;color:#fff}'
    + '.gpm-b.on{outline:3px solid #E8820C;outline-offset:2px}'
    + '.gpm-b:disabled{opacity:.55;cursor:default}'
    + '.gpm-lnk{display:block;width:100%;margin-top:12px;background:none;border:none;color:#556070;font-size:13px;text-decoration:underline;cursor:pointer;padding:8px;font-family:inherit}'
    + '.gpm-ok{margin-top:14px;padding:10px 12px;border:1px solid #BBD7C2;background:#F0F9F2;border-radius:8px;font-size:14px;color:#14532D}'
    + '.gpm-nao{margin-top:14px;padding:10px 12px;border:1px solid #E7B8B8;background:#FDF3F3;border-radius:8px;font-size:14px;color:#7F1D1D}'
    + '.gpm-erro{margin-top:12px;color:#B91C1C;font-size:13px;font-weight:600}'
    + '.gpm-f{display:block;font-size:10px;font-weight:700;color:#556070;text-transform:uppercase;letter-spacing:.04em;margin:0 0 3px}'
    + '.gpm-in{width:100%;box-sizing:border-box;border:1px solid #C5D0DF;border-radius:6px;padding:8px;font-size:14px;font-family:inherit;background:#fff;color:#1E293B}'
    + '.gpm-linha{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end;margin-bottom:12px}'
    + '.gpm-btn{border:1px solid #C5D0DF;background:#fff;color:#1A2A5E;border-radius:6px;padding:7px 12px;font-size:12px;font-weight:600;cursor:pointer;font-family:inherit}'
    + '.gpm-btn.pri{background:#1A2A5E;border-color:#1A2A5E;color:#fff}'
    + '.gpm-btn.del{color:#B91C1C}'
    + '.gpm-tab{width:100%;border-collapse:collapse;font-size:13px}'
    + '.gpm-tab th{text-align:left;font-size:10px;text-transform:uppercase;letter-spacing:.04em;color:#556070;padding:7px 8px;border-bottom:1px solid #C5D0DF;background:#F7F9FC;white-space:nowrap}'
    + '.gpm-tab td{padding:7px 8px;border-bottom:1px solid #E4EAF2;vertical-align:top}'
    + '.gpm-rol{overflow-x:auto;border:1px solid #D9E1EC;border-radius:6px}'
    + '.gpm-item{border:1px solid #D9E1EC;border-radius:8px;padding:10px 12px;margin-bottom:10px;background:#fff}';

  function css() { if (document.getElementById('gpm-css')) return; var s = document.createElement('style'); s.id = 'gpm-css'; s.textContent = CSS; document.head.appendChild(s); }
  function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function dataBR(iso) { iso = String(iso || ''); return iso.length >= 10 ? iso.slice(8, 10) + '/' + iso.slice(5, 7) + '/' + iso.slice(0, 4) : ''; }
  function quandoBR(iso) { if (!iso) return ''; try { return new Date(iso).toLocaleString('pt-BR', { timeZone: 'America/Sao_Paulo', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }); } catch (e) { return ''; } }
  function tk(t) { try { return (typeof t === 'function' ? t() : t) || ''; } catch (e) { return ''; } }
  function api(token, caminho, opts) {
    opts = opts || {};
    opts.headers = Object.assign({ 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + tk(token) }, opts.headers || {});
    return fetch(API + caminho, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        // (02/12/2026) pessoa desligada: o servidor recusa tudo com "Acesso encerrado". Avisa a página, que sai para o login.
        if (r.status === 401 && j && typeof j.detail === 'string' && j.detail.indexOf('Acesso encerrado') === 0) { try { window.dispatchEvent(new CustomEvent('garra-acesso-encerrado', { detail: j.detail })); } catch (x) {} }
        if (!r.ok) { var e = new Error((j && j.detail && (typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail))) || ('Erro ' + r.status)); e.status = r.status; throw e; }
        return j;
      });
    });
  }
  function modal(larga) {
    css();
    var f = document.createElement('div'); f.className = 'gpm-fundo';
    f.innerHTML = '<div class="gpm-cx' + (larga ? ' larga' : '') + '" role="dialog" aria-modal="true"></div>';
    document.body.appendChild(f);
    return { fundo: f, cx: f.firstChild, fechar: function () { if (f.parentNode) f.parentNode.removeChild(f); } };
  }

  /* ═══ 1) A pergunta na tela, ao entrar ═══
     (01/12/2026) Tem X para fechar: fechada sem resposta, volta na próxima entrada no sistema (ou depois de 30 min
     com o app aberto), até a pessoa responder. Só não tem X quando a gestão marcou "Exigir antes do checklist" —
     aí o checklist chama com obrigatoria:true e a tela só sai com a resposta.
     Quiz (tem resposta certa): responde uma vez e a tela mostra na hora se acertou e qual era a resposta certa. */
  var _aberta = null, _ultima = 0, _fechadas = {};
  var VOLTA_EM = 30 * 60 * 1000;

  function checar(o) {
    o = o || {};
    if (!tk(o.token)) return Promise.resolve(0);
    if (_aberta) return Promise.resolve(0);
    var agora = Date.now();
    if (!o.forcar && !o.obrigatoria && agora - _ultima < 60000) return Promise.resolve(0);   // a tela chama a cada volta ao app; o servidor não precisa ouvir todas
    _ultima = agora;
    // (02/12/2026) popup de entrada pede com entrada=1: quem está afastado recebe lista vazia (vê só no Mural)
    return api(o.token, (o.id || o.forcar) ? '/minhas' : '/minhas?entrada=1').then(function (lista) {
      var fila;
      if (o.id) fila = lista.filter(function (p) { return String(p.id) === String(o.id); });
      else if (o.obrigatoria) fila = lista.filter(function (p) { return !p.minha && p.bloqueia_checklist; });
      else if (o.forcar) fila = lista;
      else fila = lista.filter(function (p) { return !p.minha && !(_fechadas[p.id] && agora - _fechadas[p.id] < VOLTA_EM); });
      if (o.id && !fila.length) { aviso('Esta pergunta já foi encerrada ou não é para o seu perfil.'); return 0; }
      if (!fila.length || _aberta) return 0;
      if (!o.obrigatoria) { mostrar(o, fila, 0); return fila.length; }
      return new Promise(function (ok) { var fim = o.aoFechar; o.aoFechar = function () { if (fim) { try { fim(); } catch (e) { } } ok(fila.length); }; mostrar(o, fila, 0); });
    }).catch(function () { return 0; });   // sem internet ou sessão vencida: não atrapalha a entrada (nem o checklist)
  }

  function aviso(txt) {
    var m = modal(false);
    m.cx.innerHTML = '<div class="gpm-corpo"><div class="gpm-msg" style="margin-top:0">' + esc(txt) + '</div><button class="gpm-b sim" style="width:100%;margin-top:16px">Fechar</button></div>';
    m.cx.querySelector('button').onclick = m.fechar;
  }

  function resultadoQuiz(p, r) {   // r: { resposta, acertou, resposta_certa }
    var rot = function (v) { return v === 'sim' ? p.rotulo_sim : p.rotulo_nao; };
    return '<div class="' + (r.acertou ? 'gpm-ok' : 'gpm-nao') + '"><b>' + (r.acertou ? 'Você acertou.' : 'Você errou.') + '</b> Sua resposta: ' + esc(rot(r.resposta)) + '. Resposta certa: <b>' + esc(rot(r.resposta_certa)) + '</b>.</div>';
  }

  function mostrar(o, fila, i) {
    var p = fila[i], m = modal(false);
    _aberta = m;
    var fim = function () { if (o.aoFechar) { try { o.aoFechar(); } catch (e) { } } };
    var sair = function () { m.fechar(); _aberta = null; fim(); };
    var proxima = function () { m.fechar(); _aberta = null; if (i + 1 < fila.length) mostrar(o, fila, i + 1); else fim(); };
    var ja = p.minha ? p.minha.resposta : '', travada = !!(p.quiz && ja), comX = !o.obrigatoria || !!ja;
    m.cx.innerHTML = ''
      + '<div class="gpm-cab"><div class="t">' + (p.quiz ? 'Quiz do Mural' : 'Pergunta do Mural') + (fila.length > 1 ? ' · ' + (i + 1) + ' de ' + fila.length : '') + '</div>' + (comX ? '<button class="x" aria-label="Fechar">×</button>' : '') + '</div>'
      + '<div class="gpm-corpo">'
      + '<div class="gpm-tit">' + esc(p.titulo) + '</div>'
      + (p.imagem_url ? '<img src="' + esc(p.imagem_url) + '" alt="" style="display:block;width:100%;border-radius:8px;margin-top:10px">' : '')
      + (p.mensagem ? '<div class="gpm-msg">' + esc(p.mensagem) + '</div>' : '')
      + '<div class="gpm-prazo">Responda até ' + dataBR(p.prazo) + (p.criado_por ? ' · publicado por ' + esc(p.criado_por) : '') + (o.obrigatoria && !ja ? ' · responda para abrir o checklist' : '') + '</div>'
      + (travada ? resultadoQuiz(p, p.minha) + '<button class="gpm-b sim" data-f="1" style="width:100%;margin-top:16px">Fechar</button>' : ''
        + (p.pede_quantidade ? '<div style="margin-top:14px"><label class="gpm-f" for="gpm-qtd">' + esc(p.rotulo_quantidade) + '</label><input class="gpm-in" id="gpm-qtd" type="number" min="1" max="99" inputmode="numeric" value="' + ((p.minha && p.minha.quantidade) || 1) + '" style="max-width:120px"></div>' : '')
        + '<div class="gpm-bts"><button class="gpm-b sim' + (ja === 'sim' ? ' on' : '') + '" data-r="sim">' + esc(p.rotulo_sim) + '</button><button class="gpm-b' + (ja === 'nao' ? ' on' : '') + '" data-r="nao">' + esc(p.rotulo_nao) + '</button></div>'
        + (p.quiz ? '<div class="gpm-prazo">Vale a primeira resposta.</div>' : '')
        + (ja ? '<div class="gpm-prazo">Sua resposta hoje: <b>' + esc(ja === 'sim' ? p.rotulo_sim : p.rotulo_nao) + '</b>. Toque na outra para trocar.</div>' : '')
        + '<div class="gpm-erro" style="display:none"></div>'
        + (ja ? '<button class="gpm-lnk">Manter como está</button>' : ''))
      + '</div>';
    var erro = m.cx.querySelector('.gpm-erro'), x = m.cx.querySelector('.x');
    if (x) x.onclick = function () { if (!ja) _fechadas[p.id] = Date.now(); sair(); };   // fechou sem responder: volta na próxima entrada
    var lnk = m.cx.querySelector('.gpm-lnk'); if (lnk) lnk.onclick = proxima;
    var f = m.cx.querySelector('[data-f]'); if (f) f.onclick = proxima;
    Array.prototype.forEach.call(m.cx.querySelectorAll('.gpm-b[data-r]'), function (b) {
      b.onclick = function () {
        var r = b.getAttribute('data-r'), corpo = { resposta: r };
        if (p.pede_quantidade && r === 'sim') corpo.quantidade = (m.cx.querySelector('#gpm-qtd') || {}).value;
        Array.prototype.forEach.call(m.cx.querySelectorAll('.gpm-b'), function (b2) { b2.disabled = true; });
        erro.style.display = 'none';
        api(o.token, '/' + p.id + '/responder', { method: 'POST', body: JSON.stringify(corpo) }).then(function (j) {
          var rot = r === 'sim' ? p.rotulo_sim : p.rotulo_nao;
          m.cx.querySelector('.gpm-corpo').innerHTML = '<div class="gpm-tit">' + esc(p.titulo) + '</div>'
            + (j.quiz ? resultadoQuiz(p, { resposta: r, acertou: j.acertou, resposta_certa: j.resposta_certa })
              : '<div class="gpm-ok">Resposta registrada: <b>' + esc(rot) + '</b>.</div><div class="gpm-prazo">Dá para trocar até ' + dataBR(p.prazo) + ', em Minha conta › Mural.</div>')
            + '<button class="gpm-b sim" style="width:100%;margin-top:16px">' + (i + 1 < fila.length ? 'Próxima pergunta' : 'Fechar') + '</button>';
          m.cx.querySelector('.gpm-corpo .gpm-b').onclick = proxima;
          ja = r;
          var x2 = m.cx.querySelector('.x');
          if (!x2) { x2 = document.createElement('button'); x2.className = 'x'; x2.setAttribute('aria-label', 'Fechar'); x2.textContent = '×'; m.cx.querySelector('.gpm-cab').appendChild(x2); }
          x2.onclick = proxima;
        }).catch(function (e) {
          erro.textContent = e.status ? (e.message || 'Não foi possível registrar.') : 'Sem conexão com o sistema. Tente de novo.'; erro.style.display = 'block';
          Array.prototype.forEach.call(m.cx.querySelectorAll('.gpm-b'), function (b2) { b2.disabled = false; });
          // exigida antes do checklist e o envio falhou (sem sinal): a pessoa não pode ficar presa — libera a saída só neste caso
          if (!comX && !m.cx.querySelector('.gpm-lnk')) { var s = document.createElement('button'); s.className = 'gpm-lnk'; s.textContent = 'Não consegui enviar — fechar e tentar depois'; s.onclick = sair; m.cx.querySelector('.gpm-corpo').appendChild(s); }
        });
      };
    });
  }

  /* ═══ 2) Dentro de Minha conta › Mural ═══ */
  function lista(el, o) {
    if (!el) return;
    css();
    api(o.token, '/minhas').then(function (ps) {
      if (!ps.length) { el.innerHTML = ''; return; }
      el.innerHTML = ps.map(function (p) {
        var r = p.minha ? (p.minha.resposta === 'sim' ? p.rotulo_sim : p.rotulo_nao) : '';
        var qz = p.quiz && p.minha ? (p.minha.acertou ? ' · acertou' : ' · errou') : '';
        return '<div class="gpm-item"><div style="font-weight:700;color:#1A2A5E;font-size:13px">' + esc(p.titulo) + '</div>'
          + '<div style="font-size:12px;color:#556070;margin-top:3px">' + (r ? 'Sua resposta: <b style="color:#1E293B">' + esc(r) + '</b>' + qz + ' · ' : '<b style="color:#B91C1C">Aguardando sua resposta</b> · ') + 'até ' + dataBR(p.prazo) + '</div>'
          + '<button class="gpm-btn' + (r ? '' : ' pri') + '" data-id="' + p.id + '" style="margin-top:8px;width:100%;padding:9px">' + (r ? (p.quiz ? 'Ver resultado' : 'Trocar resposta') : 'Responder') + '</button></div>';
      }).join('');
      Array.prototype.forEach.call(el.querySelectorAll('button[data-id]'), function (b) {
        b.onclick = function () { checar({ token: o.token, forcar: true, id: b.getAttribute('data-id'), aoFechar: function () { lista(el, o); } }); };
      });
    }).catch(function () { el.innerHTML = ''; });
  }

  /* ═══ 3) Respostas de uma pergunta (Admin › Mural › botão "Respostas") ═══
     Publicar e editar a pergunta é no formulário do próprio Mural (Novo aviso › Tipo de resposta). */
  function respostas(o) {
    var m = modal(true), id = o.id;
    var fechar = function () { m.fechar(); if (o.aoFechar) { try { o.aoFechar(); } catch (e) { } } };
    function falha(e) { var d = m.cx.querySelector('.gpm-erro'); if (d) { d.textContent = e.message || String(e); d.style.display = 'block'; } }
    var filtro = 'todos';
    m.cx.innerHTML = '<div class="gpm-cab"><div class="t">Mural · Respostas da pergunta</div><button class="x" aria-label="Fechar">×</button></div><div class="gpm-corpo" id="gpm-rel">Carregando…</div>';
    m.cx.querySelector('.x').onclick = fechar;
    function carregar() {
      api(o.token, '/' + id + '/respostas').then(function (d) { pintar(d); }).catch(function (e) { m.cx.querySelector('#gpm-rel').innerHTML = '<div class="gpm-erro">' + esc(e.message) + '</div>'; });
    }
    function rot(d, x) { return x.resposta === 'sim' ? d.pergunta.rotulo_sim : (x.resposta === 'nao' ? d.pergunta.rotulo_nao : 'Sem resposta'); }
    function linhasDe(d) { return d.linhas.filter(function (x) { return filtro === 'todos' || (filtro === 'sem' ? !x.resposta : x.resposta === filtro); }); }
    function tabela(d, comAcao) {
      var q = d.pergunta.pede_quantidade;
      return '<table class="gpm-tab"><thead><tr><th>Nome</th><th>Perfil</th><th>Resposta</th>' + (q ? '<th>Quantidade</th>' : '') + (d.pergunta.quiz ? '<th>Acertou</th>' : '') + '<th>Quando</th><th>Lançado por</th>' + (comAcao ? '<th></th>' : '') + '</tr></thead><tbody>'
        + linhasDe(d).map(function (x) {
          return '<tr><td>' + esc(x.nome) + '</td><td>' + esc(x.perfil) + '</td><td>' + (x.resposta ? '<b>' + esc(rot(d, x)) + '</b>' : '<span style="color:#556070">Sem resposta</span>') + '</td>'
            + (q ? '<td>' + (x.resposta === 'sim' ? (x.quantidade || 1) : '') + '</td>' : '') + (d.pergunta.quiz ? '<td>' + (x.acertou === true ? 'Sim' : (x.acertou === false ? '<b style="color:#B91C1C">Não</b>' : '')) + '</td>' : '')
            + '<td style="white-space:nowrap">' + quandoBR(x.quando) + '</td><td>' + esc(x.lancado_por) + '</td>'
            + (comAcao ? '<td style="text-align:right">' + (x.lancado_por && x.resposta_id ? '<button class="gpm-btn del" data-rid="' + x.resposta_id + '">Desfazer</button>' : '') + '</td>' : '') + '</tr>';
        }).join('') + '</tbody></table>';
    }
    function pintar(d) {
      var p = d.pergunta, r = d.resumo, sem = d.linhas.filter(function (x) { return !x.resposta && x.com_login; });
      var el = m.cx.querySelector('#gpm-rel');
      el.innerHTML = '<div class="gpm-tit" style="font-size:16px">' + esc(p.titulo) + '</div>'
        + '<div class="gpm-prazo">Responder até ' + dataBR(p.prazo) + (p.encerrada ? ' · prazo encerrado' : '') + '</div>'
        + '<div style="margin:12px 0;font-size:14px">' + esc(p.rotulo_sim) + ': <b>' + r.sim + '</b> · ' + esc(p.rotulo_nao) + ': <b>' + r.nao + '</b> · Sem resposta: <b>' + r.sem_resposta + '</b>' + (p.quiz ? ' · Resposta certa: <b>' + esc(p.resposta_certa === 'sim' ? p.rotulo_sim : p.rotulo_nao) + '</b> · Acertaram: <b>' + r.acertos + '</b> (' + r.pct_acerto + '%) · Erraram: <b>' + r.erros + '</b>' : ' · Total de pessoas: <b>' + r.total_pessoas + '</b>') + '</div>'
        + '<div class="gpm-linha"><div style="flex:1 1 180px;max-width:240px"><label class="gpm-f" for="gpm-fil">Mostrar</label><select class="gpm-in" id="gpm-fil"><option value="todos">Todos</option><option value="sim">Só ' + esc(p.rotulo_sim) + '</option><option value="nao">Só ' + esc(p.rotulo_nao) + '</option><option value="sem">Só sem resposta</option></select></div>'
        + '<button class="gpm-btn" data-a="xls">Excel</button><button class="gpm-btn" data-a="imp">Imprimir / PDF</button></div>'
        + '<div class="gpm-rol" id="gpm-tb">' + tabela(d, true) + '</div>'
        + (p.quiz ? '' : ''
          + '<div style="margin-top:16px;font-weight:700;color:#1A2A5E;font-size:13px">Lançar a resposta de quem avisou por fora</div>'
        + '<div class="gpm-linha" style="margin-top:8px"><div style="flex:2 1 200px"><label class="gpm-f" for="gpm-lq">Pessoa</label><select class="gpm-in" id="gpm-lq"><option value="">Sem login (escrever o nome)</option>' + sem.map(function (x) { return '<option value="' + esc(x.login) + '">' + esc(x.nome) + '</option>'; }).join('') + '</select></div>'
        + '<div style="flex:2 1 180px" id="gpm-lnw"><label class="gpm-f" for="gpm-ln">Nome</label><input class="gpm-in" id="gpm-ln" maxlength="120"></div>'
        + '<div style="flex:1 1 110px"><label class="gpm-f" for="gpm-lr">Resposta</label><select class="gpm-in" id="gpm-lr"><option value="sim">' + esc(p.rotulo_sim) + '</option><option value="nao">' + esc(p.rotulo_nao) + '</option></select></div>'
        + (p.pede_quantidade ? '<div style="flex:1 1 80px"><label class="gpm-f" for="gpm-lqt">Quant.</label><input class="gpm-in" id="gpm-lqt" type="number" min="1" max="99" value="1"></div>' : '')
        + '<button class="gpm-btn pri" data-a="lancar" style="padding:9px 14px">Lançar</button></div>')
        + '<div class="gpm-erro" style="display:none"></div>';
      var fil = el.querySelector('#gpm-fil'); fil.value = filtro;
      fil.onchange = function () { filtro = fil.value; el.querySelector('#gpm-tb').innerHTML = tabela(d, true); ligarDesfazer(); };
      var lq = el.querySelector('#gpm-lq'); if (lq) lq.onchange = function () { el.querySelector('#gpm-lnw').style.display = lq.value ? 'none' : 'block'; };
      function ligarDesfazer() {
        Array.prototype.forEach.call(el.querySelectorAll('button[data-rid]'), function (b) {
          b.onclick = function () { api(o.token, '/' + id + '/respostas/' + b.getAttribute('data-rid'), { method: 'DELETE' }).then(carregar).catch(falha); };
        });
      }
      ligarDesfazer();
      var bl = el.querySelector('[data-a="lancar"]'); if (bl) bl.onclick = function () {
        var corpo = { usuario_login: lq.value, nome: el.querySelector('#gpm-ln').value, resposta: el.querySelector('#gpm-lr').value };
        var qt = el.querySelector('#gpm-lqt'); if (qt) corpo.quantidade = qt.value;
        api(o.token, '/' + id + '/lancar', { method: 'POST', body: JSON.stringify(corpo) }).then(carregar).catch(falha);
      };
      el.querySelector('[data-a="xls"]').onclick = function () {
        fetch(API + '/' + id + '/excel', { headers: { 'Authorization': 'Bearer ' + tk(o.token) } }).then(function (x) { if (!x.ok) throw new Error('Não foi possível gerar o Excel'); return x.blob(); })
          .then(function (b) { var a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = 'pergunta-mural-' + id + '.xlsx'; document.body.appendChild(a); a.click(); a.remove(); }).catch(falha);
      };
      el.querySelector('[data-a="imp"]').onclick = function () {
        var w = window.open('', '_blank'); if (!w) return falha(new Error('O navegador bloqueou a janela de impressão'));
        var nomeFiltro = { todos: 'Todos', sim: 'Só ' + p.rotulo_sim, nao: 'Só ' + p.rotulo_nao, sem: 'Só sem resposta' }[filtro];
        w.document.write('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>' + esc(p.titulo) + '</title><style>body{font-family:Arial,sans-serif;color:#111;margin:24px}h1{font-size:16px;color:#001F4D;margin:0 0 4px}p{font-size:12px;margin:2px 0 10px}table{width:100%;border-collapse:collapse;font-size:12px}th{background:#001F4D;color:#fff;text-align:left;padding:6px}td{border:1px solid #999;padding:5px}button{display:none}</style></head><body>'
          + '<h1>Garra Terraplenagem e Caçambas — ' + esc(p.titulo) + '</h1><p>Responder até ' + dataBR(p.prazo) + ' · ' + esc(p.rotulo_sim) + ': ' + r.sim + ' · ' + esc(p.rotulo_nao) + ': ' + r.nao + ' · Sem resposta: ' + r.sem_resposta + (p.quiz ? ' · Acertaram: ' + r.acertos + ' (' + r.pct_acerto + '%)' : ' · Total de pessoas: ' + r.total_pessoas) + ' · Mostrando: ' + esc(nomeFiltro) + '</p>'
          + tabela(d, false) + '</body></html>');
        w.document.close(); w.focus(); setTimeout(function () { w.print(); }, 300);
      };
    }
    carregar();
  }

  window.GarraPergunta = { checar: checar, lista: lista, respostas: respostas };
})();
