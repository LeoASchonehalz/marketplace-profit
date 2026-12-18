"""Spreadsheet uploads.

The uploaded file is written to a temporary folder only while it is read,
then deleted: the API keeps the parsed orders, never the file (which has
buyer data).
"""

import tempfile
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...adapters import get_adapter
from ...db.catalog import import_products
from ...db.orders import import_orders
from ...db.tables import ImportRow
from ..deps import get_session
from ..schemas import ImportHistoryOut, OrderImportOut, ProductImportOut

router = APIRouter(prefix="/api/imports", tags=["importação"])

MAX_FILE_BYTES = 20 * 1024 * 1024
ALLOWED_SUFFIXES = {".xlsx", ".xls", ".csv"}


def _save_upload(upload: UploadFile, folder: Path) -> Path:
    name = Path(upload.filename or "arquivo").name  # never trust folders in the name
    if Path(name).suffix.lower() not in ALLOWED_SUFFIXES:
        raise HTTPException(422, f"{name}: use um arquivo .xlsx, .xls ou .csv")
    data = upload.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, f"{name}: arquivo maior que 20 MB")
    path = folder / name
    path.write_bytes(data)
    return path


@router.post("/orders", response_model=list[OrderImportOut], summary="Importa planilhas de pedidos")
def post_orders(
    marketplace: str = Form(..., description="shopee ou mercadolivre"),
    files: list[UploadFile] = File(...),
    session: Session = Depends(get_session),
) -> list[OrderImportOut]:
    adapter = get_adapter(marketplace)
    result = []
    with tempfile.TemporaryDirectory() as folder:
        for upload in files:
            path = _save_upload(upload, Path(folder))
            stats = import_orders(session, adapter, path, file_name=path.name)
            result.append(OrderImportOut(
                file_name=path.name, new_orders=stats.new,
                updated_orders=stats.updated, unchanged_orders=stats.unchanged,
            ))
    return result


@router.post("/products", response_model=ProductImportOut, summary="Importa produtos e custos (sku,nome,custo)")
def post_products(
    file: UploadFile = File(...),
    valid_from: date | None = Form(None, description="Mudanças de custo valem a partir desta data (padrão: hoje)"),
    session: Session = Depends(get_session),
) -> ProductImportOut:
    with tempfile.TemporaryDirectory() as folder:
        stats = import_products(session, _save_upload(file, Path(folder)), valid_from)
    return ProductImportOut(**stats.__dict__)


@router.get("", response_model=list[ImportHistoryOut], summary="Histórico de importações")
def list_imports(session: Session = Depends(get_session)) -> list[ImportHistoryOut]:
    rows = session.scalars(select(ImportRow).order_by(ImportRow.id.desc()).limit(100))
    return [ImportHistoryOut.model_validate(row, from_attributes=True) for row in rows]
