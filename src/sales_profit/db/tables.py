"""Database tables.

Money columns use Numeric (DECIMAL in MySQL), which SQLAlchemy returns as
Python Decimal: no float anywhere between the file and the report.

Nothing about buyers is stored: no table has name, CPF, address or phone.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Date, DateTime, Enum, ForeignKey, Integer, Numeric, String, UniqueConstraint, func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from ..models import OrderStatus

Money = Numeric(12, 2)
UnitCost = Numeric(12, 4)  # costs may have more than 2 decimals (e.g. a kit split in units)
Status = Enum(OrderStatus, native_enum=False, length=20, validate_strings=True)


class Base(DeclarativeBase):
    pass


class ProductRow(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(255))

    costs: Mapped[list["ProductCostRow"]] = relationship(
        back_populates="product", order_by="ProductCostRow.valid_from"
    )


class ProductCostRow(Base):
    """Cost history: each row is valid from `valid_from` until the next one."""

    __tablename__ = "product_costs"
    __table_args__ = (UniqueConstraint("product_id", "valid_from"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    valid_from: Mapped[date] = mapped_column(Date)
    unit_cost: Mapped[Decimal] = mapped_column(UnitCost)

    product: Mapped[ProductRow] = relationship(back_populates="costs")


class ListingRow(Base):
    __tablename__ = "listings"
    __table_args__ = (UniqueConstraint("marketplace", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    marketplace: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str] = mapped_column(String(128))
    title: Mapped[str] = mapped_column(String(255), default="")
    seller_sku: Mapped[str | None] = mapped_column(String(64))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"))
    link_source: Mapped[str | None] = mapped_column(String(10))  # "auto" or "manual"

    product: Mapped[ProductRow | None] = relationship()


class ImportRow(Base):
    """One imported file, for traceability."""

    __tablename__ = "imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    marketplace: Mapped[str] = mapped_column(String(32))
    file_name: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64))
    imported_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    new_orders: Mapped[int] = mapped_column(Integer, default=0)
    updated_orders: Mapped[int] = mapped_column(Integer, default=0)
    unchanged_orders: Mapped[int] = mapped_column(Integer, default=0)


class OrderRow(Base):
    __tablename__ = "orders"
    __table_args__ = (UniqueConstraint("marketplace", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    marketplace: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str] = mapped_column(String(64))
    order_date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[OrderStatus] = mapped_column(Status)
    last_import_id: Mapped[int | None] = mapped_column(ForeignKey("imports.id", ondelete="SET NULL"))

    last_import: Mapped[ImportRow | None] = relationship()
    items: Mapped[list["OrderItemRow"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="OrderItemRow.position"
    )


class OrderItemRow(Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)  # order of the item inside the order
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    revenue: Mapped[Decimal] = mapped_column(Money)
    fees: Mapped[Decimal] = mapped_column(Money)
    seller_shipping: Mapped[Decimal] = mapped_column(Money)
    adjustments: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    status: Mapped[OrderStatus | None] = mapped_column(Status)
    # Cost of one unit on the sale date, copied from the cost history at
    # import time. NULL means "custo pendente".
    unit_cost_at_sale: Mapped[Decimal | None] = mapped_column(UnitCost)

    order: Mapped[OrderRow] = relationship(back_populates="items")
    listing: Mapped[ListingRow] = relationship()
