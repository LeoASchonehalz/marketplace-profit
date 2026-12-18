"""Available marketplace adapters.

To add a marketplace: create a new adapter file and register it below.
"""

from .base import AdapterError, MarketplaceAdapter, ParsedFile
from .mercadolivre import MercadoLivreAdapter
from .shopee import ShopeeAdapter

ADAPTERS: dict[str, MarketplaceAdapter] = {
    adapter.name: adapter for adapter in (ShopeeAdapter(), MercadoLivreAdapter())
}


def get_adapter(name: str) -> MarketplaceAdapter:
    try:
        return ADAPTERS[name]
    except KeyError:
        known = ", ".join(sorted(ADAPTERS))
        raise AdapterError(f"marketplace desconhecido: {name!r} (disponíveis: {known})") from None


__all__ = ["ADAPTERS", "AdapterError", "MarketplaceAdapter", "ParsedFile", "get_adapter"]
