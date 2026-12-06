/* (05/12/2026) RH › EPI E UNIFORME — etapa 1: itens, exigência por cargo (B/E), entrega, devolução e folha para assinatura.
 * Arquivo próprio, carregado só pela página do RH (rh/static/rh.html). Usa as funções dela: api, esc, br, toast, modal,
 * fecharModal e a lista de cargos (OP.cargos). Estilos com prefixo "rep-" (nenhum outro arquivo usa; a bateria confere).
 * As regras são do servidor (admin/api/routers/rh_epi.py): a tela só mostra e envia o que foi digitado.
 *
 * O modelo é a ficha em papel da Garra: M.E.R 1, 2, 3 e 4; coluna "Função" com B (básico) e E (específico);
 * uma FOLHA por entrega, com o termo de responsabilidade, assinada à mão.
 *
 *   RhEpi.aba(colaboradorId, el)   → aba "EPI e uniforme" da ficha do colaborador
 *   RhEpi.entregador(el)           → tela de quem só tem "RH — Entregar EPI" (lista enxuta + a mesma aba)
 *   RhEpi.parItens(el)             → Parametrizar › EPI e uniforme › Itens
 *   RhEpi.parExig(el)              → Parametrizar › EPI e uniforme › Exigidos por cargo
 *   RhEpi.parFolha(el)             → Parametrizar › EPI e uniforme › Folha impressa
 *   RhEpi.painel(el)               → (etapa 2) aba "Painel de EPI": pendências, necessidade, folhas sem assinatura, entregas
 *
 * Etapa 2 (05/12/2026): cada folha, depois de assinada à mão, é digitalizada e anexada na própria entrega
 * ("Anexar folha assinada"). Com a folha anexada a entrega não pode mais ser excluída.
 */
(function () {
  'use strict';
  var R = '/rh/api/epi';
  var CSS = ''
    + '.rep-cab{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}'
    + '.rep-cab b.t{color:#1A2A5E;font-size:14px}'
    + '.rep-nota{font-size:11px;color:#64748B}'
    + '.rep-tab{width:100%;border-collapse:collapse;font-size:12px}'
    + '.rep-tab th{text-align:left;font-size:10px;text-transform:uppercase;letter-spacing:.04em;color:#64748B;padding:6px;border-bottom:1px solid #D9E1EC;background:#F8FAFD;white-space:nowrap}'
    + '.rep-tab td{padding:6px;border-bottom:1px solid #EEF2F7;vertical-align:middle}'
    + '.rep-tab td.a{text-align:right;white-space:nowrap}'
    + '.rep-pend{color:#B91C1C;font-weight:600}'
    + '.rep-aviso{color:#92400E;font-weight:600}'
    + '.rep-sec{font-weight:700;color:#1A2A5E;font-size:12px;margin:16px 0 6px}'
    + '.rep-tam{display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;margin-top:10px}'
    + '.rep-tam > div{width:104px}'
    + '.rep-folha{border:1px solid #D9E1EC;border-radius:8px;margin-bottom:10px;overflow:hidden;background:#fff}'
    + '.rep-folha-t{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:7px 10px;background:#F8FAFD;border-bottom:1px solid #D9E1EC;font-size:12px}'
    + '.rep-ln{display:grid;grid-template-columns:minmax(0,1fr) 78px 150px 84px 30px;gap:6px;align-items:end;margin-bottom:6px}'
    + '.rep-doc{display:grid;grid-template-columns:300px minmax(0,1fr);gap:14px;align-items:start}'
    + '.rep-lista{background:#fff;border:1px solid #D9E1EC;border-radius:10px;overflow:hidden}'
    + '.rep-lista input{border:0;border-bottom:1px solid #D9E1EC;border-radius:0}'
    + '.rep-it{display:block;width:100%;text-align:left;border:0;border-bottom:1px solid #EEF2F7;background:#fff;padding:9px 12px;cursor:pointer;font-size:13px;color:#1E293B}'
    + '.rep-it:hover{background:#F8FAFD}.rep-it.on{background:#EEF3FB;box-shadow:inset 3px 0 0 #E8820C}'
    + '.rep-it small{display:block;color:#64748B;font-size:11px;margin-top:1px}'
    + '.rep-det{background:#fff;border:1px solid #D9E1EC;border-radius:10px;padding:14px;min-width:0;overflow-x:auto}'
    + '.rep-cl{width:100%;min-width:44px;height:32px;border:0;background:none;cursor:pointer;font-size:13px;font-weight:700;color:#1A2A5E}'
    + '.rep-cl:hover{background:#EEF2F7}.rep-cl:focus-visible{outline:2px solid #E8820C;outline-offset:-2px}'
    + '.rep-cl[data-c="E"]{font-weight:500;color:#64748B}'
    + '.rep-clique{cursor:pointer}.rep-clique:hover td{background:#F8FAFD}'
    + '.rep-voltar{display:none}'
    + '@media (max-width:820px){.rep-doc{grid-template-columns:minmax(0,1fr)}.rep-ln{grid-template-columns:minmax(0,1fr) 64px}.rep-ln > :nth-child(3){grid-column:1}.rep-ln .rep-x{grid-column:1 / -1;justify-self:end;width:44px;margin-bottom:8px}'
    + '.rep-doc.rep-aberto .rep-lista{display:none}.rep-doc:not(.rep-aberto) .rep-det{display:none}.rep-voltar{display:inline-block}}';
  function css() { if (document.getElementById('rep-css')) return; var s = document.createElement('style'); s.id = 'rep-css'; s.textContent = CSS; document.head.appendChild(s); }

  var MER = { 1: 'Substituição por dano justificado', 2: 'Substituição por dano próprio ou perda', 3: 'Devolução / demissão / mudança de função', 4: 'Primeira entrega / admissão' };
  var TAM = [['calcado', 'Calçado'], ['camisa', 'Camisa'], ['calca', 'Calça'], ['luva', 'Luva']];
  var _itens = null, _d = null, _cid = null, _el = null, _inat = false, _exig = null;

  function erro(e) { toast('❌ ' + (e.message || e)); }
  function hojeISO() { var d = new Date(); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function dias(a, b) { return Math.round((new Date(a + 'T00:00:00') - new Date(b + 'T00:00:00')) / 86400000); }
  function qtd(v) { return String(Number(v)).replace('.', ','); }
  function unid(u) { return u === 'PAR' ? 'par' : 'unid.'; }
  function tipo(t) { return t === 'UNIFORME' ? 'Uniforme' : 'EPI'; }
  function carregarItens() { return api(R + '/itens').then(function (r) { _itens = r.itens; return _itens; }); }

  function situacao(x, hoje) {
    if (x.situacao === 'nunca') return '<span class="rep-pend">Nunca entregue</span>';
    if (x.situacao === 'vencido') return '<span class="rep-pend">Troca vencida há ' + dias(hoje, x.proxima) + ' dia(s)</span>';
    if (x.situacao === 'vence') return '<span class="rep-aviso">Troca em ' + dias(x.proxima, hoje) + ' dia(s)</span>';
    if (x.situacao === 'em_dia') return 'Em dia';
    return x.ultima ? 'Entregue' : '<span class="rep-nota">conforme a necessidade</span>';
  }

  /* ══ Aba da ficha ══ */
  function aba(cid, el) {
    css(); _cid = cid; _el = el;
    el.innerHTML = '<div class="vazio">Carregando…</div>';
    return Promise.all([api(R + '/colaborador/' + cid), _itens ? Promise.resolve(_itens) : carregarItens()]).then(function (rs) {
      _d = rs[0]; desenhar();
    }).catch(function (e) { el.innerHTML = '<div class="vazio">' + esc(e.message || e) + '</div>'; });
  }
  function desenhar() {
    var d = _d, el = _el, bas = d.exigidos.filter(function (x) { return x.classe === 'B'; });
    var pend = bas.filter(function (x) { return x.situacao === 'nunca' || x.situacao === 'vencido'; }).length;
    var deslig = d.colaborador.situacao === 'desligado';
    var resumo = !d.colaborador.cargo_nome ? 'Colaborador sem cargo: não há itens exigidos.'
      : !d.exigidos.length ? 'O cargo ' + esc(d.colaborador.cargo_nome) + ' ainda não tem itens definidos em Parametrizar › EPI e uniforme.'
      : 'O cargo exige <b>' + bas.length + '</b> item(ns) de uso contínuo: ' + (pend ? '<span class="rep-pend">' + pend + ' pendente(s)</span>' : 'todos entregues') + '.';
    var h = '<div class="rep-cab"><span>' + resumo + '</span><span style="display:flex;gap:6px">'
      + (d.entregas.length ? '<button class="btn" id="rep-hist">Imprimir histórico</button>' : '')
      + (deslig ? '' : '<button class="btn pri" id="rep-entregar">Entregar EPI</button>') + '</span></div>';
    h += '<div class="rep-tam">' + TAM.map(function (t) { return '<div><label class="f" for="rep-t-' + t[0] + '">' + t[1] + '</label><input id="rep-t-' + t[0] + '" maxlength="12" value="' + esc(d.tamanhos[t[0]]) + '"></div>'; }).join('')
      + '<span class="rep-nota" style="padding-bottom:8px">Tamanhos: gravam ao sair do campo.</span></div>';
    if (d.exigidos.length) {
      h += '<div class="rep-sec">Exigido pelo cargo</div><table class="rep-tab"><thead><tr><th>Item</th><th>Tipo</th><th>Uso</th><th>CA</th><th>Última entrega</th><th>Próxima troca</th><th>Situação</th></tr></thead><tbody>'
        + d.exigidos.map(function (x) {
          return '<tr><td>' + esc(x.nome) + '</td><td>' + tipo(x.tipo) + '</td><td>' + (x.classe === 'B' ? 'Básico' : 'Específico') + '</td><td>' + esc(x.ca) + (x.ca_vencido ? ' <span class="rep-aviso" title="A validade do CA cadastrada já passou">CA vencido</span>' : '') + '</td><td>' + (x.ultima ? br(x.ultima) : '—') + '</td><td>' + (x.proxima ? br(x.proxima) : '—') + '</td><td>' + situacao(x, d.hoje) + '</td></tr>';
        }).join('') + '</tbody></table>';
    }
    h += '<div class="rep-sec">Entregas registradas</div>';
    if (!d.entregas.length) h += '<div class="rep-nota">Nenhuma entrega registrada no sistema.</div>';
    d.entregas.forEach(function (e) {
      h += '<div class="rep-folha"><div class="rep-folha-t"><span><b>Folha ' + e.folha + '</b> · ' + br(e.data) + ' · entregue por ' + esc(e.registrado_nome) + '</span><span style="display:flex;gap:6px">'
        + (e.assinada ? '<span class="rep-nota">assinada, anexada em ' + br(e.folha_em) + '</span><button class="btn peq" data-ver="' + e.id + '">Ver folha assinada</button>' : '<span class="rep-aviso">sem a folha assinada</span><button class="btn peq" data-anx="' + e.id + '">Anexar folha assinada</button>')
        + '<button class="btn peq" data-imp="' + e.id + '">Imprimir folha</button>' + (e.minha && !e.assinada ? '<button class="btn peq del" data-exc="' + e.id + '" title="excluir a entrega">✕</button>' : '') + '</span></div>'
        + '<table class="rep-tab"><thead><tr><th>Qtd.</th><th>CA</th><th>Equipamento</th><th>M.E.R</th><th>Função</th><th>Devolução</th></tr></thead><tbody>'
        + e.itens.map(function (i) {
          var dev = i.data_devolucao ? br(i.data_devolucao) + (i.devolucao_minha ? ' <button class="btn peq" data-desf="' + i.id + '" title="desfazer a devolução">desfazer</button>' : '')
            : '<button class="btn peq" data-dev="' + i.id + '" data-min="' + e.data + '">Registrar devolução</button>';
          return '<tr><td style="white-space:nowrap">' + qtd(i.quantidade) + ' ' + unid(i.unidade) + '</td><td>' + esc(i.ca) + '</td><td>' + esc(i.descricao) + (i.tamanho ? ' <span class="rep-nota">tam. ' + esc(i.tamanho) + '</span>' : '') + '</td><td title="' + esc(MER[i.mer] || '') + '">' + i.mer + '</td><td>' + esc(i.classe || 'NA') + '</td><td>' + dev + '</td></tr>';
        }).join('') + '</tbody></table></div>';
    });
    h += '<div class="rep-nota" style="margin-top:8px">M.E.R: 1 dano justificado · 2 dano próprio ou perda · 3 devolução / demissão / mudança de função · 4 primeira entrega / admissão. Função: B básico (uso contínuo) · E específico (uso eventual) · NA não se aplica.</div>';
    el.innerHTML = h;
    TAM.forEach(function (t) { el.querySelector('#rep-t-' + t[0]).onchange = salvarTamanhos; });
    var b = el.querySelector('#rep-entregar'); if (b) b.onclick = entregar;
    b = el.querySelector('#rep-hist'); if (b) b.onclick = function () { imprimir(d.entregas.slice().reverse(), null); };
    each(el, 'button[data-imp]', function (x) { x.onclick = function () { imprimir([achar(x.getAttribute('data-imp'))], null); }; });
    each(el, 'button[data-exc]', function (x) { x.onclick = function () { excluir(x.getAttribute('data-exc')); }; });
    each(el, 'button[data-anx]', function (x) { x.onclick = function () { anexar(x.getAttribute('data-anx'), recarregar); }; });
    each(el, 'button[data-ver]', function (x) { x.onclick = function () { verFolha(x.getAttribute('data-ver')); }; });
    each(el, 'button[data-dev]', function (x) { x.onclick = function () { devolver(x.getAttribute('data-dev'), x.getAttribute('data-min')); }; });
    each(el, 'button[data-desf]', function (x) { x.onclick = function () { if (!confirm('Desfazer a devolução deste item?')) return; api(R + '/entrega-itens/' + x.getAttribute('data-desf') + '/devolucao', { method: 'POST', body: JSON.stringify({ data: null }) }).then(recarregar).catch(erro); }; });
  }
  function each(el, sel, f) { Array.prototype.forEach.call(el.querySelectorAll(sel), f); }
  function achar(id) { return _d.entregas.filter(function (e) { return e.id === id; })[0]; }
  function recarregar() { return aba(_cid, _el); }
  function salvarTamanhos() {
    var b = {}; TAM.forEach(function (t) { b[t[0]] = _el.querySelector('#rep-t-' + t[0]).value; _d.tamanhos[t[0]] = b[t[0]].trim(); });
    api(R + '/colaborador/' + _cid + '/tamanhos', { method: 'PUT', body: JSON.stringify(b) }).then(function () { toast('Tamanhos salvos'); }).catch(erro);
  }
  function excluir(id) {
    var e = achar(id);
    if (!confirm('Excluir a Folha ' + e.folha + ' (' + br(e.data) + ', ' + e.itens.length + ' item(ns))?\n\nUse só para entrega lançada por engano. Se a folha já foi assinada, guarde o papel.')) return;
    api(R + '/entregas/' + id, { method: 'DELETE' }).then(function () { toast('Entrega excluída'); recarregar(); }).catch(erro);
  }
  /* ── etapa 2: folha assinada ── */
  function tok() { try { return sessionStorage.getItem('garra_rh_token') || localStorage.getItem('garra_token') || ''; } catch (e) { return ''; } }
  function anexar(eid, depois) {
    var inp = document.createElement('input'); inp.type = 'file'; inp.accept = 'application/pdf,image/jpeg,image/png,image/webp';
    inp.onchange = function () {
      var f = inp.files && inp.files[0]; if (!f) return;
      if (f.size > 10 * 1024 * 1024) { toast('Arquivo acima de 10 MB'); return; }
      var fd = new FormData(); fd.append('ficheiro', f);
      toast('Enviando a folha…');
      api(R + '/entregas/' + eid + '/folha', { method: 'POST', body: fd }).then(function () { toast('Folha assinada anexada'); if (depois) depois(); }).catch(erro);
    };
    inp.click();
  }
  function verFolha(eid) {
    var w = window.open('', '_blank');
    api(R + '/entregas/' + eid + '/folha').then(function (r) { if (w) w.location = r.url; else location.href = r.url; }).catch(function (e) { if (w) w.close(); erro(e); });
  }

  function devolver(lid, min) {
    modal('Registrar devolução (M.E.R 3)',
      '<div style="max-width:220px"><label class="f" for="rep-dd">Data da devolução</label><input type="date" id="rep-dd" value="' + hojeISO() + '" min="' + min + '" max="' + hojeISO() + '"></div>'
      + '<div class="hint" style="margin-top:8px">Devolução, demissão ou mudança de função. A data aparece na linha do item e na folha reimpressa.</div>',
      'Registrar', function () {
        return api(R + '/entrega-itens/' + lid + '/devolucao', { method: 'POST', body: JSON.stringify({ data: document.getElementById('rep-dd').value }) })
          .then(function () { toast('Devolução registrada'); recarregar(); }).catch(function (e) { erro(e); return false; });
      });
  }

  /* ══ Entregar ══ */
  function tamanhoDe(it) {
    var n = (it.nome || '').toLowerCase(), t = _d.tamanhos;
    if (/botina|bota|cal[cç]ado|sapato/.test(n)) return t.calcado;
    if (/camis|jaleco|colete|jaqueta/.test(n)) return t.camisa;
    if (/cal[cç]a|bermuda/.test(n)) return t.calca;
    if (/luva/.test(n)) return t.luva;
    return '';
  }
  function linhaHTML(n, itemId, mer) {
    var ativos = _itens.filter(function (i) { return i.ativo; });
    var exig = {}; _d.exigidos.forEach(function (x) { exig[x.item_id] = x; });
    var doCargo = ativos.filter(function (i) { return exig[i.id]; }), outros = ativos.filter(function (i) { return !exig[i.id]; });
    var op = function (i) { return '<option value="' + i.id + '"' + (i.id === itemId ? ' selected' : '') + '>' + esc(i.nome) + (i.ca ? ' · CA ' + esc(i.ca) : '') + '</option>'; };
    return '<div class="rep-ln" data-ln="' + n + '">'
      + '<div><label class="f">Equipamento</label><select class="rep-i"><option value="">Escolha o item</option>'
      + (doCargo.length ? '<optgroup label="Exigidos pelo cargo">' + doCargo.map(op).join('') + '</optgroup>' : '')
      + (outros.length ? '<optgroup label="Outros itens">' + outros.map(op).join('') + '</optgroup>' : '') + '</select></div>'
      + '<div><label class="f">Qtd.</label><input class="rep-q" inputmode="decimal" value="1"></div>'
      + '<div><label class="f">M.E.R</label><select class="rep-m">' + [4, 1, 2].map(function (m) { return '<option value="' + m + '"' + (m === mer ? ' selected' : '') + '>' + m + ' — ' + (m === 4 ? 'primeira entrega' : m === 1 ? 'dano justificado' : 'dano próprio / perda') + '</option>'; }).join('') + '</select></div>'
      + '<div><label class="f">Tamanho</label><input class="rep-t" maxlength="12"></div>'
      + '<button class="btn peq del rep-x" title="tirar esta linha" style="height:30px">✕</button></div>';
  }
  function entregar() {
    if (!_itens.filter(function (i) { return i.ativo; }).length) { toast('Cadastre os itens em Parametrizar › EPI e uniforme › Itens'); return; }
    var pend = _d.exigidos.filter(function (x) { return x.classe === 'B' && (x.situacao === 'nunca' || x.situacao === 'vencido'); });
    var n = 0, ini = pend.length ? pend.map(function (x) { return linhaHTML(n++, x.item_id, x.ultima ? 1 : 4); }).join('') : linhaHTML(n++, '', 4);
    modal('Entregar EPI — ' + _d.colaborador.nome,
      '<div style="max-width:200px;margin-bottom:12px"><label class="f" for="rep-data">Data da entrega</label><input type="date" id="rep-data" value="' + hojeISO() + '" max="' + hojeISO() + '"></div>'
      + '<div id="rep-lns">' + ini + '</div><button class="btn peq" id="rep-mais">+ incluir outro item</button>'
      + '<div class="hint" style="margin-top:10px">' + (pend.length ? 'Já vieram os itens básicos pendentes; tire os que não forem entregues agora. ' : '') + 'Ao salvar, a entrega vira uma folha numerada para o colaborador assinar.</div><div class="erro" id="rep-erro"></div>',
      'Salvar e imprimir folha', function () {
        var linhas = [], er = document.getElementById('rep-erro');
        each(document.getElementById('rep-lns'), '.rep-ln', function (l) {
          var i = l.querySelector('.rep-i').value; if (!i) return;
          linhas.push({ item_id: i, quantidade: l.querySelector('.rep-q').value, mer: parseInt(l.querySelector('.rep-m').value, 10), tamanho: l.querySelector('.rep-t').value });
        });
        if (!linhas.length) { er.textContent = 'Escolha ao menos um item.'; return false; }
        var w = window.open('', '_blank');     // aberta antes do envio: depois dele o navegador bloquearia a janela
        return api(R + '/colaborador/' + _cid + '/entregas', { method: 'POST', body: JSON.stringify({ data: document.getElementById('rep-data').value, itens: linhas }) })
          .then(function (r) { toast('Entrega registrada · Folha ' + r.folha); return recarregar().then(function () { var e = achar(r.id); if (e) imprimir([e], w); else if (w) w.close(); }); })
          .catch(function (e) { if (w) w.close(); er.textContent = e.message || String(e); return false; });
      }, true);
    var box = document.getElementById('rep-lns');
    var ligar = function () {
      each(box, '.rep-ln', function (l) {
        var s = l.querySelector('.rep-i'), t = l.querySelector('.rep-t');
        var aoMudar = function () { var it = _itens.filter(function (i) { return i.id === s.value; })[0]; t.value = it ? (tamanhoDe(it) || '') : ''; };
        if (!s._ok) { s._ok = true; s.onchange = aoMudar; if (s.value) aoMudar(); }
        l.querySelector('.rep-x').onclick = function () { if (box.querySelectorAll('.rep-ln').length > 1) l.remove(); else { s.value = ''; t.value = ''; } };
      });
    };
    ligar();
    document.getElementById('rep-mais').onclick = function () { box.insertAdjacentHTML('beforeend', linhaHTML(n++, '', 1)); ligar(); };
  }

  /* ══ Folha impressa — o layout e o termo da ficha em papel da Garra ══ */
  function imprimir(entregas, w) {
    var d = _d, c = d.colaborador, f = d.folha, uma = entregas.length === 1;
    var linhas = [];
    entregas.forEach(function (e) { e.itens.forEach(function (i) { linhas.push({ e: e, i: i }); }); });
    var corpo = linhas.map(function (x) {
      return '<tr><td class="c">' + br(x.e.data) + '</td><td class="c">' + qtd(x.i.quantidade) + ' ' + (x.i.unidade === 'PAR' ? 'PAR' : 'UNID') + '</td><td class="c">' + esc(x.i.ca) + '</td><td>' + esc(x.i.descricao) + (x.i.tamanho ? ' — tam. ' + esc(x.i.tamanho) : '') + '</td><td class="c">' + (x.i.data_devolucao ? br(x.i.data_devolucao) : '') + '</td><td class="c">' + x.i.mer + (x.i.data_devolucao ? ' / 3' : '') + '</td><td class="c">' + esc(x.i.classe || 'NA') + '</td><td class="as"></td><td>' + esc(x.e.registrado_nome) + '</td></tr>';
    }).join('');
    var doc = '<!DOCTYPE html><html lang="pt-BR"><head><meta charset="UTF-8"><title>Ficha de EPI · ' + esc(c.nome) + (uma ? ' · Folha ' + entregas[0].folha : '') + '</title><style>'
      + '@page{size:A4 landscape;margin:10mm}*{box-sizing:border-box;margin:0;padding:0;font-family:Arial,Helvetica,sans-serif}body{font-size:10.5px;color:#111;border:1.5px solid #FF9500;padding:8px}'
      + '.top{display:flex;align-items:center;gap:14px;border:1px solid #001F4D;padding:6px 10px}.top img{height:44px}.top h1{flex:1;text-align:center;font-size:15px;color:#001F4D}.top .fl{font-size:11px;font-weight:700;color:#001F4D;white-space:nowrap}'
      + '.cab{display:grid;grid-template-columns:1.2fr 1.3fr .9fr;border:1px solid #001F4D;border-top:0}.cab > div{padding:5px 8px;border-right:1px solid #001F4D;line-height:1.55}.cab > div:last-child{border-right:0}'
      + '.cab b{color:#001F4D}h2{background:#001F4D;color:#fff;font-size:11px;text-align:center;padding:3px;margin-top:6px}'
      + '.termo{border:1px solid #001F4D;border-top:0;padding:6px 10px;line-height:1.5}.termo ul{margin:2px 0 2px 18px}'
      + '.ass{display:flex;justify-content:space-between;gap:20px;margin:10px 4px 6px}.ass .lin{flex:1;border-bottom:1px solid #111;margin-left:6px}'
      + 'table{width:100%;border-collapse:collapse;margin-top:6px}th{background:#001F4D;color:#fff;font-size:9.5px;padding:4px;border:1px solid #001F4D}td{border:1px solid #777;padding:5px 4px;height:26px}td.c{text-align:center;white-space:nowrap}td.as{width:22%}'
      + '.obs{margin-top:6px;font-size:9.5px}.rod{margin-top:4px;font-size:9px;color:#555;display:flex;justify-content:space-between}'
      + '</style></head><body>'
      + '<div class="top"><img src="/static/icons/logo.png" alt="" onerror="this.style.display=\'none\'"><h1>FICHA DE ENTREGA DE EQUIPAMENTO DE PROTEÇÃO INDIVIDUAL</h1><span class="fl">' + (uma ? 'FOLHA ' + entregas[0].folha : 'HISTÓRICO') + '</span></div>'
      + '<div class="cab"><div><b>EMPRESA:</b> ' + esc(f.empresa) + '<br><b>NOME DO FUNCIONÁRIO:</b> ' + esc(c.nome) + '<br><b>FUNÇÃO:</b> ' + esc((uma && entregas[0].cargo_nome) || c.cargo_nome) + '<br><b>DATA DA ADMISSÃO:</b> ' + (c.data_admissao ? br(c.data_admissao) : '') + '<br><b>DATA DA DEMISSÃO:</b> ' + (c.data_desligamento ? br(c.data_desligamento) : '') + '</div>'
      + '<div><b>M.E.R: MOTIVOS PARA ENTREGA E RECEBIMENTO</b><br>1, SUBSTITUIÇÃO POR DANO JUSTIFICADO<br>2, SUBSTITUIÇÃO POR DANO PRÓPRIO OU PERDA<br>3, DEVOLUÇÃO / DEMISSÃO / MUDANÇA DE FUNÇÃO<br>4, PRIMEIRA ENTREGA / ADMISSÃO</div>'
      + '<div><b>LEGENDA</b><br>CA: CERTIFICADO DE APROVAÇÃO<br>M.E.R: MOTIVOS PARA ENTREGA E RECEBIMENTO<br>B: BÁSICO (USO CONTÍNUO)<br>E: ESPECÍFICO (USO EVENTUAL)<br>NA: NÃO SE APLICA</div></div>'
      + (uma ? '<h2>TERMO DE RESPONSABILIDADE</h2><div class="termo">Declaro para os devidos fins que recebi os E.P.I´S (Equipamento de Proteção Individual) abaixo descritos e me comprometo:'
        + '<ul><li>Usá-los apenas para as finalidades a que se destinam;</li><li>Responsabilizar-me por sua guarda e conservação;</li><li>Comunicar ao empregador qualquer modificação que os tornem impróprios para o uso;</li>'
        + '<li>Responsabilizar-me pela danificação do E.P.I devido ao uso inadequado ou fora das atividades a que se destinam, bem como pelo seu extravio.</li></ul>'
        + 'Declaro ainda estar ciente de que o uso é obrigatório, sob pena de ser punido conforme Lei nº 6.514, de 22/12/78, artigo 158.<br>'
        + 'Declaro, ainda, que recebi treinamento referente ao uso e conservação do E.P.I segundo as Normas de Segurança do Trabalho.'
        + '<div class="ass"><span>' + esc(f.cidade) + ', ______ de ____________________ de 20____ .</span><span style="display:flex;flex:1;max-width:46%"><b>CIENTE:</b><span class="lin"></span></span></div></div>' : '')
      + '<table><thead><tr><th>DATA DA ENTREGA</th><th>UNID/PAR</th><th>CA</th><th>EQUIPAMENTO DE PROTEÇÃO INDIVIDUAL</th><th>DATA DA DEVOLUÇÃO</th><th>M.E.R</th><th>Função</th><th>ASSINATURA DO COLABORADOR</th><th>RESPONSÁVEL PELA ENTREGA</th></tr></thead><tbody>' + corpo + '</tbody></table>'
      + '<div class="obs">OBS: legenda da coluna Função, conforme a empresa especializada em segurança do trabalho: B – Básico (uso contínuo) · E – Específico (uso eventual, conforme a necessidade) · NA – Não se aplica.</div>'
      + '<div class="rod"><span>Emitida pelo Garra Sistemas em ' + br(d.hoje) + (uma ? '' : ' · histórico para consulta: as assinaturas estão nas folhas de cada entrega') + '</span><span>' + linhas.length + ' item(ns)</span></div>'
      + '</body></html>';
    w = w || window.open('', '_blank');
    if (!w) { toast('O navegador bloqueou a janela de impressão. Libere pop-ups para este site.'); return; }
    w.document.open(); w.document.write(doc); w.document.close();
    setTimeout(function () { try { w.focus(); w.print(); } catch (e) { } }, 400);
  }

  /* ══ Tela de quem só entrega ══ */
  function entregador(el) {
    css();
    el.innerHTML = '<div class="rep-doc" id="rep-doc"><div class="rep-lista"><input id="rep-busca" placeholder="Buscar colaborador" aria-label="Buscar colaborador"><div id="rep-cols"><div class="vazio">Carregando…</div></div></div>'
      + '<div class="rep-det"><button class="btn peq rep-voltar" id="rep-voltar" style="margin-bottom:10px">← Colaboradores</button><div id="rep-nome" style="font-weight:700;color:#1A2A5E;margin-bottom:8px"></div><div id="rep-ficha"><div class="vazio">Escolha um colaborador para ver o EPI e registrar a entrega.</div></div></div></div>';
    var cols = [], atual = null;
    var lista = function () {
      var t = document.getElementById('rep-busca').value.trim().toLowerCase();
      var v = cols.filter(function (c) { return !t || (c.nome + ' ' + c.cargo_nome).toLowerCase().indexOf(t) >= 0; });
      document.getElementById('rep-cols').innerHTML = v.map(function (c) {
        return '<button class="rep-it' + (c.id === atual ? ' on' : '') + '" data-c="' + c.id + '">' + esc(c.nome) + '<small>' + esc(c.cargo_nome || 'sem cargo') + (c.pendentes ? ' · <span class="rep-pend">' + c.pendentes + ' pendente(s)</span>' : '') + '</small></button>';
      }).join('') || '<div class="vazio">Ninguém encontrado.</div>';
      each(document.getElementById('rep-cols'), '.rep-it', function (b) {
        b.onclick = function () {
          atual = b.getAttribute('data-c'); var c = cols.filter(function (x) { return x.id === atual; })[0];
          document.getElementById('rep-nome').textContent = c.nome + (c.cargo_nome ? ' · ' + c.cargo_nome : '');
          document.getElementById('rep-doc').classList.add('rep-aberto'); lista();
          aba(atual, document.getElementById('rep-ficha'));
        };
      });
    };
    var carregar = function () { return api(R + '/colaboradores').then(function (r) { cols = r; lista(); }); };
    document.getElementById('rep-busca').oninput = lista;
    document.getElementById('rep-voltar').onclick = function () { document.getElementById('rep-doc').classList.remove('rep-aberto'); carregar().catch(erro); };
    carregar().catch(function (e) { document.getElementById('rep-cols').innerHTML = '<div class="vazio">' + esc(e.message || e) + '</div>'; });
  }

  /* ══ Parametrizar › Itens ══ */
  function parItens(el) {
    css();
    carregarItens().then(function (itens) {
      var nIn = itens.filter(function (i) { return !i.ativo; }).length, v = itens.filter(function (i) { return i.ativo || _inat; });
      el.innerHTML = '<div class="pmz-cab"><b>Itens de EPI e uniforme</b><span style="display:flex;gap:12px;align-items:center">' + (nIn ? '<label class="pmz-inat"><input type="checkbox" id="rep-inat"' + (_inat ? ' checked' : '') + '> mostrar inativos</label>' : '') + '<button class="btn pri peq" id="rep-novo">+ Adicionar item</button></span></div>'
        + '<div class="hint">EPI precisa do número do CA. Prazo de troca é opcional: vazio = troca só por dano ou perda. Depois marque, em “Exigidos por cargo”, quem usa cada item.</div>'
        + (v.length ? '<table class="t" style="margin-top:8px"><thead><tr><th>Item</th><th>Tipo</th><th>CA</th><th>Validade do CA</th><th>Unid.</th><th>Troca</th><th></th></tr></thead><tbody>' + v.map(function (i) {
          return '<tr><td><b>' + esc(i.nome) + '</b>' + (i.ativo ? '' : ' <span class="muted">· inativo</span>') + '</td><td>' + tipo(i.tipo) + '</td><td>' + esc(i.ca) + '</td><td>' + (i.ca_validade ? br(i.ca_validade) + (i.ca_validade < hojeISO() ? ' <span class="rep-aviso">vencido</span>' : '') : '') + '</td><td>' + unid(i.unidade) + '</td><td>' + (i.troca_meses ? i.troca_meses + ' meses' : '<span class="muted">por dano ou perda</span>') + '</td>'
            + '<td style="text-align:right;white-space:nowrap"><button class="btn peq" data-ed="' + i.id + '">editar</button> <button class="btn peq del" data-ex="' + i.id + '" title="excluir do cadastro">✕</button></td></tr>';
        }).join('') + '</tbody></table>' : '<div class="vazio" style="margin-top:10px">Nenhum item cadastrado. Comece pelos EPIs da Ordem de Serviço de cada cargo.</div>');
      el.querySelector('#rep-novo').onclick = function () { itemEditar(null, el); };
      var ck = el.querySelector('#rep-inat'); if (ck) ck.onchange = function () { _inat = ck.checked; parItens(el); };
      each(el, 'button[data-ed]', function (b) { b.onclick = function () { itemEditar(b.getAttribute('data-ed'), el); }; });
      each(el, 'button[data-ex]', function (b) {
        b.onclick = function () {
          var i = itens.filter(function (x) { return x.id === b.getAttribute('data-ex'); })[0];
          if (!confirm('Excluir "' + i.nome + '" do cadastro?\n\nSe já houve entrega deste item, ele fica inativo (o histórico continua).')) return;
          api(R + '/itens/' + i.id, { method: 'DELETE' }).then(function (r) { toast(r.inativado ? 'Item inativado (já tem entrega)' : 'Item excluído'); _exig = null; parItens(el); }).catch(erro);
        };
      });
    }).catch(function (e) { el.innerHTML = '<div class="vazio">' + esc(e.message || e) + '</div>'; });
  }
  function itemEditar(id, el) {
    var i = id ? _itens.filter(function (x) { return x.id === id; })[0] : { nome: '', tipo: 'EPI', ca: '', ca_validade: '', unidade: 'UNID', troca_meses: '', ativo: true };
    var sel = function (idc, ops, v) { return '<select id="' + idc + '">' + ops.map(function (o) { return '<option value="' + o[0] + '"' + (o[0] === v ? ' selected' : '') + '>' + o[1] + '</option>'; }).join('') + '</select>'; };
    modal(id ? 'Editar item' : 'Novo item de EPI ou uniforme',
      '<div><label class="f" for="rep-in">Nome *</label><input id="rep-in" maxlength="120" value="' + esc(i.nome) + '" placeholder="Calçado de segurança tipo botina"></div>'
      + '<div class="grid g3" style="margin-top:10px"><div><label class="f" for="rep-it">Tipo</label>' + sel('rep-it', [['EPI', 'EPI'], ['UNIFORME', 'Uniforme']], i.tipo) + '</div>'
      + '<div><label class="f" for="rep-ic">CA</label><input id="rep-ic" maxlength="20" inputmode="numeric" value="' + esc(i.ca) + '"></div>'
      + '<div><label class="f" for="rep-iv">Validade do CA</label><input type="date" id="rep-iv" value="' + (i.ca_validade || '') + '"></div></div>'
      + '<div class="grid g3" style="margin-top:10px"><div><label class="f" for="rep-iu">Entregue por</label>' + sel('rep-iu', [['UNID', 'Unidade'], ['PAR', 'Par']], i.unidade) + '</div>'
      + '<div><label class="f" for="rep-im">Troca a cada (meses)</label><input id="rep-im" inputmode="numeric" maxlength="3" value="' + (i.troca_meses || '') + '" placeholder="vazio = por dano"></div>'
      + (id ? '<div><label class="f" for="rep-ia">Ativo</label>' + sel('rep-ia', [['1', 'Sim'], ['0', 'Não (some das listas)']], i.ativo ? '1' : '0') + '</div>' : '<div></div>') + '</div><div class="erro" id="rep-ie"></div>',
      'Salvar', function () {
        var g = function (x) { return document.getElementById(x); }, at = g('rep-ia');
        var b = { id: id || null, nome: g('rep-in').value, tipo: g('rep-it').value, ca: g('rep-ic').value, ca_validade: g('rep-iv').value || null, unidade: g('rep-iu').value, troca_meses: g('rep-im').value, ativo: at ? at.value === '1' : true };
        return api(R + '/itens', { method: 'POST', body: JSON.stringify(b) }).then(function () { toast('Item salvo'); _exig = null; parItens(el); })
          .catch(function (e) { g('rep-ie').textContent = e.message || String(e); return false; });
      });
    var t = document.getElementById('rep-it'), aj = function () { var u = t.value === 'UNIFORME'; document.getElementById('rep-ic').disabled = u; document.getElementById('rep-iv').disabled = u; if (u) { document.getElementById('rep-ic').value = ''; document.getElementById('rep-iv').value = ''; } };
    t.onchange = aj; aj();
  }

  /* ══ Parametrizar › Exigidos por cargo (grade com B / E) ══ */
  function parExig(el) {
    css();
    Promise.all([carregarItens(), api(R + '/exigencias')]).then(function (rs) {
      var itens = rs[0].filter(function (i) { return i.ativo; }), cargos = ((typeof OP !== 'undefined' && OP && OP.cargos) || []).filter(function (c) { return c.ativo; });
      _exig = rs[1];
      var cab = '<div class="pmz-cab"><b>EPIs e uniformes exigidos por cargo</b></div><div class="hint">Clique no cruzamento: <b>B</b> = básico, uso contínuo (gera pendência se não foi entregue) · <b>E</b> = específico, uso eventual · vazio = não se aplica. Use a Ordem de Serviço de cada cargo como fonte.</div>';
      if (!itens.length) { el.innerHTML = cab + '<div class="vazio" style="margin-top:10px">Cadastre primeiro os itens, em “Itens”.</div>'; return; }
      if (!cargos.length) { el.innerHTML = cab + '<div class="vazio" style="margin-top:10px">Nenhum cargo ainda. Os cargos chegam com a importação do MAIS.</div>'; return; }
      el.innerHTML = cab + '<div class="pmz-rol" style="margin-top:8px"><table class="pmz-grade"><thead><tr><th>Cargo</th>' + itens.map(function (i) { return '<th title="' + esc(i.nome + (i.ca ? ' · CA ' + i.ca : '')) + '" style="white-space:normal;min-width:74px;max-width:110px;line-height:1.2">' + esc(i.nome) + '</th>'; }).join('') + '</tr></thead><tbody>'
        + cargos.map(function (c) {
          var m = _exig[c.codigo] || {};
          return '<tr><td>' + esc(c.nome) + '</td>' + itens.map(function (i) { var v = m[i.id] || ''; return '<td><button type="button" class="rep-cl" data-c="' + v + '" data-cargo="' + esc(c.codigo) + '" data-item="' + i.id + '" title="' + esc(c.nome + ' — ' + i.nome) + '">' + v + '</button></td>'; }).join('') + '</tr>';
        }).join('') + '</tbody></table></div>';
      each(el, '.rep-cl', function (b) {
        b.onclick = function () {
          var prox = { '': 'B', 'B': 'E', 'E': '' }[b.getAttribute('data-c') || ''];
          api(R + '/exigencias/' + encodeURIComponent(b.getAttribute('data-cargo')), { method: 'PUT', body: JSON.stringify({ item_id: b.getAttribute('data-item'), classe: prox }) })
            .then(function () { b.setAttribute('data-c', prox); b.textContent = prox; }).catch(erro);
        };
      });
    }).catch(function (e) { el.innerHTML = '<div class="vazio">' + esc(e.message || e) + '</div>'; });
  }

  /* ══ Parametrizar › Folha impressa ══ */
  function parFolha(el) {
    css();
    api(R + '/folha-config').then(function (f) {
      el.innerHTML = '<div class="pmz-cab"><b>Folha impressa de EPI</b></div><div class="hint">Saem no cabeçalho e no termo da folha que o colaborador assina. Confira a razão social atual da empresa.</div>'
        + '<div style="max-width:520px;margin-top:10px"><label class="f" for="rep-fe">Razão social (campo “Empresa”)</label><input id="rep-fe" maxlength="120" value="' + esc(f.empresa) + '"></div>'
        + '<div style="max-width:300px;margin-top:10px"><label class="f" for="rep-fc">Cidade e UF (linha da data)</label><input id="rep-fc" maxlength="60" value="' + esc(f.cidade) + '"></div>'
        + '<button class="btn pri" id="rep-fs" style="margin-top:12px">Salvar</button>';
      el.querySelector('#rep-fs').onclick = function () {
        api(R + '/folha-config', { method: 'PUT', body: JSON.stringify({ empresa: el.querySelector('#rep-fe').value, cidade: el.querySelector('#rep-fc').value }) }).then(function () { toast('Dados da folha salvos'); }).catch(erro);
      };
    }).catch(function (e) { el.innerHTML = '<div class="vazio">' + esc(e.message || e) + '</div>'; });
  }

  /* ══ Etapa 2 — Painel de EPI (só RH completo) ══ */
  var _pDe = null, _pAte = null;
  function painel(el) {
    css();
    if (!_pAte) { _pAte = hojeISO(); _pDe = _pAte.slice(0, 8) + '01'; }
    el.innerHTML = '<div class="vazio">Carregando…</div>';
    api(R + '/painel?de=' + _pDe + '&ate=' + _pAte).then(function (p) {
      var tab = function (cab, linhas, vazio) { return linhas.length ? '<table class="rep-tab"><thead><tr>' + cab.map(function (c) { return '<th>' + c + '</th>'; }).join('') + '</tr></thead><tbody>' + linhas.join('') + '</tbody></table>' : '<div class="rep-nota">' + vazio + '</div>'; };
      var agora = p.pendencias.filter(function (x) { return x.situacao !== 'vence'; }).length;
      var h = '<div class="painel" style="padding:14px;overflow-x:auto"><div class="rep-cab"><span>'
        + (agora ? '<span class="rep-pend">' + agora + ' item(ns) básico(s) a entregar</span>' : 'Nenhum item básico pendente') + ' · '
        + (p.sem_folha.length ? '<span class="rep-aviso">' + p.sem_folha.length + ' folha(s) sem a assinada anexada</span>' : 'todas as folhas com a assinada anexada')
        + '</span><span style="display:flex;gap:6px"><button class="btn" id="rep-pimp">Imprimir</button><button class="btn" id="rep-pxls">Excel</button></span></div>';
      h += '<div class="rep-sec">Pendências dos itens básicos</div>' + tab(['Colaborador', 'Cargo', 'Item', 'Situação', 'Última entrega', 'Próxima troca'], p.pendencias.map(function (x) {
        return '<tr class="rep-clique" data-col="' + x.colaborador_id + '" title="Abrir a ficha de EPI"><td>' + esc(x.nome) + '</td><td>' + esc(x.cargo_nome) + '</td><td>' + esc(x.item) + '</td><td>' + (x.situacao === 'vence' ? '<span class="rep-aviso">' : '<span class="rep-pend">') + esc(x.situacao_txt) + '</span></td><td>' + (x.ultima ? br(x.ultima) : '—') + '</td><td>' + (x.proxima ? br(x.proxima) : '—') + '</td></tr>';
      }), 'Todos os itens básicos exigidos pelos cargos estão entregues e em dia.');
      h += '<div class="rep-sec">Necessidade de compra</div>' + tab(['Item', 'Unidade', 'A entregar agora', 'Troca nos próximos 30 dias'], p.compra.map(function (x) {
        return '<tr><td>' + esc(x.item) + '</td><td>' + (x.unidade === 'PAR' ? 'par' : 'unidade') + '</td><td>' + x.pendentes + '</td><td>' + x.a_vencer + '</td></tr>';
      }), 'Nada a comprar pelas pendências de hoje.') + '<div class="rep-nota" style="margin-top:4px">É a quantidade que falta entregar. O estoque de EPI ainda não está ligado: confira o que há no almoxarifado antes de comprar.</div>';
      h += '<div class="rep-sec">Folhas sem a assinada anexada</div>' + tab(['Colaborador', 'Folha', 'Entrega', 'Entregue por', 'Itens', 'Há', ''], p.sem_folha.map(function (x) {
        return '<tr class="rep-clique" data-col="' + x.colaborador_id + '" title="Abrir a ficha de EPI"><td>' + esc(x.nome) + '</td><td>' + x.folha + '</td><td>' + br(x.data) + '</td><td>' + esc(x.registrado_nome) + '</td><td>' + x.itens + '</td><td>' + x.dias + ' dia(s)</td><td class="a"><button class="btn peq" data-panx="' + x.entrega_id + '">Anexar folha assinada</button></td></tr>';
      }), 'Todas as entregas estão com a folha assinada anexada.');
      h += '<div class="rep-sec">Entregas do período</div><div style="display:flex;gap:8px;align-items:flex-end;flex-wrap:wrap;margin-bottom:8px"><div style="width:150px"><label class="f" for="rep-pde">De</label><input type="date" id="rep-pde" value="' + p.de + '" max="' + hojeISO() + '"></div><div style="width:150px"><label class="f" for="rep-pate">Até</label><input type="date" id="rep-pate" value="' + p.ate + '" max="' + hojeISO() + '"></div></div>'
        + tab(['Data', 'Colaborador', 'Folha', 'Qtd.', 'CA', 'Equipamento', 'M.E.R', 'Função', 'Devolução', 'Entregue por', 'Assinada'], p.entregas.map(function (x) {
          return '<tr><td>' + br(x.data) + '</td><td>' + esc(x.nome) + '</td><td>' + x.folha + '</td><td style="white-space:nowrap">' + qtd(x.quantidade) + ' ' + unid(x.unidade) + '</td><td>' + esc(x.ca) + '</td><td>' + esc(x.descricao) + '</td><td>' + x.mer + '</td><td>' + esc(x.classe) + '</td><td>' + (x.data_devolucao ? br(x.data_devolucao) : '') + '</td><td>' + esc(x.registrado_nome) + '</td><td>' + (x.assinada ? 'sim' : '<span class="rep-aviso">não</span>') + '</td></tr>';
        }), 'Nenhuma entrega registrada neste período.') + '</div>';
      el.innerHTML = h;
      var muda = function () { var a = el.querySelector('#rep-pde').value, b = el.querySelector('#rep-pate').value; if (!a || !b) return; if (a > b) { toast('A data inicial é depois da final'); return; } _pDe = a; _pAte = b; painel(el); };
      el.querySelector('#rep-pde').onchange = muda; el.querySelector('#rep-pate').onchange = muda;
      // (05/12/2026) pedido da Edvania: o nome não tem cara de link; a linha inteira abre a ficha, como nas outras listas
      each(el, 'tr[data-col]', function (a) { a.onclick = function () { try { tela('col'); abrir(a.getAttribute('data-col'), 'epi'); } catch (e) { } }; });
      each(el, 'button[data-panx]', function (b) { b.onclick = function (ev) { ev.stopPropagation(); anexar(b.getAttribute('data-panx'), function () { painel(el); }); }; });
      el.querySelector('#rep-pimp').onclick = function () {
        var w = window.open('', '_blank'); if (!w) { toast('O navegador bloqueou a janela de impressão. Libere pop-ups para este site.'); return; }
        var c = el.querySelector('.painel').cloneNode(true);
        each(c, 'button, input, label.f', function (x) { x.remove(); }); each(c, 'tr[title]', function (r) { r.removeAttribute('title'); });
        w.document.open(); w.document.write('<!DOCTYPE html><html lang="pt-BR"><head><meta charset="UTF-8"><title>Painel de EPI · ' + br(p.hoje) + '</title><style>@page{size:A4 landscape;margin:10mm}*{font-family:Arial,Helvetica,sans-serif}body{font-size:10.5px;color:#111}h1{font-size:14px;color:#001F4D;margin:0 0 6px}' + CSS + '.rep-tab th{background:#001F4D;color:#fff}</style></head><body><h1>GARRA TERRAPLENAGEM — Painel de EPI · ' + br(p.hoje) + ' · entregas de ' + br(p.de) + ' a ' + br(p.ate) + '</h1>' + c.innerHTML + '</body></html>'); w.document.close();
        setTimeout(function () { try { w.focus(); w.print(); } catch (e) { } }, 400);
      };
      el.querySelector('#rep-pxls').onclick = function () {
        fetch(R + '/painel.xlsx?de=' + _pDe + '&ate=' + _pAte, { headers: { 'Authorization': 'Bearer ' + tok() } }).then(function (r) { if (!r.ok) throw new Error('Erro ' + r.status); return r.blob(); })
          .then(function (b) { var a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = 'garra-epi-' + hojeISO() + '.xlsx'; a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 5000); }).catch(erro);
      };
    }).catch(function (e) { el.innerHTML = '<div class="vazio">' + esc(e.message || e) + '</div>'; });
  }

  window.RhEpi = { aba: aba, entregador: entregador, parItens: parItens, parExig: parExig, parFolha: parFolha, painel: painel };
})();
