from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import Product, Sale, User
from app.schemas import RecordSaleRequest, RecordSaleResponse, SellingStatisticsResponse
from app.services import build_selling_statistics

router = APIRouter(prefix="/api/statistics", tags=["Module 4: Stock Levels & Selling Statistics"])


@router.get("/selling", response_model=SellingStatisticsResponse)
def get_selling_statistics(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    items = build_selling_statistics(db)
    total_units_sold = sum(item.quantity_sold for item in items)
    total_revenue = round(sum(item.total_revenue for item in items), 2)

    highest = items[0].name if items else None
    lowest = items[-1].name if items else None

    return SellingStatisticsResponse(
        total_units_sold=total_units_sold,
        total_revenue=total_revenue,
        highest_selling_product=highest,
        lowest_selling_product=lowest,
        items=items,
    )


@router.post("/sales", response_model=RecordSaleResponse, status_code=status.HTTP_201_CREATED)
def record_sale(
    payload: RecordSaleRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    product = db.scalar(select(Product).where(Product.id == payload.product_id))
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    if payload.quantity_sold > product.quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient stock for '{product.name}'. Available: {product.quantity}.",
        )

    unit_price = Decimal(product.price)
    total_amount = (unit_price * payload.quantity_sold).quantize(Decimal("0.01"))

    product.quantity -= payload.quantity_sold
    sale = Sale(
        product_id=product.id,
        quantity_sold=payload.quantity_sold,
        unit_price=unit_price,
        total_amount=total_amount,
        note=payload.note.strip() or "Admin POS sale",
    )
    db.add(sale)
    db.commit()
    db.refresh(sale)
    db.refresh(product)

    return RecordSaleResponse(
        sale_id=sale.id,
        product_id=product.id,
        product_name=product.name,
        quantity_sold=sale.quantity_sold,
        unit_price=float(sale.unit_price),
        total_amount=float(sale.total_amount),
        remaining_stock=product.quantity,
        sold_at=sale.sold_at,
    )
