/* (02/12/2026) RH › DESLIGAR DA EMPRESA — um passo só: situação Desligado + data, login desativado, sessão cortada,
 * aparelhos e biometria revogados, e a lista do que ficou em aberto no nome da pessoa.
 * Arquivo próprio, carregado só pela página do RH (rh/static/rh.html). Usa as funções dela: api, esc, toast, modal,
 * abrir (reabre a ficha) e carregarLista. Estilos com prefixo "rdl-". A regra é do servidor (routers/rh_desligamento.py).
 *   RhDesligar.janela(colaboradorId)
 */
(function () {
  'use strict';
  function css() {
    if (document.getElementById('rdl-css')) return;
    var s = document.createElement('style'); s.id = 'rdl-css';
    s.textContent = '.rdl-lista{margin:6px 0 0 18px;padding:0;font-size:12px;line-height:1.6}'
      + '.rdl-tit{font-weight:700;color:#1A2A5E;font-size:12px;margin-top:12px}'
      + '.rdl-nota{font-size:12px;color:#64748B}';
    document.head.appendChild(s);
  }
  function hoje() { var d = new Date(); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function emAberto(a) {
    var h = '';
    if (a.os.length) h += '<div class="rdl-tit">OS em aberto no nome dela (passe para outro operador pelo Despacho)</div><ul class="rdl-lista">' + a.os.map(function (o) { return '<li>OS ' + esc(o.numero) + (o.obra ? ' · ' + esc(o.obra) : '') + '</li>'; }).join('') + '</ul>';
    if (a.ot.length) h += '<div class="rdl-tit">OT de manutenção em aberto sob responsabilidade dela</div><ul class="rdl-lista">' + a.ot.map(function (o) { return '<li>' + esc(o.numero) + (o.equipamento ? ' · ' + esc(o.equipamento) : '') + (o.descricao ? ' · ' + esc(o.descricao) : '') + '</li>'; }).join('') + '</ul>';
    if (a.aparelhos.length) h += '<div class="rdl-tit">Aparelhos cadastrados (serão revogados)</div><ul class="rdl-lista">' + a.aparelhos.map(function (p) { return '<li>' + esc(p.apelido) + (p.da_empresa ? ' · da empresa: recolher' : '') + '</li>'; }).join('') + '</ul>';
    return h;
  }
  function janela(cid) {
    css();
    api('/rh/api/colaboradores/' + cid + '/desligamento').then(function (d) {
      var ab = emAberto(d.em_aberto);
      modal('Desligar da empresa — ' + d.nome,
        '<div style="max-width:300px"><label class="f" for="rdl-data">Data do desligamento</label><input type="date" id="rdl-data" value="' + hoje() + '" max="' + hoje() + '"></div>'
        + '<div class="rdl-tit">Ao confirmar</div><ul class="rdl-lista">'
        + '<li>a situação passa para Desligado, com esta data;</li>'
        + (d.tem_login ? '<li>o login é desativado e a sessão aberta no celular ou no computador é encerrada na hora;</li><li>aparelhos, biometria e avisos no celular são revogados;</li>'
                       : '<li>esta ficha não tem login ligado: não há acesso a encerrar;</li>')
        + '<li>nada é apagado: OS, checklists e treinamentos continuam no histórico.</li></ul>'
        + (ab || '<div class="rdl-nota" style="margin-top:10px">Nenhuma OS ou OT em aberto no nome dela.</div>')
        // (05/12/2026) EPI e uniforme que estão com a pessoa: recolher e registrar a devolução (M.E.R 3) na aba "EPI e uniforme"
        + ((d.epi || []).length ? '<div class="rdl-tit">EPI e uniforme a devolver (registre a devolução na aba “EPI e uniforme”)</div><ul class="rdl-lista">' + d.epi.map(function (i) { return '<li>' + esc(i.descricao) + ' · ' + String(i.quantidade).replace('.', ',') + (i.unidade === 'PAR' ? ' par' : ' unid.') + ' · entregue em ' + i.data.split('-').reverse().join('/') + '</li>'; }).join('') + '</ul>' : ''),
        'Desligar', function () {
          return api('/rh/api/colaboradores/' + cid + '/desligar', { method: 'POST', body: JSON.stringify({ data: document.getElementById('rdl-data').value }) })
            .then(function (r) {
              toast(r.acesso_encerrado ? 'Colaborador desligado e acesso encerrado' : 'Colaborador desligado');
              try { carregarLista(); } catch (e) {}
              abrir(cid);
            }).catch(function (e) { toast('❌ ' + (e.message || e)); return false; });
        });
    }).catch(function (e) { toast('❌ ' + (e.message || e)); });
  }
  window.RhDesligar = { janela: janela };
})();
