# SysAuto: Regras de Negócio

Este documento guarda as decisões de negócio que definem o modelo de dados e os services. Cada regra tem um código (RN-xx), usado nos testes, nos commits e na documentação técnica.

## Cadastros

- **RN-01 Clientes.** Cadastro de pessoas físicas ou jurídicas que compram da loja (`clientes`). CPF/CNPJ é obrigatório, validado pelos dígitos verificadores e único.
- **RN-02 Fornecedores.** Cadastro único com `tipo`:
  - `vendedor_particular`: pessoa física que vende um carro para a loja;
  - `oficina`, `estetica`, `despachante`: prestadores de serviço da preparação;
  - `financeira`: banco ou financeira dos financiamentos;
  - `acessorios`: fornecedor de peças e acessórios.

  Vendedor particular é sempre pessoa física (CPF). CPF/CNPJ é único entre os fornecedores.
- **RN-03 Edição, exclusão e inativação.** Cadastros podem ser editados. Excluir só apaga fisicamente o registro sem movimentação. Se houver movimentação, ele é **inativado**. Quem decide é o banco: toda FK é `ON DELETE RESTRICT`, e o service tenta o `DELETE` num savepoint; se a FK recusar, faz `ativo = false`. Cadastro inativo não aparece para novas operações e pode ser reativado.

## Compras (entrada de veículos)

- **RN-04 Compra de particular.** A compra é registrada num único formulário e já nasce `aprovada`: a gravação e os efeitos (estoque, caixa, contas a pagar) acontecem na mesma transação. Depois disso ela só pode ir para `cancelada` (RN-06).
  - Os status `rascunho` e `recusada` continuam válidos no banco só para registros antigos, de quando a compra passava por rascunho e aprovação. Um rascunho antigo ainda pode ser aprovado ou, se não deve virar compra, recusado com motivo (sem efeitos).
  - Toda mudança de status gera uma linha em `compra_status_historico`.
  - O veículo vem de uma ficha `cadastrado` ou é criado no próprio formulário da compra. Compra de veículo exige fornecedor `vendedor_particular`; compra de acessórios exige fornecedor `acessorios`.
- **RN-05 Pagamento da compra.** A compra pode ser:
  - **à vista** (dinheiro, PIX ou transferência): sai dinheiro de uma conta financeira;
  - **parcelada**: N contas a pagar mensais ao vendedor.

  A soma das formas de pagamento tem que fechar com o valor líquido (RN-06). O parcelado divide o valor em parcelas iguais, com a sobra de centavos na última, e vencimento mensal limitado ao fim do mês.
- **RN-05a Cancelamento da compra.** Só a compra aprovada é cancelada, e sempre com motivo. Nada é apagado. Na mesma transação:
  - a entrada de estoque é estornada, e o veículo volta a `cadastrado`;
  - a saída de caixa é estornada (o dinheiro volta para a conta);
  - as contas a pagar são estornadas.

  É bloqueado se o veículo já saiu de `em_preparacao`, se algum título tiver valor pago, ou se o estorno deixaria um acessório com saldo negativo (itens já consumidos).
- **RN-06 Débitos do veículo.** Débitos informados na compra (gravame, IPVA, multa) podem ser:
  - **descontados**: abatem o valor pago ao vendedor e viram conta a pagar ao credor (banco, órgão de trânsito);
  - **informativos**: só ficam registrados.
- **RN-07 Efeitos da aprovação**, numa única transação:
  - o veículo entra com status `em_preparacao` e custo de aquisição = valor da compra;
  - é registrada a movimentação de estoque de entrada;
  - são gerados os lançamentos financeiros (RN-05 e RN-06).
- **RN-08 Unicidade.** Placa e chassi são únicos entre os veículos que ainda não foram vendidos. Um veículo vendido pode voltar a entrar, por recompra ou troca, como novo registro de entrada.

## Preparação (operacional)

- **RN-09 Serviço de preparação.** É vinculado a um veículo e tem:
  - categoria: `mecanica`, `funilaria`, `estetica`, `eletrica` ou `documentacao`;
  - descrição e valor;
  - prestador opcional (sem prestador = equipe própria).

  Só pode ser criado para um veículo `em_preparacao`.
- **RN-10 Status do serviço.** `a_fazer → em_andamento → concluido`, ou `cancelado` antes de concluir. As categorias não têm ordem obrigatória.
  - Só conclui o que está em andamento.
  - Um serviço já feito pode ser registrado direto como concluído: na mesma transação ele passa por `a_fazer`, `em_andamento` e `concluido`, na data informada, e gera a conta a pagar da RN-11.
  - Enquanto não é concluído, o serviço pode ser editado (descrição, valor, prestador). Depois de concluído, fica congelado.
  - Toda mudança grava uma linha em `servico_status_historico`.
  - O cancelamento exige motivo. Serviço cancelado não entra no custo.
  - O prestador tem que ser um fornecedor ativo do tipo oficina, estética ou despachante.
- **RN-11 Conclusão gera conta a pagar.** Concluir um serviço com prestador e valor maior que zero gera uma conta a pagar ao prestador, na mesma transação.
- **RN-12 Peças e acessórios na preparação.** Usar um item do estoque num veículo gera uma movimentação de saída ("preparação do veículo X"). O custo do item (custo médio) entra no custo do veículo. A quantidade disponível nunca fica negativa.
  - Cada uso vira um registro imutável em `pecas_veiculo`, o documento da saída no livro-razão.
  - Devolver a peça (com motivo) estorna a saída: o item volta ao estoque e sai do custo do veículo.
- **RN-13 Liberação para venda.** O veículo passa de `em_preparacao` para `disponivel` somente quando não há serviço `a_fazer` ou `em_andamento`. Um veículo `disponivel` pode voltar para `em_preparacao` (com motivo) para receber um reparo de última hora.
- **RN-14 Custo total do veículo** = custo de aquisição + serviços de preparação concluídos + peças e acessórios usados. É calculado numa view, nunca gravado no veículo. A margem da venda é calculada sobre esse custo total.

## Estoque

- **RN-15 Veículos.** Cada veículo é um item único, rastreado por placa e chassi.
  - Status: `cadastrado → em_preparacao → disponivel → reservado → vendido`.
  - `cadastrado` é a ficha criada no cadastro, ainda fora do estoque. A compra aprovada leva para `em_preparacao`.
  - O status nunca é editado à mão: só muda pelas operações. Toda mudança, inclusive a criação, gera um registro em `veiculo_status_historico`.
  - Validações: placa no padrão antigo (ABC1234) ou Mercosul (ABC1D23); chassi com 17 caracteres, sem I, O ou Q; ano de fabricação entre 1950 e o ano atual + 1; ano do modelo igual ao de fabricação ou o seguinte; preço anunciado > 0.
  - Só a ficha `cadastrado` pode ser excluída; a partir de `em_preparacao` o veículo é inativado. Veículo vendido não pode ser editado.
- **RN-16 Acessórios e peças.** Itens com código único, preço de venda > 0, estoque mínimo >= 0, quantidade e custo médio. Entram por compra de fornecedor (gera conta a pagar ou saída de caixa) e saem por venda ou uso na preparação. O ajuste de inventário registra perda, avaria ou sobra, com motivo.
  - Saldo = soma das movimentações. Custo médio = valor em estoque ÷ saldo (custo médio móvel). Nenhum dos dois é gravado: os dois vêm de views.
  - O banco recusa saldo negativo, com um trigger que trava a linha do item. As saídas usam o custo médio do momento.

## Vendas

- **RN-17 Status da venda.** `orcamento → aprovada | recusada`. Uma venda aprovada só pode ir para `cancelada` (RN-24).
  - **Venda direta:** a venda fechada na hora é gravada e aprovada na mesma transação (o histórico registra `orcamento` e `aprovada` na mesma data), com as mesmas regras da aprovação: pagamentos fechando com o total, RN-34 e troca.
  - **Venda com orçamento:** quando o cliente ainda vai decidir, a venda fica em `orcamento` (RN-19) e depois é aprovada com "Fechar venda".
- **RN-18 Itens da venda.** Uma venda pode ter veículos e acessórios. Só entra veículo `disponivel`, ou `reservado` pelo próprio orçamento.
- **RN-19 Orçamento e reserva.** O orçamento é opcional (a venda pode ser direta, RN-17). Um orçamento com validade (em dias) reserva os veículos dele. Orçamento vencido libera os veículos e não pode mais ser aprovado. Pode receber sinal como pagamento antecipado (dinheiro, PIX ou transferência).
  - **Validade:** entre 1 e 60 dias. A venda é aprovada com data entre a do orçamento e o fim da validade.
  - **Vencimento:** não há processo agendado. A liberação roda ao abrir as telas de Vendas e Veículos e no início das operações de venda, com o histórico datado no dia seguinte ao vencimento.
  - **Orçamento vencido** não é editado nem aprovado, só recusado. Um orçamento retroativo que já nasce vencido (carga histórica) reserva e libera o veículo na mesma transação.
  - **Sinal:** entra no caixa na hora e conta no total da aprovação. Se o orçamento for recusado, vira conta a pagar de devolução ao cliente.
- **RN-20 Formas de pagamento.** Uma venda pode misturar formas, e a soma tem que fechar com o total para ser aprovada:
  - **dinheiro, PIX, transferência:** entram direto numa conta financeira;
  - **cartão:** conta a receber da operadora;
  - **financiamento bancário:** uma conta a receber da financeira pelo valor financiado, mais uma receita de retorno igual ao percentual de retorno × valor financiado;
  - **parcelado próprio:** N contas a receber mensais do cliente;
  - **troca:** veículo do cliente recebido como pagamento (RN-21).
- **RN-21 Troca.** O veículo recebido entra com status `em_preparacao`, com custo de aquisição igual ao valor de troca, e uma movimentação de entrada. Se o valor de troca passar do total da venda, a diferença vira conta a pagar ao cliente (devolução).
  - Os pagamentos só podem passar do total até o valor da troca. Sem troca, a soma tem que ser exata.
  - O usado vem de uma ficha `cadastrado` ou é criado no próprio orçamento, e só pode ser a troca de uma venda viva por vez.
- **RN-22 Vendedor.** Os vendedores têm cadastro próprio (`vendedores`, com CPF único). A venda referencia o vendedor responsável; `usuario_email` continua sendo só a auditoria de quem registrou. Não há comissão.
- **RN-23 Efeitos da aprovação**, numa única transação:
  - os veículos vão para `vendido`;
  - acessórios dão baixa no estoque;
  - veículos de troca dão entrada;
  - são gerados as contas a receber e os lançamentos de caixa;
  - a receita de retorno do financiamento é registrada.
- **RN-24 Cancelamento.** Cancelar uma venda aprovada nunca apaga nada. Na mesma transação, gera estornos:
  - os veículos voltam a `disponivel`;
  - os acessórios voltam ao estoque;
  - as contas a receber em aberto são estornadas;
  - o valor já recebido vira conta a pagar de devolução;
  - os veículos de troca que ainda não foram vendidos são estornados.

  Se um veículo de troca já foi vendido, o cancelamento é bloqueado.
  - Também bloqueia se o usado da troca está reservado ou já tem serviço não cancelado ou peça aplicada: o custo de preparação não teria para onde voltar.
  - O valor já recebido é o que entrou no caixa: o sinal e as formas à vista. As contas a receber estornadas não entram nessa conta.
  - Do mesmo modo, a compra de um veículo que já tem serviço ou peça não pode ser cancelada (RN-05a).
- **RN-34 Venda abaixo do custo.** Se o preço de um veículo na venda for menor que o custo total dele (RN-14), só um usuário com perfil admin aprova. O service relê o perfil no banco, e a tela de aprovação mostra a margem por veículo.

## Financeiro

- **RN-25 Contas financeiras.** Caixa e contas bancárias. O saldo de cada uma é sempre a soma das suas movimentações, nunca um campo editado.
  - **Aporte / saldo inicial:** entrada de dinheiro que não vem de venda (capital dos sócios ou o saldo com que a conta começa). É um documento próprio (`operacoes_caixa`) que gera uma entrada.
  - **Transferência:** saída na conta de origem e entrada na de destino, no mesmo valor e data; as contas precisam ser diferentes e ativas. No fluxo consolidado as duas pernas se anulam.
  - O saldo pode ficar negativo (o sistema não bloqueia pagamento sem saldo); a tela mostra o saldo de cada conta ao escolher.
- **RN-26 Contas a pagar e a receber.** O status é derivado:
  - `quitada` quando o valor recebido ou pago é igual ao valor da conta;
  - `vencida` quando o vencimento já passou e ainda há saldo;
  - `aberta` nos demais casos.

  Baixa parcial é permitida, e cada baixa gera uma movimentação numa conta financeira. Não há cálculo de juros nem multa.
  - O valor da baixa fica entre R$ 0,01 e o saldo do título; título estornado ou quitado não recebe baixa.
  - A data da baixa não é futura nem anterior à `data_operacao` do título.
  - Valor pago/recebido = soma das baixas menos os estornos de baixa (derivado na view, nunca gravado).
  - Estornar uma baixa grava uma nova baixa com `estorno_de` e motivo, estorna a movimentação, e o título volta a ter saldo.
  - Com baixa viva, o documento de origem (compra, venda ou despesa) não pode ser cancelado: estorne a baixa antes.
- **RN-27 Despesas gerais.** Contas a pagar manuais com categoria (aluguel, salários, impostos, marketing, energia/água/internet, outras). Permitem calcular o resultado líquido no BI.
  - A despesa é um documento (`despesas`) com favorecido (ou fornecedor), valor, parcelas, 1º vencimento e data de competência; gera as contas a pagar com origem `despesa`.
  - **Já paga:** cria o título e registra a baixa na mesma transação (uma parcela só, com a conta de onde saiu o dinheiro).
  - Cancelar a despesa estorna os títulos; é bloqueado se algum já tiver baixa.
- **RN-28 Estorno e fluxo de caixa.** Nenhum lançamento é editado nem apagado. Para corrigir, gera-se um lançamento de estorno que referencia o original.
  - **Fluxo realizado:** movimentações por dia ou mês (entradas, saídas, líquido), com saldo acumulado a partir do saldo da véspera do período; pode ser filtrado por conta.
  - **Fluxo previsto:** parte do saldo atual de todas as contas e soma os saldos dos títulos em aberto pelo vencimento (a receber entra, a pagar sai). Títulos vencidos entram na data de hoje.

## Acesso

- **RN-29 Usuários autorizados.** O login é com conta Google (`st.login()`). Só entra o e-mail que estiver na tabela `usuarios`, com status ativo.
  - O primeiro admin vem de `[app] admin_emails` no `secrets.toml`: no primeiro login, um e-mail dessa lista é criado como `admin`. O e-mail não vai em migration, para não ser publicado no GitHub.
  - Os demais são cadastrados pelo admin na tela **Usuários**: e-mail, nome e perfil. Não há exclusão física: o usuário é inativado e pode ser reativado.
  - Travas: o admin não inativa a si mesmo nem muda o próprio perfil ou e-mail, e o sistema nunca fica sem admin ativo.
  - Perfil e inativação valem na próxima interação do usuário, porque a autorização é relida a cada execução.
- **RN-30 Perfis.** E = edita, C = só consulta, – = não vê. A matriz fica em `services/permissoes.py`, e o menu só mostra (e só roteia) as páginas do perfil.

  | Página | admin | vendedor | financeiro | preparacao |
  |---|---|---|---|---|
  | Início | E | E | E | E |
  | Clientes | E | E | – | – |
  | Fornecedores | E | – | E | E |
  | Vendedores, Marcas e modelos | E | – | – | – |
  | Veículos, Acessórios e peças | E | C | C | C |
  | Compras | E | – | E | – |
  | Preparação | E | – | – | E |
  | Vendas | E | E | – | – |
  | Financeiro (contas, contas a pagar e a receber, baixas, despesas, fluxo de caixa) | E | – | E | – |
  | Usuários | E | – | – | – |

  O financeiro vê fornecedores e consulta o estoque porque a compra depende do vendedor particular e do veículo.

## Dados e auditoria

- **RN-31 Auditoria.** Toda tabela grava `created_at` (momento real da gravação) e `usuario_email`.
- **RN-32 Data da operação.** Toda transação tem `data_operacao`, a data de negócio, separada de `created_at`. Os indicadores do BI usam `data_operacao`.
- **RN-33 Carga histórica.** O script `scripts/carga_historica.py` gera vários meses de operações chamando os services, com `data_operacao` retroativa. Assim os dados do dashboard são produzidos pelas próprias regras do ERP.

## Fora do escopo

Ficam como evolução possível:
- consignação;
- comissão de vendedor;
- juros e multa por atraso;
- garantia e pós-venda;
- avaliação técnica formal antes da compra;
- conferência de caixa.
