from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db, get_low_stock_threshold
from app.models import InventorySetting, Product, User
from app.schemas import (
    AvailableStockResponse,
    PriceUpdateRequest,
    ProductCreateRequest,
    ProductOut,
    ProductUpdateRequest,
    QuantityAlterRequest,
    ThresholdResponse,
    ThresholdUpdateRequest,
)
from app.services import serialize_product

router = APIRouter(prefix="/api/update", tags=["Module 6: Update Panel"])


def _get_product_or_404(db: Session, product_id: int) -> Product:
    product = db.scalar(select(Product).where(Product.id == product_id))
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return product


def _generate_next_sku(db: Session) -> str:
    max_id = db.scalar(select(func.coalesce(func.max(Product.id), 0))) or 0
    candidate_num = 100 + int(max_id) + 1
    while db.scalar(select(Product.id).where(Product.sku == f"SKU-{candidate_num}")):
        candidate_num += 1
    return f"SKU-{candidate_num}"


@router.get("/overview", response_model=AvailableStockResponse)
def get_update_panel_overview(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    threshold = get_low_stock_threshold(db)
    products = db.scalars(
        select(Product).order_by(Product.display_order.asc(), Product.id.asc())
    ).all()
    serialized = [serialize_product(p, threshold) for p in products]
    return AvailableStockResponse(
        threshold=threshold,
        total_items=len(serialized),
        total_units=sum(p.quantity for p in serialized),
        total_inventory_value=round(sum(p.stock_value for p in serialized), 2),
        products=serialized,
    )


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    sku = (payload.sku or "").strip().upper() or _generate_next_sku(db)
    existing_sku = db.scalar(select(Product).where(Product.sku == sku))
    if existing_sku:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A product with SKU '{sku}' already exists.",
        )

    display_order = payload.display_order
    if display_order is None:
        max_order = db.scalar(select(func.coalesce(func.max(Product.display_order), 0))) or 0
        display_order = int(max_order) + 1

    product = Product(
        display_order=display_order,
        sku=sku,
        name=payload.name,
        category=payload.category,
        price=payload.price,
        quantity=payload.quantity,
        description=payload.description,
    )
    db.add(product)
    db.commit()
    db.refresh(product)

    threshold = get_low_stock_threshold(db)
    return serialize_product(product, threshold)


@router.put("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int,
    payload: ProductUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    product = _get_product_or_404(db, product_id)

    if payload.sku is not None:
        new_sku = payload.sku.strip().upper()
        conflict = db.scalar(select(Product).where(Product.sku == new_sku, Product.id != product_id))
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Another product already uses SKU '{new_sku}'.",
            )
        product.sku = new_sku

    if payload.name is not None:
        product.name = payload.name.strip()
    if payload.category is not None:
        product.category = payload.category.strip()
    if payload.price is not None:
        product.price = payload.price
    if payload.quantity is not None:
        product.quantity = payload.quantity
    if payload.display_order is not None:
        product.display_order = payload.display_order
    if payload.description is not None:
        product.description = payload.description.strip()

    db.commit()
    db.refresh(product)
    threshold = get_low_stock_threshold(db)
    return serialize_product(product, threshold)


@router.patch("/products/{product_id}/price", response_model=ProductOut)
def update_product_price(
    product_id: int,
    payload: PriceUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    product = _get_product_or_404(db, product_id)
    product.price = payload.price
    db.commit()
    db.refresh(product)
    threshold = get_low_stock_threshold(db)
    return serialize_product(product, threshold)


@router.patch("/products/{product_id}/quantity", response_model=ProductOut)
def alter_product_quantity(
    product_id: int,
    payload: QuantityAlterRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    product = _get_product_or_404(db, product_id)
    if payload.mode == "set":
        if payload.value < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Stock quantity cannot be negative.",
            )
        product.quantity = payload.value
    else:
        new_qty = product.quantity + payload.value
        if new_qty < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot reduce stock below 0 (current: {product.quantity}, delta: {payload.value}).",
            )
        product.quantity = new_qty

    db.commit()
    db.refresh(product)
    threshold = get_low_stock_threshold(db)
    return serialize_product(product, threshold)


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    product = _get_product_or_404(db, product_id)
    db.delete(product)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/threshold", response_model=ThresholdResponse)
def get_threshold(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    threshold = get_low_stock_threshold(db)
    low_count = db.scalar(
        select(func.count(Product.id)).where(Product.quantity <= threshold)
    ) or 0
    return ThresholdResponse(low_stock_threshold=threshold, low_stock_count=int(low_count))


@router.put("/threshold", response_model=ThresholdResponse)
def update_threshold(
    payload: ThresholdUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    setting = db.scalar(
        select(InventorySetting).where(InventorySetting.setting_key == "low_stock_threshold")
    )
    if not setting:
        setting = InventorySetting(
            setting_key="low_stock_threshold",
            setting_value=str(payload.low_stock_threshold),
        )
        db.add(setting)
    else:
        setting.setting_value = str(payload.low_stock_threshold)

    db.commit()
    low_count = db.scalar(
        select(func.count(Product.id)).where(Product.quantity <= payload.low_stock_threshold)
    ) or 0
    return ThresholdResponse(
        low_stock_threshold=payload.low_stock_threshold,
        low_stock_count=int(low_count),
    )
