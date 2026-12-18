"""Shopee adapter.

PROVISÓRIO: these column names and status words are FICTIONAL. They were
made up while the real Shopee export headers are not available. Replace
them with the real headers before using real files. Nothing outside this
file depends on them.
"""

from ..models import OrderStatus
from .base import TabularAdapter


class ShopeeAdapter(TabularAdapter):
    name = "shopee"
    label = "Shopee"
    csv_separator = ";"
    date_format = "%d/%m/%Y"

    # PROVISÓRIO: fictional headers.
    columns = {
        "order_id": "pedido_id",
        "status": "status_pedido",
        "date": "data_pedido",
        "listing_id": "anuncio_id",
        "title": "titulo_anuncio",
        "sku": "sku_vendedor",
        "quantity": "qtd",
        "unit_price": "preco_unitario",
        "commission": "taxas_total",
        "seller_shipping": "frete_vendedor",
    }

    # PROVISÓRIO: fictional status words.
    statuses = {
        "Concluído": OrderStatus.COMPLETED,
        "Enviado": OrderStatus.IN_PROGRESS,
        "A enviar": OrderStatus.IN_PROGRESS,
        "Cancelado": OrderStatus.CANCELLED,
        "Devolvido": OrderStatus.RETURNED,
    }

    personal_columns = frozenset({"nome_comprador", "telefone_comprador", "endereco_entrega"})
