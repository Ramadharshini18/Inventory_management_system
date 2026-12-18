from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db, get_low_stock_threshold
from app.models import Product, User
from app.schemas import LowStockResponse
from app.services import serialize_low_stock_product

router = APIRouter(prefix="/api/stock", tags=["Module 3: Low Stock Products"])


@router.get("/low", response_model=LowStockResponse)
def list_low_stock_products(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    threshold = get_low_stock_threshold(db)

    products = db.scalars(
        select(Product)
        .where(Product.quantity <= threshold)
        .order_by(Product.quantity.asc(), Product.display_order.asc(), Product.id.asc())
    ).all()

    serialized = [serialize_low_stock_product(p, threshold) for p in products]
    out_of_stock_count = sum(1 for p in serialized if p.quantity == 0)

    return LowStockResponse(
        threshold=threshold,
        count=len(serialized),
        out_of_stock_count=out_of_stock_count,
        products=serialized,
    )
