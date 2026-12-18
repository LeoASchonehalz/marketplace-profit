"""Collects orders from many files without duplicating them.

An order is identified by (marketplace, external id). Importing the same
file twice changes nothing. If an order shows up again in a newer file,
the newer version replaces the old one, because its status may have
changed (for example, delivered -> returned).
"""

from dataclasses import dataclass, field

from .adapters import ParsedFile
from .models import Listing, Order


@dataclass
class ImportStats:
    new: int = 0
    updated: int = 0
    unchanged: int = 0


@dataclass
class OrderBook:
    orders: dict[tuple[str, str], Order] = field(default_factory=dict)
    listings: dict[tuple[str, str], Listing] = field(default_factory=dict)

    def add(self, parsed: ParsedFile) -> ImportStats:
        stats = ImportStats()
        for order in parsed.orders:
            previous = self.orders.get(order.key)
            if previous is None:
                stats.new += 1
            elif previous == order:
                stats.unchanged += 1
            else:
                stats.updated += 1
            self.orders[order.key] = order
        for listing in parsed.listings:
            self.listings[(listing.marketplace, listing.external_id)] = listing
        return stats
