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
1. Script de terminal que lê as planilhas e mostra lucro por produto e por portal, com testes ✓
2. Banco (MySQL) e importação ✓
3. API (FastAPI) ← **atual**
4. Dashboard (React + TypeScript + Vite): faturamento, lucro, margem e devoluções, com filtro por período, portal e produto
5. Deploy com dados fictícios e README
6. Integração com a API do Mercado Livre via OAuth

## Regras de negócio
- Lucro = receita − comissão e taxas − frete pago pelo vendedor − imposto − custo do produto
  + outros ajustes − perda com devoluções.
- Imposto incide sobre a receita bruta da linha. Alíquota configurável, padrão 6%.
- Valores que só existem no pedido inteiro (pacote do ML, taxas repetidas da Shopee) são
  rateados entre os itens em centavos, proporcionalmente ao valor de cada item (`allocate`).
- "Outros ajustes": diferença entre o `Total` da planilha e a soma das outras colunas. Nunca ignorar.
- Produto sem custo cadastrado aparece como "custo pendente". Nunca calcular lucro com custo zero.
  Um custo `0` cadastrado é um custo real; custo vazio é pendente.
- Pedidos cancelados não entram no faturamento.
- Devoluções aparecem separadas (fora das colunas de venda): receita zero, sem imposto, produto
  volta ao estoque (sem custo), e comissão, frete e ajustes pagos pelo vendedor contam como perda.
  A devolução pode ser do pedido inteiro ou de um item só (status por item).
  Cada adaptador aplica o que o portal devolve: a Shopee devolve a comissão no reembolso.
- Valores monetários sempre em `Decimal`, nunca `float`. Planilhas são lidas com todas as células como texto.
- Colunas são localizadas pelo nome, nunca pela posição. O cabeçalho é achado pelo conteúdo.
- Importar a mesma planilha duas vezes não duplica pedidos. Pedido = (marketplace, id externo);
  uma versão mais nova do pedido substitui a anterior.
- Cada marketplace é um adaptador com a mesma interface (`src/sales_profit/adapters/base.py`).
  Adicionar um portal = novo arquivo em `adapters/` + uma linha no registro em `adapters/__init__.py`.
- Vínculo anúncio → produto: automático por SKU igual; manual via `links.csv` ou comando `vincular`
  (o manual vence).
- Histórico de custo (`product_costs`): o primeiro custo de um produto vale para todo o passado;
  uma mudança vale a partir de `--vigencia` (padrão: hoje). Cada item de pedido grava o custo
  vigente na data da venda (`unit_cost_at_sale`); mudar o custo depois não altera vendas antigas.
  Itens sem custo (pendentes) recebem o custo quando ele for cadastrado ou o anúncio for vinculado.

## API
- Dinheiro sai em JSON como string (`"60.44"`), nunca como número: números em JavaScript são float.
- Lucro e custo pendentes saem como `null`, nunca `0`. `profit_is_partial` indica soma parcial.
- `GET /api/report` aceita `start`, `end`, `marketplace`, `product` (SKU) e `tax_rate` (%; padrão
  `TAX_RATE_PERCENT` ou 6) e devolve total, por produto, por portal, produto × portal e por mês.
- Uploads ficam numa pasta temporária só durante a leitura; o arquivo nunca é guardado.
- Ainda não há login: não expor a API na internet com dados reais.
- CORS liberado para `CORS_ORIGINS` (padrão `http://localhost:5173`, o Vite).

## Privacidade
- Nunca salvar nome, CPF, endereço ou telefone de compradores. Os adaptadores descartam essas
  colunas logo após a leitura (`drop_personal_data`), e nenhuma tabela tem colunas para isso.
- Planilhas reais ficam em `data/private/` (no `.gitignore`). **Não abrir arquivos dessa pasta sem o dono pedir.**
- Testes e demo usam somente dados fictícios (`data/sample/`).

## Formatos das planilhas
A pesquisa de formatos está em `docs/formatos-marketplaces.md`, com nível de confiança
[A], [B] ou [C] para cada coluna. Os adaptadores seguem esse documento e marcam com
[B]/[C] o que ainda precisa ser confirmado com uma exportação real.
- Mercado Livre: planilha de vendas `.xlsx`, aba `Vendas BR`, com pacotes e linhas de título.
- Shopee: planilha de pedidos (`Order.all...xlsx`). Taxas da planilha "Minha Renda" ficam para depois.

Arquivos de cadastro:
- Produtos (ex.: `data/sample/custos_ficticio.csv`): `sku,nome,custo` (custo vazio = pendente)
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
  db/
    connection.py   URL do banco (DATABASE_URL) e sessões
    tables.py       tabelas SQLAlchemy (DECIMAL para dinheiro)
    catalog.py      produtos, histórico de custo, vínculos, preenchimento de custos pendentes
    orders.py       importação idempotente de pedidos e leitura para o relatório
  api/
    app.py          aplicação FastAPI (create_app) e tratamento de erros
    schemas.py      corpos de resposta (pydantic)
    routes/         reports.py, catalog.py, imports.py
migrations/       migrações Alembic (uma por mudança de tabela)
docker/           script que cria o banco de testes no MySQL do Docker
tests/            pytest; test_report.py confere o gabarito de docs/formatos-marketplaces.md;
                  testes marcados `db` usam TEST_DATABASE_URL e são pulados sem MySQL
data/sample/      dados fictícios
docs/             pesquisa de formatos e taxas dos portais
```

## Comandos (Windows, PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# MySQL local (Docker Desktop). Cria também o banco de testes.
docker compose up -d

# testes
pytest

# banco: criar/atualizar tabelas
python -m sales_profit banco-atualizar

# carregar os dados fictícios
python -m sales_profit importar-produtos data/sample/custos_ficticio.csv
python -m sales_profit importar-vinculos data/sample/links.csv
python -m sales_profit importar-pedidos mercadolivre data/sample/ml_vendas_ficticio.xlsx
python -m sales_profit importar-pedidos shopee data/sample/shopee_pedidos_ficticio.xlsx

# relatório a partir do banco (opções: --tax-rate 6 --start 2026-11-01 --end 2026-11-30)
python -m sales_profit relatorio

# vínculo manual e mudança de custo
python -m sales_profit vincular shopee FONEX-PRETO FONE-X-PT
python -m sales_profit importar-produtos custos.csv --vigencia 2026-12-01

# relatório direto das planilhas, sem banco (fase 1)
python -m sales_profit relatorio-arquivos --products data/sample/custos_ficticio.csv `
  --links data/sample/links.csv `
  --orders mercadolivre data/sample/ml_vendas_ficticio.xlsx `
  --orders shopee data/sample/shopee_pedidos_ficticio.xlsx

# API (documentação interativa em http://localhost:8000/docs)
uvicorn sales_profit.api.app:app --reload

# nova migração depois de mudar db/tables.py
alembic revision --autogenerate -m "descricao"
alembic upgrade head
```
O banco usa `DATABASE_URL` (padrão em `.env.example`, igual ao docker-compose).
