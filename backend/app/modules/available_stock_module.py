from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import asc, desc, or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db, get_low_stock_threshold
from app.models import Product, User
from app.schemas import AvailableStockResponse
from app.services import serialize_product

router = APIRouter(prefix="/api/stock", tags=["Module 2: Available Stock"])


@router.get("/available", response_model=AvailableStockResponse)
def list_available_stock(
    search: str = Query(default="", description="Filter by name, SKU, or category"),
    category: str = Query(default="All", description="Filter by category"),
    sort_by: Literal["order", "name", "quantity", "price"] = Query(default="order"),
    sort_dir: Literal["asc", "desc"] = Query(default="asc"),
    only_in_stock: bool = Query(default=False, description="When true, hide zero-quantity items"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    threshold = get_low_stock_threshold(db)

    sort_column_map = {
        "order": Product.display_order,
        "name": Product.name,
        "quantity": Product.quantity,
        "price": Product.price,
    }
    col = sort_column_map[sort_by]
    order_expr = asc(col) if sort_dir == "asc" else desc(col)

    stmt = select(Product)
    if search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Product.name.ilike(term),
                Product.sku.ilike(term),
                Product.category.ilike(term),
            )
        )
    if category and category != "All":
        stmt = stmt.where(Product.category == category)
    if only_in_stock:
        stmt = stmt.where(Product.quantity > 0)

    stmt = stmt.order_by(order_expr, Product.id.asc())
    products = db.scalars(stmt).all()

    serialized = [serialize_product(p, threshold) for p in products]
    total_units = sum(p.quantity for p in serialized)
    total_val = round(sum(p.stock_value for p in serialized), 2)

    return AvailableStockResponse(
        threshold=threshold,
        total_items=len(serialized),
        total_units=total_units,
        total_inventory_value=total_val,
        products=serialized,
    )
