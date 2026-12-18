# Formatos e taxas: Mercado Livre e Shopee

Levantado em 18/12/2026. Os portais mudam nomes de colunas e taxas, então valide tudo com uma exportação real antes de fechar os adaptadores.

Nível de confiança de cada item:
- **[A]** visto em mais de uma fonte, em fonte oficial ou em arquivo de exemplo
- **[B]** visto em uma única fonte não oficial
- **[C]** a confirmar com o arquivo real

## 1. Mercado Livre: planilha de vendas

- Onde baixar: Vendas > filtrar período > baixar Excel [B]
- Arquivo .xlsx, aba `Vendas BR` [B]
- Há linhas de título antes do cabeçalho. Ele costuma estar na linha 6, mas não é fixo: procure a linha que contém `N.º de venda` [B]
- Localize colunas pelo nome, nunca pela posição

| Coluna | Uso | Confiança |
|---|---|---|
| `N.º de venda` | id do pedido | A |
| `Data da venda` | texto, ex.: `3 de novembro de 2026 10:15 hs.` | A |
| `Estado` | status da venda | A |
| `Unidades` | quantidade | A |
| `Receita por produtos (BRL)` | receita | A |
| `Tarifa de venda e impostos (BRL)` | comissão, negativa | A |
| `Receita por envio (BRL)` | frete pago pelo comprador, positivo | A |
| `Tarifas de envio (BRL)` | frete cobrado, negativo | A |
| `Custo de envio com base nas medidas e peso declarados` | negativo ou zero | B |
| `Cancelamentos e reembolsos (BRL)` | negativo | A |
| `Total (BRL)` | valor líquido | A |
| `Venda por publicidade` | Sim/Não | A |
| `SKU` | SKU do vendedor | A |
| `# de anúncio` | id do anúncio (MLB...) | A |
| `Título do anúncio`, `Variação` | nome e variação | A |
| `Preço unitário de venda do anúncio (BRL)` | preço unitário | A |
| `Tipo de anúncio` | Clássico/Premium | B |

Cuidados:
1. **Frete do vendedor** = `Receita por envio` + `Tarifas de envio` + `Custo de envio com base nas medidas...`. Usar só `Tarifas de envio` exagera o custo quando o comprador pagou parte.
2. **Pacotes:** a linha principal tem os valores, mas não tem SKU nem unidades. As linhas-filhas têm SKU e unidades, mas não têm receita [B]. É preciso ratear os valores entre as filhas, por exemplo por preço unitário x unidades.
3. **Cabeçalhos repetidos:** `Estado` também pode ser a UF do comprador, e num arquivo de 2023 o status se chama `Status`. O pandas renomeia o repetido para `Estado.1` [C].
4. **Conferência:** `Total` deve ser igual à soma de receita, tarifas, envios e cancelamentos. Na amostra pública de 2023, 97 de 99 linhas fecharam. As outras 2 tinham -R$ 83,62 sem coluna que explicasse. Registre a diferença como "outros ajustes" em vez de ignorá-la.

Há também o relatório **Faturamento do Mercado Livre** (Faturamento > Relatórios), em XLSX ou CSV, com as tarifas cobradas. Serve para auditoria e não é necessário na fase 1.

## 2. Shopee: duas planilhas

### 2.1 Pedidos (`Order.all...xlsx`)
Onde baixar: Central do Vendedor > Meus Pedidos > Todos > Exportar. O período por exportação é limitado, então exporte mês a mês.

| Coluna | Uso | Confiança |
|---|---|---|
| `ID do pedido` | id do pedido | B |
| `Status do pedido` | Concluído, Cancelado, A enviar... | B |
| `Status da Devolução / Reembolso` | devolução por item | C |
| `Data de criação do pedido` | data | B |
| `Nome do Produto` | nome | B |
| `Número de referência SKU` | **SKU a usar** (o da variação) | A |
| `Nº de referência do SKU principal` | pode vir vazio | B |
| `Preço acordado` | preço unitário de venda | B |
| `Quantidade` | unidades | B |
| `Subtotal do produto` | **receita a usar** | A |
| `Cupom do vendedor` | desconto pago pelo vendedor | C |
| `Taxa de comissão`, `Taxa de serviço`, `Taxa de transação` | taxas | B |
| `Valor Total` | total do pedido, não usar como receita | B |

Cuidados:
1. **Cada linha é um item, não um pedido.** Conte IDs distintos.
2. **Valores do pedido podem se repetir em todas as linhas dele.** Somar a coluna conta em dobro. Confirme no arquivo real se as taxas se repetem [C].
3. **Receita é `Subtotal do produto`.** Um projeto real que usava o total do pedido inflou a receita de R$ 178.815,10 para R$ 187.563,61.
4. Números podem vir como texto.

### 2.2 Minha Renda (repasse)
Onde baixar: Finanças > Minha Renda > Pedidos Completos > Exportar. Traz comissão, taxas, frete e o valor líquido repassado. Há taxas brutas e líquidas: use as **líquidas**, que são o que foi de fato cobrado.

Recomendação: produto e quantidade vêm da planilha de pedidos, e as taxas vêm da Minha Renda, ligadas pelo ID do pedido.

## 3. Taxas

Use a taxa **cobrada na planilha**. As tabelas servem para simular preço e detectar cobrança errada. Guarde-as com data de vigência, porque mudaram duas vezes só em 2026.

### Shopee, desde 01/10/2026 (fontes não oficiais, concordantes)
| Preço do item | Comissão | Fixo por item |
|---|---|---|
| Até R$ 79,99 | 20% | R$ 4,50 (R$ 4,00 de março a setembro) |
| R$ 80 a R$ 99,99 | 14% | R$ 16 |
| R$ 100 a R$ 199,99 | 14% | R$ 20 |
| R$ 200 ou mais | 14% | R$ 26 |

- Abaixo de R$ 9, vendedor CNPJ: o valor fixo é metade do preço [B]. Para CPF, há uma regra diferente abaixo de R$ 12.
- CPF com mais de 450 pedidos em 90 dias: mais R$ 3 por item.
- Tabela oficial para conferir: https://seller.br.shopee.cn/edu/article/26839/Comissao-para-vendedores-CNPJ-e-CPF-em-2026

### Mercado Livre, 2026 (fontes não oficiais, concordantes)
- Clássico: 10% a 14%. Premium: 15% a 19%. Varia por categoria.
- Abaixo de R$ 79: custo adicional por unidade, variável por peso e medidas desde 02/03/2026, em geral de R$ 6 a R$ 7.
- A partir de R$ 79: entra o frete grátis, pago em parte pelo vendedor.

## 4. APIs (fase 6)

### Mercado Livre
- OAuth, com redirect em HTTPS. Não há sandbox: os testes usam usuários de teste em produção (até 10 por conta).
- A aplicação não pode ser transferida entre contas, então crie na conta do dono da loja.
- `GET /orders/search?seller=ID`: pedidos, com `order_items[].item.seller_sku`, `quantity`, `unit_price` e `sale_fee` (comissão)
- `GET /shipments/{id}/costs`: frete do vendedor em `senders[].cost` [B]
- Confirmar se `sale_fee` é por unidade ou por linha [C]

### Shopee (Open Platform v2)
- App do tipo **Seller In-House System**, com aprovação da Shopee.
- No Brasil, segundo fonte não oficial, exige **empresa registrada (CNPJ)** e ao menos 1 pedido nos últimos 30 dias [B]. Se seu irmão vende como CPF, a API da Shopee provavelmente não estará disponível.
- access_token dura 4 h e refresh_token 30 dias. A autorização da loja vale no máximo 365 dias.
- `get_order_list` (janelas de até 15 dias) e `get_order_detail`: pedidos
- `get_escrow_detail`: `commission_fee`, `service_fee`, `escrow_amount` (líquido)

## 5. Arquivos fictícios e gabarito

`ml_vendas_ficticio.xlsx`, `shopee_pedidos_ficticio.xlsx` e `custos_ficticio.csv` são **inventados**: só imitam a estrutura acima, com as colunas principais.

Casos cobertos: cancelamento, devolução, pacote com 2 produtos, pedido com 2 itens e taxas repetidas, números como texto, produto sem custo e SKU diferente entre portais (`FONE-X-PT` no ML, `FONEX-PRETO` na Shopee: vincular à mão).

Resultado esperado, com imposto de 6% sobre a receita (alíquota de exemplo), sem cancelados nem devolvidos, e rateio proporcional ao valor dos itens:

| Produto | Portal | Un. | Receita | Taxas | Frete | Imposto | Custo | Lucro |
|---|---|---|---|---|---|---|---|---|
| CAN-350 | ML | 5 | 199,50 | 51,47 | 5,62 | 11,97 | 70,00 | 60,44 |
| FONE-X-PT | ML | 2 | 259,80 | 36,15 | 39,73 | 15,59 | 124,00 | 44,33 |
| LUM-USB | ML | 2 | 119,80 | 27,38 | 0,00 | 7,19 | pendente | custo pendente |
| CAN-350 | Shopee | 3 | 128,70 | 38,52 | 0,00 | 7,72 | 42,00 | 40,46 |
| FONE-X-PT | Shopee | 2 | 279,80 | 79,90 | 0,00 | 16,79 | 124,00 | 59,11 |
| LUM-USB | Shopee | 1 | 64,90 | 17,48 | 0,00 | 3,89 | pendente | custo pendente |

## 6. Projetos para consultar
- https://github.com/renato-perussi/Vendas_Mercado_Livre (licença MIT, tem CSV de exemplo de 2023 com 99 vendas)
- https://github.com/luccas03x/Vitrine (leitor da planilha do ML, sem licença: consulte, não copie)
- https://github.com/oguguca/assistente-vendas (importador e integrações com ML e Shopee, sem licença: consulte, não copie)
- https://github.com/geniuscxk/Mercado-Livre-Agent (regras da planilha do ML, em chinês)
