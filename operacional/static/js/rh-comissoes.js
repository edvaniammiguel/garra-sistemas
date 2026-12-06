/* (02/12/2026) RH › COMISSÕES — entrega 1: aba "Remuneração" da ficha e conferência do mês por operador.
 * Arquivo próprio, carregado só pela página do RH (rh/static/rh.html). Usa as funções dela: api, esc, br, moeda, toast, modal.
 * Estilos com prefixo "rcm-" (nenhum outro arquivo usa; a bateria confere).
 * As regras do cálculo são do servidor (admin/api/routers/comissoes.py): a tela só mostra e envia o que a gestão digita.
 *   RhComissoes.abrir()                          → tela Comissões (lista dos operadores do mês)
 *   RhComissoes.abaRemuneracao(colaboradorId, el) → aba da ficha
 *
 * (05/12/2026) Colunas da conferência em três blocos, decisão da Edvania:
 *   identificação (Dia, Equip., Cliente, OS) · conferência em cinza (Medição, Trab., Cobr.) · o que paga
 *   (METROS, HORAS DE COMISSÃO, VALOR DO DIA — nesta ordem, metros antes de horas).
 *   O RECIBO (entrega 3, ainda não programada) deve seguir a MESMA ordem desta tela, no corpo e no rodapé.
 */
(function () {
  'use strict';
  var R = '/rh/api/comissoes';
  var CSS = ''
    + '.rcm-barra{display:flex;gap:10px;align-items:flex-end;flex-wrap:wrap;margin-bottom:12px}'
    + '.rcm-tab{width:100%;border-collapse:collapse;font-size:12px}'
    + '.rcm-tab th{text-align:left;font-size:10px;text-transform:uppercase;letter-spacing:.04em;color:#64748B;padding:6px;border-bottom:1px solid #D9E1EC;background:#F8FAFD;white-space:nowrap}'
    + '.rcm-tab td{padding:5px 6px;border-bottom:1px solid #EEF2F7;vertical-align:middle}'
    + '.rcm-tab .n{text-align:right;white-space:nowrap}'
    + '.rcm-tab tr.rcm-folga td{background:#F8FAFC;color:#64748B}'
    + '.rcm-tab tr.rcm-dia1 td{border-top:1px solid #D9E1EC}'
    + '.rcm-tab tr.rcm-clique{cursor:pointer}'
    + '.rcm-tab tr.rcm-clique:hover td{background:#F8FAFD}'
    + '.rcm-in{width:78px;text-align:right;padding:4px 6px}'
    + '.rcm-riscado{text-decoration:line-through;color:#94A3B8}'
    + '.rcm-pend{color:#B91C1C;font-weight:600}'
    + '.rcm-nota{font-size:11px;color:#64748B}'
    + '.rcm-bloco{border:1px solid #D9E1EC;border-radius:8px;background:#fff;padding:10px 12px;margin-bottom:12px}'
    + '.rcm-bloco b.t{color:#1A2A5E}'
    + '.rcm-tot td{font-weight:700;border-top:2px solid #D9E1EC;background:#F8FAFD}'
    + '.rcm-tab .rcm-sep{border-left:2px solid #D9E1EC}';
  function css() { if (document.getElementById('rcm-css')) return; var s = document.createElement('style'); s.id = 'rcm-css'; s.textContent = CSS; document.head.appendChild(s); }

  var _mes = null, _lista = null, _conf = null;
  var nBR = function (v, casas) { return v == null ? '' : Number(v).toLocaleString('pt-BR', { minimumFractionDigits: casas == null ? 2 : casas, maximumFractionDigits: 2 }); };
  var horas = function (v) { return nBR(v, 1); };
  // (05/12/2026) metros com "m" e sem ",00": "49,00" ao lado do Valor do dia era lido como reais
  var metros = function (v) { return nBR(v, 0) + ' m'; };
  var mesAtual = function () { var d = new Date(); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0'); };
  var mesBR = function (m) { return m.slice(5, 7) + '/' + m.slice(0, 4); };
  var MED = { horimetro: 'Hora', diaria: 'Diária', viagem: 'Viagem', metros: 'Metros', km: 'Km' };
  var ORIGEM = { trabalhadas: 'horas trabalhadas', diaria: 'horas da diária', digitado: 'digitado', metros: 'paga por metro', viagem: 'viagem', apoio: 'apoio',
                 valor_dia: 'não pago: tem valor do dia', nao_comissiona: 'não comissiona por hora' };
  function corpo() { return document.getElementById('com-corpo'); }
  function erro(e) { toast('❌ ' + (e.message || e)); }

  /* ══ Tela Comissões: operadores do mês ══ */
  function abrir() {
    css();
    if (!_mes) _mes = mesAtual();
    _conf = null;
    corpo().innerHTML = '<div class="rcm-barra">'
      + '<div style="width:170px"><label class="f" for="rcm-mes">Mês</label><input type="month" id="rcm-mes" value="' + _mes + '"></div></div>'
      + '<div class="painel" style="overflow:auto"><div id="rcm-lista"><div class="vazio">Carregando…</div></div></div>'
      + '<div class="hint" style="margin-top:6px">Aparece quem tem remuneração cadastrada ou registro próprio de OS no mês. Clique numa linha para conferir os dias. Esta etapa ainda não fecha o mês nem gera recibo.</div>';
    document.getElementById('rcm-mes').onchange = function () { if (this.value) { _mes = this.value; carregarLista(); } };
    carregarLista();
  }
  function carregarLista() {
    var el = document.getElementById('rcm-lista');
    api(R + '/operadores?mes=' + _mes).then(function (d) {
      _lista = d.operadores;
      if (!_lista.length) { el.innerHTML = '<div class="vazio">Nenhum operador com remuneração cadastrada ou registro em ' + mesBR(_mes) + '.<br>A remuneração é cadastrada na ficha do colaborador, aba Remuneração.</div>'; return; }
      var t = { h: 0, m: 0, vd: 0, tot: 0 };
      el.innerHTML = '<table class="rcm-tab"><thead><tr><th>Operador</th><th class="n">Registros</th><th class="n">Metros</th><th class="n">Horas</th><th class="n">Valores do dia</th><th class="n">Total da comissão</th><th>Situação</th></tr></thead><tbody>'
        + _lista.map(function (o) {
          var x = o.totais; t.h += x.horas; t.m += x.metros; t.vd += x.valor_dias; t.tot += x.total;
          var sit = !o.tem_remuneracao ? '<span class="rcm-pend">sem remuneração cadastrada</span>'
            : o.pendencias ? '<span class="rcm-pend">' + o.pendencias + (o.pendencias > 1 ? ' pendências' : ' pendência') + '</span>' : 'sem pendência';
          return '<tr class="rcm-clique" data-id="' + esc(o.colaborador_id) + '"><td><b>' + esc(o.nome) + '</b></td><td class="n">' + o.registros + '</td><td class="n">' + (x.metros ? metros(x.metros) : '') + '</td><td class="n">' + horas(x.horas)
            + '</td><td class="n">' + (x.valor_dias ? moeda(x.valor_dias) : '') + '</td><td class="n">' + moeda(x.total) + '</td><td>' + sit + '</td></tr>';
        }).join('')
        + '<tr class="rcm-tot"><td>Total</td><td></td><td class="n">' + metros(t.m) + '</td><td class="n">' + horas(t.h) + '</td><td class="n">' + moeda(t.vd) + '</td><td class="n">' + moeda(t.tot) + '</td><td></td></tr></tbody></table>';
      Array.prototype.forEach.call(el.querySelectorAll('tr[data-id]'), function (tr) { tr.onclick = function () { conferir(tr.getAttribute('data-id')); }; });
    }).catch(function (e) { el.innerHTML = '<div class="vazio erro">' + esc(e.message) + '</div>'; });
  }

  /* ══ Conferência de um operador ══ */
  function conferir(cid, manterRolagem) {
    var y = manterRolagem ? window.scrollY : 0;
    api(R + '/conferencia?colaborador_id=' + encodeURIComponent(cid) + '&mes=' + _mes).then(function (d) {
      _conf = d; pintarConferencia(); window.scrollTo(0, y);
    }).catch(erro);
  }
  function pintarConferencia() {
    var d = _conf, rem = d.remuneracao, t = d.totais;
    var cab = '<div class="rcm-barra"><button class="btn" id="rcm-voltar">← Operadores</button>'
      + '<div><div style="font-weight:700;font-size:15px;color:#1A2A5E">' + esc(d.colaborador.nome) + '</div><div class="rcm-nota">Conferência de ' + mesBR(d.mes) + ' · '
      + (rem ? 'hora ' + moeda(rem.valor_hora) + ' · metro ' + moeda(rem.valor_metro) + ' · vale desde ' + br(rem.vigencia_de) + (rem.comissiona_hora ? '' : ' · não comissiona por hora')
             : '<span class="rcm-pend">sem remuneração cadastrada para este mês (ficha do colaborador › Remuneração)</span>')
      + '</div></div></div>';
    var pend = '<div class="rcm-bloco"><b class="t">Pendências</b> <span class="rcm-nota">— precisam ser resolvidas antes de fechar o mês</span>'
      + (d.pendencias.length ? '<div style="margin-top:6px">' + d.pendencias.map(function (p) { return '<div class="rcm-pend">' + br(p.data) + (p.os_numero ? ' · OS ' + esc(p.os_numero) : '') + ' — ' + esc(p.texto) + '</div>'; }).join('') + '</div>'
        : '<div class="rcm-nota" style="margin-top:4px">Nenhuma.</div>')
      + (d.avisos.length ? '<details style="margin-top:8px"><summary class="rcm-nota" style="cursor:pointer">' + d.avisos.length + (d.avisos.length > 1 ? ' avisos' : ' aviso') + ' para olhar (não impedem fechar)</summary><div style="margin-top:4px">'
        + d.avisos.map(function (a) { return '<div class="rcm-nota">' + br(a.data) + ' — ' + esc(a.texto) + '</div>'; }).join('') + '</div></details>' : '')
      + '</div>';
    var linhas = d.dias.map(function (dia) {
      var folga = dia.fim_de_semana || dia.feriado, n = Math.max(1, dia.registros.length);
      var rotDia = dia.semana + (dia.feriado ? ' · feriado' : '');
      var vd = '<td class="n" rowspan="' + n + '"><input class="rcm-in" inputmode="decimal" aria-label="Valor do dia ' + br(dia.data) + '" data-vd="' + dia.data + '" value="' + (dia.valor_dia != null ? nBR(dia.valor_dia) : '') + '"></td>';
      var ini = '<td rowspan="' + n + '" style="white-space:nowrap"><b>' + dia.data.slice(8, 10) + '</b> <span class="rcm-nota"' + (dia.feriado ? ' title="' + esc(dia.feriado) + '"' : '') + '>' + rotDia + '</span></td>';
      if (!dia.registros.length)
        return '<tr class="rcm-dia1' + (folga ? ' rcm-folga' : '') + '">' + ini + '<td colspan="8" class="rcm-nota">' + (dia.feriado ? esc(dia.feriado) : dia.fim_de_semana ? '' : 'sem registro') + '</td>' + vd + '<td></td></tr>';
      return dia.registros.map(function (r, i) {
        var q = r.tipo === 'diaria' ? nBR(r.diarias || 1, 0) + ' diária' + ((r.diarias || 1) > 1 ? 's' : '') : r.tipo === 'viagem' ? nBR(r.viagens, 0) + ' viag.' : '';
        var travado = r.origem === 'valor_dia' || r.origem === 'nao_comissiona';
        var soMetro = r.origem === 'metros' && r.horas_manual == null;   // paga por metro: não há horas a digitar (a caixa só fica se já houver hora digitada, para poder apagar)
        var campo = travado
          ? '<span class="rcm-riscado">' + horas(r.horas_sugeridas) + '</span>'
          : soMetro ? '<span class="rcm-nota">—</span>'
          : '<input class="rcm-in" inputmode="decimal" aria-label="Horas de comissão" data-reg="' + r.id + '" value="' + (r.horas_manual != null ? horas(r.horas_manual) : '') + '" placeholder="' + horas(r.horas_sugeridas) + '">';
        var sit = r.pendencia ? '<span class="rcm-pend">' + (r.pendencia === 'valor_dia' ? 'informar o valor do dia' : 'informar as horas') + '</span>' : '<span class="rcm-nota">' + (ORIGEM[r.origem] || '') + '</span>';
        return '<tr class="' + (i === 0 ? 'rcm-dia1' : '') + (folga ? ' rcm-folga' : '') + '">' + (i === 0 ? ini : '')
          + '<td>' + esc(r.equipamento) + '</td><td>' + esc(r.cliente) + '</td><td>' + esc(r.os_numero) + '</td><td>' + (MED[r.tipo] || esc(r.tipo)) + (q ? ' <span class="rcm-nota">' + q + '</span>' : '') + '</td>'
          + '<td class="n rcm-nota">' + (r.horas_trabalhadas ? horas(r.horas_trabalhadas) : '') + '</td><td class="n rcm-nota">' + (r.horas_cobradas ? horas(r.horas_cobradas) : '') + '</td>'
          + '<td class="n rcm-sep">' + (r.metros ? metros(r.metros) : '') + '</td><td class="n">' + campo + '</td>' + (i === 0 ? vd : '') + '<td>' + sit + '</td></tr>';
      }).join('');
    }).join('');
    var vh = rem ? rem.valor_hora : 0, vm = rem ? rem.valor_metro : 0;
    var rod = '<table class="rcm-tab" style="max-width:520px;margin-top:12px"><tbody>'
      + '<tr><td>Total em metros</td><td class="n">' + metros(t.metros) + ' × ' + moeda(vm) + '</td><td class="n">' + moeda(t.valor_metros) + '</td></tr>'
      + '<tr><td>Total em horas</td><td class="n">' + horas(t.horas) + ' h × ' + moeda(vh) + '</td><td class="n">' + moeda(t.valor_horas) + '</td></tr>'
      + '<tr><td>Valores do dia</td><td></td><td class="n">' + moeda(t.valor_dias) + '</td></tr>'
      + '<tr class="rcm-tot"><td>Total da comissão</td><td></td><td class="n" id="rcm-total">' + moeda(t.total) + '</td></tr></tbody></table>';
    corpo().innerHTML = cab + pend
      + '<div class="painel" style="overflow:auto"><table class="rcm-tab"><thead><tr><th>Dia</th><th>Equip.</th><th>Cliente</th><th>OS</th><th>Medição</th><th class="n">Trab.</th><th class="n">Cobr.</th><th class="n rcm-sep">Metros</th><th class="n">Horas de comissão</th><th class="n">Valor do dia (R$)</th><th>Situação</th></tr></thead><tbody>'
      + linhas + '<tr class="rcm-tot"><td colspan="7">Total do mês</td><td class="n rcm-sep">' + metros(t.metros) + '</td><td class="n">' + horas(t.horas) + ' h</td><td class="n">' + (t.valor_dias ? moeda(t.valor_dias) : '') + '</td><td></td></tr></tbody></table></div>' + rod
      + '<div class="hint" style="margin-top:8px">Horas de comissão: o número em cinza é o que o sistema sugere; digite só para mudar e apague para voltar à sugestão. Valor do dia (plantão, diária diferenciada): com ele, as horas daquele dia aparecem riscadas e não são pagas. “Trab.” e “Cobr.” (em cinza) são só para conferência; o que paga são as três colunas seguintes.</div>';
    document.getElementById('rcm-voltar').onclick = abrir;
    Array.prototype.forEach.call(corpo().querySelectorAll('input[data-reg]'), function (inp) {
      inp.onchange = function () {
        api(R + '/registro/' + inp.getAttribute('data-reg'), { method: 'PUT', body: JSON.stringify({ horas: inp.value }) })
          .then(function () { conferir(d.colaborador.id, true); }).catch(function (e) { erro(e); conferir(d.colaborador.id, true); });
      };
    });
    Array.prototype.forEach.call(corpo().querySelectorAll('input[data-vd]'), function (inp) {
      inp.onchange = function () {
        api(R + '/dia', { method: 'PUT', body: JSON.stringify({ colaborador_id: d.colaborador.id, data: inp.getAttribute('data-vd'), valor: inp.value }) })
          .then(function () { conferir(d.colaborador.id, true); }).catch(function (e) { erro(e); conferir(d.colaborador.id, true); });
      };
    });
  }

  /* ══ Feriados — (05/12/2026) painel de RH › Parametrizar › Comissões › Feriados (antes era uma janela na aba Comissões) ══ */
  var _ferAno = null;
  function feriadosPainel(el) {
    css();
    if (!_ferAno) _ferAno = new Date().getFullYear();
    var ano = _ferAno, anos = [ano - 1, ano, ano + 1];
    api(R + '/feriados?ano=' + ano).then(function (fs) {
      el.innerHTML = '<div class="pmz-cab"><b>Feriados da comissão</b><span style="width:110px"><select id="rcm-fano" aria-label="Ano">' + anos.map(function (a) { return '<option' + (a === ano ? ' selected' : '') + '>' + a + '</option>'; }).join('') + '</select></span></div>'
        + '<div class="hint">Os nacionais de data fixa já vêm prontos. Cadastre os móveis (Sexta-feira Santa, Corpus Christi) e os da cidade. Em feriado, a diária não recebe horas sugeridas: pede o valor do dia.</div>'
        + '<table class="rcm-tab" style="margin-top:8px;max-width:640px"><tbody>' + fs.map(function (f) {
          return '<tr><td style="white-space:nowrap;width:110px">' + br(f.data) + '</td><td>' + esc(f.descricao) + '</td><td class="n">' + (f.fixo ? '<span class="rcm-nota">nacional</span>' : '<button class="btn peq del" data-ferx="' + f.data + '" title="excluir">✕</button>') + '</td></tr>';
        }).join('') + '</tbody></table>'
        + '<div style="display:flex;gap:8px;align-items:flex-end;margin-top:12px;max-width:640px;flex-wrap:wrap"><div style="width:160px"><label class="f" for="rcm-fd">Data</label><input type="date" id="rcm-fd" min="' + ano + '-01-01" max="' + ano + '-12-31"></div>'
        + '<div style="flex:1;min-width:180px"><label class="f" for="rcm-fn">Nome do feriado</label><input id="rcm-fn" maxlength="80"></div><button class="btn pri" id="rcm-fadd">Adicionar</button></div>';
      document.getElementById('rcm-fano').onchange = function () { _ferAno = parseInt(this.value, 10); feriadosPainel(el); };
      document.getElementById('rcm-fadd').onclick = function () {
        api(R + '/feriados', { method: 'POST', body: JSON.stringify({ data: document.getElementById('rcm-fd').value, descricao: document.getElementById('rcm-fn').value }) })
          .then(function () { toast('Feriado adicionado'); feriadosPainel(el); }).catch(erro);
      };
      Array.prototype.forEach.call(el.querySelectorAll('button[data-ferx]'), function (b) {
        b.onclick = function () { if (!confirm('Excluir este feriado?')) return; api(R + '/feriados/' + b.getAttribute('data-ferx'), { method: 'DELETE' }).then(function () { feriadosPainel(el); }).catch(erro); };
      });
    }).catch(function (e) { el.innerHTML = '<div class="vazio">' + esc(e.message || e) + '</div>'; });
  }

  /* ══ Aba Remuneração (ficha do colaborador) ══ */
  function abaRemuneracao(cid, el) {
    css();
    el.innerHTML = '<div class="muted">Carregando…</div>';
    api(R + '/remuneracao/' + cid).then(function (rs) {
      var hoje = new Date(), d1 = hoje.getFullYear() + '-' + String(hoje.getMonth() + 1).padStart(2, '0') + '-01';
      el.innerHTML = '<div class="grid g3" style="max-width:640px">'
        + '<div><label class="f" for="rcm-rv">Vale a partir de</label><input type="date" id="rcm-rv" value="' + d1 + '"></div>'
        + '<div><label class="f" for="rcm-rh">Valor da hora (R$)</label><input id="rcm-rh" inputmode="decimal" placeholder="0,00"></div>'
        + '<div><label class="f" for="rcm-rm">Valor do metro (R$)</label><input id="rcm-rm" inputmode="decimal" placeholder="0,00"></div></div>'
        + '<label style="display:flex;gap:6px;align-items:center;font-size:12px;margin-top:10px;cursor:pointer"><input type="checkbox" id="rcm-rc" style="width:auto" checked> Comissiona por hora</label>'
        + '<div class="hint">Desmarque para quem recebe só por metro ou por valor do dia. Para reajustar, grave com a nova data: a linha anterior continua valendo para os meses passados.</div>'
        + '<div style="margin-top:10px"><button class="btn pri" id="rcm-rs">Salvar</button></div>'
        + '<div class="faixa">Remuneração cadastrada</div>'
        + (rs.length ? '<table class="rcm-tab" style="max-width:640px"><thead><tr><th>Vale a partir de</th><th class="n">Hora</th><th class="n">Metro</th><th>Por hora</th><th></th></tr></thead><tbody>'
          + rs.map(function (r) { return '<tr><td>' + br(r.vigencia_de) + '</td><td class="n">' + moeda(r.valor_hora) + '</td><td class="n">' + moeda(r.valor_metro) + '</td><td>' + (r.comissiona_hora ? 'sim' : 'não') + '</td><td class="n"><button class="btn peq del" data-rx="' + r.id + '">Excluir</button></td></tr>'; }).join('')
          + '</tbody></table>' : '<div class="muted">Nenhuma. Sem remuneração, o operador aparece na conferência com o total zerado.</div>')
        + '<div class="hint" style="margin-top:8px">Só quem tem a permissão “RH — Fechamento mensal” vê esta aba. Estes valores não aparecem no aplicativo do operador.</div>';
      document.getElementById('rcm-rs').onclick = function () {
        api(R + '/remuneracao/' + cid, { method: 'POST', body: JSON.stringify({ vigencia_de: document.getElementById('rcm-rv').value, valor_hora: document.getElementById('rcm-rh').value,
          valor_metro: document.getElementById('rcm-rm').value, comissiona_hora: document.getElementById('rcm-rc').checked }) })
          .then(function () { toast('Remuneração salva'); abaRemuneracao(cid, el); }).catch(erro);
      };
      Array.prototype.forEach.call(el.querySelectorAll('button[data-rx]'), function (b) {
        b.onclick = function () { if (!confirm('Excluir esta linha de remuneração?')) return; api(R + '/remuneracao-item/' + b.getAttribute('data-rx'), { method: 'DELETE' }).then(function () { abaRemuneracao(cid, el); }).catch(erro); };
      });
    }).catch(function (e) { el.innerHTML = '<div class="erro">' + esc(e.message) + '</div>'; });
  }

  window.RhComissoes = { abrir: abrir, abaRemuneracao: abaRemuneracao, feriadosPainel: feriadosPainel };
})();
