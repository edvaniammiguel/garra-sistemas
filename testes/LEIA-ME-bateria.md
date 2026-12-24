# Bateria de fluxos — Garra Sistemas (v2, 21/11/2026)

Testes automáticos dos fluxos principais, em linguagem de negócio. Regra do projeto: **nenhuma entrega sem rodar a bateria**.

## Como rodar (quem roda é o chat que está entregando, no laboratório)
```
python3 testes/rodar_bateria.py            # tudo
python3 testes/rodar_bateria.py OT RH      # só alguns módulos
```
Precisa do servidor de teste no ar e do banco de teste. Padrões = laboratório do chat; para outro laboratório, definir:
`BAT_URL` (servidor), `BAT_DSN` (banco), `BAT_JWT` (segredo do JWT do laboratório), `BAT_ADMIN`, `BAT_OP1`, `BAT_OP2`, `BAT_MEC` (logins de teste: um administrador, dois operadores, um mecânico/gestor de manutenção).

**Nunca roda em produção:** a bateria grava e apaga dados e se recusa a rodar se o endereço ou o banco parecer de produção.

## O que cada arquivo cobre (um arquivo por assunto)
| Arquivo | Fluxo |
|---|---|
| `bat_estatica.py` | estrutura do código, sem servidor: Python compila; rota ou função declarada duas vezes; sintaxe do JavaScript das telas; botão que chama função inexistente |
| `bat_fumaca.py` | abre todas as rotas de consulta do sistema como administração e acusa qualquer erro interno; avisa quais módulos o laboratório não comporta |
| `bat_acesso.py` | sem login, token falso ou vencido são recusados; operador não abre o RH; varredura de todas as rotas sem login |
| `bat_os.py` | só quem lançou altera/exclui o registro; operador só vê os próprios; OS só é excluída por quem criou, vazia |
| `bat_ot.py` | pedido → OT; antes de emitir não registra nem encerra; emitir, registrar, sinalizar; motivos obrigatórios; encerrar; reabrir |
| `bat_materiais.py` | cadastro e busca; entrada que não fecha é recusada; custo médio com rateio; saída; transferência; estorno |
| `bat_abastecimento.py` | nota move o contador; cupom repetido; leitura fora da sequência; litros dos itens fecham com a nota Hora digitada (18/12/2026): é horário de Brasília — grava com fuso (05:36 digitado = 08:36 UTC), a nota das 22:30 fica no dia digitado no filtro por período e a nota repetida continua barrada. |
| `bat_compras.py` | OC: rascunho → solicitar → aprovar → enviar → receber. (11/12/2026) Uma porta só para o estoque: receber a OC e a conferência antiga não sobem saldo; a nota lançada com a OC sobe uma vez, é comparada com o pedido (a menos, a mais, fora da OC, preço diferente), baixa a pendência e marca a OC como recebida; nota repetida pede confirmação; OC da Manutenção só é recebida por quem é da Manutenção. Cotação com dois fornecedores (16/12/2026) Receber agrupado por OC: item desmarcado ("ainda não chegou") fica aguardando na mesma OC e não conta como divergência; sem a marcação, o que faltou na nota continua "não veio"; a tela mostra uma linha por OC e o contador do menu conta OCs. |
| `bat_rh.py` | colaborador fictício no controle de férias; limites de férias e abono; vencimento de NR pelo catálogo; só o RH acessa |
| `bat_base.py` | base comum: conexão, tokens, verificações, trava contra produção |
| `bat_tela_filtro_ot.py` | TELA (abre o sistema num navegador, precisa do Playwright; sem ele é pulado): o filtro "Estado OT" e "Tipos Trabalho" da janela de OTs do equipamento guarda a última escolha pelas duas entradas do menu, ao recarregar e depois de "Limpar Filtro" (30/11/2026) |
| `bat_mural_perguntas.py` | Mural › pergunta Sim/Não e quiz (01/12/2026): só quem publica cria; prazo vencido recusado; qualquer pessoa logada do público responde e troca até o prazo; uma resposta por pessoa; fora do público não vê nem responde; relatório (Sim, Não, sem resposta, total de pessoas); lançamento pela gestão com e sem login; quantidade; quiz (resposta certa escondida até responder, vale a primeira, retorno de acerto, percentual); assunto segurança/empresa no relatório mensal; depois do prazo o servidor recusa |
| `bat_afastamento.py` | Acesso › Período especial (02/12/2026): "Afastado" fecha o trabalho no período em qualquer aparelho, mesmo com as chaves desligadas, e mantém Mural e Histórico; mensagem no tom de descanso com a data; o mesmo período como "Liberar fora do expediente" não bloqueia; vence sozinho; período futuro não bloqueia; Master não pode ser afastado; pergunta do Mural não vira popup para quem está afastado |
| `bat_comissoes.py` | RH › Comissões, entrega 1 (02/12/2026): permissão "RH — Fechamento mensal" (03/12/2026: Master já vem liberado e pode ser bloqueado por pessoa; os demais só marcados; perfil nunca recebe); remuneração com data de início; cada tipo de registro vira horas, metros ou pendência; valor do dia zera as horas do dia; horas digitadas vencem a sugestão; Logs sem valores. Dados fictícios em 03/2031 |
| `bat_desligamento.py` | RH › Desligar da empresa (02/12/2026): situação e data, login desativado, aparelho revogado e sessão aberta cortada na hora em qualquer rota; marcar Desligado na edição da ficha faz o mesmo; travas (sem RH — Completo não desliga, só Master desliga Master, ninguém desliga a si mesmo). Usuário fictício `batdeslig`. Leva ~30 s (espera a releitura da lista de desativados) |
| `bat_tela_rolagem.py` | TELA, modo celular (04/12/2026): a barra de módulos indica o que não coube (borda esmaecida + linha de posição), janela longa ganha linha lateral que anda com a rolagem, o indicador não fica em laço, "Minha conta" não tem botão nem texto de ajuste (o "Subir / Descer" de 03/12 não pode voltar), e no computador nada é ligado. Precisa do Playwright |
| `bat_epi.py` | RH › EPI e uniforme (05/12/2026): permissão por pessoa "RH — Entregar EPI" (entrega sem parametrizar e sem abrir as fichas), itens (EPI exige CA), exigência por cargo B/E e situação, entrega em folhas numeradas, devolução (M.E.R 3) e "só quem registrou exclui". Etapa 2: Painel de EPI (pendências, necessidade de compra, folhas sem assinatura, Excel), folha assinada anexada (trava a exclusão) e o que devolver no desligamento. Dados fictícios "BAT EPI …". |
| `bat_indicadores_pesquisa.py` | Indicadores › campo "Pesquisar" (09/12/2026): acha por código, nome ou marca em qualquer coluna, sem diferenciar maiúscula nem acento; várias palavras em qualquer ordem; Excel e PDF saem só com as linhas achadas. Dados fictícios "BAT-PQ-…" |
| `bat_preventivas_relatorio.py` | Indicadores › Preventivas (14/12/2026): FMP com OT programada atrasada aparece como Vencida (por data ou por leitura), a que vence em poucos dias como A vencer, a em dia como Programada; OT preventiva sem FMP também entra; "Preventivas vencidas e a vencer" não sai mais vazio. Dados fictícios "BAT-PV-…" |
| `bat_ot_impressao.py` | Manutenção › Imprimir OT (16/12/2026): a ficha traz todas as partes da OT (tarefas, peças, mão de obra, serviços, OCs, pedido); várias OTs na ordem pedida; OT inexistente é contada sem derrubar as outras; limite de 150 por vez; sem o módulo Manutenção é recusado; a tela abre o diálogo em vez de imprimir a lista e a ficha de execução não monta coluna de valor. Dados fictícios "BAT-OTIMP …" (18/12/2026) As janelas abertas da OT, do objeto e do item têm o botão Imprimir, preso ao registro aberto e sem os tipos de lista; o Emitir deixou de usar o desenho da impressora. Estático (18/12/2026): o Novo Objeto parte da pasta marcada na árvore e tira o tipo dos objetos já cadastrados nela. Estático (23/12/2026): o componente `garra-enter.js` (Enter pula para o próximo campo) existe, está incluído uma vez em Manutenção, Admin, Compras e RH, e a janela Inserir peça puxa a data da nota já lançada na OT. |
| `bat_peca_impressao.py` | Manutenção › Imprimir Materiais (16/12/2026): a ficha do item traz códigos, características, observações e endereço por local; vários itens na ordem pedida (inclusive código com barra); item inexistente é contado; limite de 2.000; sem o módulo Manutenção é recusado; Objetos, OTs e Materiais abrem o mesmo diálogo de impressão. Dados fictícios "BAT.IMP.…" |
| `bat_montagem_partida.py` | Manutenção › Subsistemas (18/12/2026): Pai gravado pela ficha cria o registro de montagem e o rodado conta; vínculo antigo sem registro ganha o registro ao abrir a janela, sem duplicar; equipamento sem leitura (vazia ou zero) na montagem deixa o pneu aguardando e a partida vira a primeira leitura que chegar, sem herdar o hodômetro; pneu de prancha parte de zero e roda o que a prancha soma do cavalo. Cadastro do cavalo vazio com leitura conhecida antes (a da OT): prancha e pneu contam o trecho entre as duas leituras; leitura anterior de outra grandeza não serve de base. Equipamentos fictícios "BAT-MP-…" Estepe (21/12/2026): na posição Estepe o km do equipamento não conta; trocar a posição pela ficha fecha o período e abre outro (roda → estepe → roda), sem duplicar ao regravar a mesma posição. |
| `rodar_bateria.py` | executor e relatório |

## Leitura do resultado
`✔ PASSOU` · `✖ FALHOU/ERRO` (não entregar) · `– NÃO RODOU` (o laboratório não comporta aquele teste; dizer qual e por quê na entrega).

## Como acrescentar um teste
No arquivo do assunto: `@teste("Módulo", "frase que a gestão entende")` sobre uma função que usa `chamar(papel, método, rota, corpo)` e `status/igual/perto`. Dados sempre fictícios, com a marca **BAT** no nome, e o próprio teste limpa o que criou. Assunto novo = arquivo novo `bat_<assunto>.py`, importado em `rodar_bateria.py`.

## Ainda não coberto
- **Operacional (criar OS, Controle Mensal, Excel), Checklist, Jardinagem e Logística:** as tabelas desses módulos não são criadas pelo código — existem só no banco de produção. Um laboratório montado a partir do repositório não as tem, e a bateria avisa ("NÃO RODOU"). Para cobrir, é preciso a ESTRUTURA do banco de produção (sem dados), exportada uma vez.
- Encerramento de cotação gerando OC; devolução; alçadas de aprovação.
- Telas clique a clique (navegador): hoje a bateria testa as regras no servidor e a estrutura das telas, não o clique.

`python3 testes/rodar_bateria.py Estrutura` roda só a parte que não precisa de servidor nem de banco (qualquer chat consegue).
