# marketplace-profit

Painel que junta as vendas de uma loja em vários marketplaces (Shopee, Mercado
Livre e outros depois) e responde: **"quanto eu lucro de verdade com cada
produto, e em qual portal?"**. Projeto de portfólio com um usuário real (um
vendedor).

## Como trabalhar neste projeto
- Responder em português. Código, nomes e comentários em inglês. Interface em português.
- O dono é estudante de Sistemas de Informação: explicar as decisões importantes de forma curta.
- Ambiente do dono: Windows.
- Trabalhar em passos pequenos e rodar os testes a cada passo.
- Não avançar de fase sem confirmação do dono.

## Fases
1. Script de terminal que lê as planilhas e mostra lucro por produto e por portal, com testes ← **atual**
2. Banco (MySQL) e importação
3. API (FastAPI)
4. Dashboard (React + TypeScript + Vite): faturamento, lucro, margem e devoluções, com filtro por período, portal e produto
5. Deploy com dados fictícios e README
6. Integração com a API do Mercado Livre via OAuth

## Regras de negócio
- Lucro = receita − comissão e taxas − frete pago pelo vendedor − imposto − custo do produto.
- Imposto incide sobre a receita bruta (preço × quantidade). Alíquota configurável, padrão 6%.
- Produto sem custo cadastrado aparece como "custo pendente". Nunca calcular lucro com custo zero.
  Um custo `0` cadastrado é um custo real; custo vazio é pendente.
- Pedidos cancelados não entram no faturamento.
- Devoluções aparecem separadas: receita zero, sem imposto, produto volta ao estoque (sem custo),
  e a comissão e o frete pagos pelo vendedor contam como perda.
- Valores monetários sempre em `Decimal`, nunca `float`. Planilhas são lidas com todas as células como texto.
- Importar a mesma planilha duas vezes não duplica pedidos. Pedido = (marketplace, id externo);
  uma versão mais nova do pedido substitui a anterior.
- Cada marketplace é um adaptador com a mesma interface (`src/sales_profit/adapters/base.py`).
  Adicionar um portal = novo arquivo em `adapters/` + uma linha no registro em `adapters/__init__.py`.
- Vínculo anúncio → produto: automático por SKU igual; manual via `links.csv` (o manual vence).

## Privacidade
- Nunca salvar nome, CPF, endereço ou telefone de compradores. Os adaptadores descartam essas
  colunas logo após a leitura (`drop_personal_data`).
- Planilhas reais ficam em `data/private/` (no `.gitignore`). **Não abrir arquivos dessa pasta sem o dono pedir.**
- Testes e demo usam somente dados fictícios (`data/sample/`).

## Formatos das planilhas
Os cabeçalhos de Shopee e Mercado Livre em `adapters/shopee.py` e `adapters/mercadolivre.py`
são **PROVISÓRIOS e fictícios**. Trocar pelos cabeçalhos reais quando o dono enviar.
Nada fora desses arquivos depende dos nomes das colunas.

Arquivos de cadastro:
- `products.csv`: `sku,nome,custo` (custo vazio = pendente)
- `links.csv`: `marketplace,anuncio_id,sku`

## Estrutura
```
src/sales_profit/
  money.py        parse e formatação de dinheiro (Decimal)
  models.py       modelo comum: Product, Listing, Order, OrderItem
  profit.py       regra de lucro de uma linha de pedido
  adapters/       um adaptador por marketplace
  catalog.py      produtos, vínculos manuais e automáticos
  importer.py     junta pedidos sem duplicar
  report.py       agrega por produto, portal e produto × portal
  display.py      tabelas de texto para o terminal
  cli.py          linha de comando
tests/            pytest, um arquivo por módulo
data/sample/      dados fictícios
```

## Comandos (Windows, PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# testes
pytest

# relatório com os dados fictícios
python -m sales_profit --products data/sample/products.csv --links data/sample/links.csv `
  --orders shopee data/sample/shopee_pedidos.csv `
  --orders mercadolivre data/sample/mercadolivre_vendas.csv

# opções: --tax-rate 6  --start 2026-12-01  --end 2026-12-31
```
