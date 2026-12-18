"""Mercado Livre adapter.

PROVISÓRIO: these column names and status words are FICTIONAL. They were
made up while the real Mercado Livre export headers are not available.
Replace them with the real headers before using real files. Nothing
outside this file depends on them.
"""

from ..models import OrderStatus
from .base import TabularAdapter


class MercadoLivreAdapter(TabularAdapter):
    name = "mercadolivre"
    label = "Mercado Livre"
    csv_separator = ","
    date_format = "%Y-%m-%d"

    # PROVISÓRIO: fictional headers.
    columns = {
        "order_id": "venda_id",
        "status": "estado",
        "date": "data_venda",
        "listing_id": "anuncio_mlb",
        "title": "titulo",
        "sku": "sku",
        "quantity": "unidades",
        "unit_price": "preco",
        "commission": "tarifa_venda",
        "seller_shipping": "custo_envio_vendedor",
    }

    # PROVISÓRIO: fictional status words.
    statuses = {
        "Entregue": OrderStatus.COMPLETED,
        "A caminho": OrderStatus.IN_PROGRESS,
        "Pronta para enviar": OrderStatus.IN_PROGRESS,
        "Cancelada": OrderStatus.CANCELLED,
        "Devolvida": OrderStatus.RETURNED,
    }

    personal_columns = frozenset({"comprador", "cpf_comprador", "endereco"})
