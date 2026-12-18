from decimal import Decimal
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Product, Sale
from app.schemas import LowStockProductOut, ProductOut, SellingStatItem


def compute_product_status(quantity: int, threshold: int) -> tuple[str, bool]:
    if quantity <= 0:
        return "Out of Stock", True
    if quantity <= threshold:
        return "Low Stock", True
    return "In Stock", False


def serialize_product(product: Product, threshold: int) -> ProductOut:
    status_label, is_low = compute_product_status(product.quantity, threshold)
    price_val = float(product.price)
    return ProductOut(
        id=product.id,
        display_order=product.display_order,
        sku=product.sku,
        name=product.name,
        category=product.category,
        price=round(price_val, 2),
        quantity=product.quantity,
        stock_value=round(price_val * product.quantity, 2),
        description=product.description,
        status=status_label,
        is_low_stock=is_low,
        updated_at=product.updated_at,
    )


def serialize_low_stock_product(product: Product, threshold: int) -> LowStockProductOut:
    base = serialize_product(product, threshold)
    return LowStockProductOut(
        **base.model_dump(),
        units_below_threshold=max(0, threshold - product.quantity),
    )


def build_selling_statistics(db: Session) -> list[SellingStatItem]:
    """Return all products with stock levels & total quantity sold, sorted descending by quantity sold."""
    rows = db.execute(
        select(
            Product,
            func.coalesce(func.sum(Sale.quantity_sold), 0).label("total_sold"),
            func.coalesce(func.sum(Sale.total_amount), Decimal("0.00")).label("total_rev"),
        )
        .outerjoin(Sale, Sale.product_id == Product.id)
        .group_by(Product.id)
        .order_by(
            func.coalesce(func.sum(Sale.quantity_sold), 0).desc(),
            Product.display_order.asc(),
            Product.id.asc(),
        )
    ).all()

    total_items = len(rows)
    items: list[SellingStatItem] = []

    for idx, (product, total_sold, total_rev) in enumerate(rows, start=1):
        sold_int = int(total_sold or 0)
        rev_float = round(float(total_rev or 0.0), 2)
        denom = sold_int + product.quantity
        sell_through = round((sold_int / denom) * 100, 1) if denom > 0 else 0.0

        if sold_int == 0 or (total_items >= 3 and idx > (total_items * 2) // 3):
            tier = "Low Seller"
        elif idx <= max(1, total_items // 3):
            tier = "Top Seller"
        else:
            tier = "Steady"

        items.append(
            SellingStatItem(
                product_id=product.id,
                display_order=product.display_order,
                sku=product.sku,
                name=product.name,
                category=product.category,
                price=round(float(product.price), 2),
                current_stock=product.quantity,
                quantity_sold=sold_int,
                total_revenue=rev_float,
                sell_through_pct=sell_through,
                sales_rank=idx,
                performance_tier=tier,
            )
        )

    return items
