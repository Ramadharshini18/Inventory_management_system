from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.config import settings
from app.database import get_db, get_low_stock_threshold
from app.models import Product, Sale, User
from app.schemas import CategoryBreakdownItem, DashboardOverviewResponse, RecentSaleItem
from app.services import build_selling_statistics, serialize_low_stock_product

router = APIRouter(prefix="/api/dashboard", tags=["Module 5: Dashboard"])


@router.get("/overview", response_model=DashboardOverviewResponse)
def get_dashboard_overview(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    threshold = get_low_stock_threshold(db)
    products = db.scalars(select(Product).order_by(Product.display_order.asc(), Product.id.asc())).all()

    total_products = len(products)
    total_units = sum(p.quantity for p in products)
    total_value = round(sum(float(p.price) * p.quantity for p in products), 2)

    out_of_stock_count = sum(1 for p in products if p.quantity <= 0)
    low_stock_products = [p for p in products if p.quantity <= threshold]
    low_stock_count = len(low_stock_products)
    healthy_stock_count = sum(1 for p in products if p.quantity > threshold)

    low_stock_alerts = [
        serialize_low_stock_product(p, threshold)
        for p in sorted(low_stock_products, key=lambda item: (item.quantity, item.display_order))[:6]
    ]

    selling_items = build_selling_statistics(db)
    total_units_sold = sum(item.quantity_sold for item in selling_items)
    total_sales_revenue = round(sum(item.total_revenue for item in selling_items), 2)

    cat_map: dict[str, dict] = defaultdict(lambda: {"count": 0, "units": 0, "value": 0.0})
    for p in products:
        entry = cat_map[p.category]
        entry["count"] += 1
        entry["units"] += p.quantity
        entry["value"] += float(p.price) * p.quantity

    category_breakdown = [
        CategoryBreakdownItem(
            category=cat,
            product_count=data["count"],
            total_units=data["units"],
            total_value=round(data["value"], 2),
        )
        for cat, data in sorted(cat_map.items(), key=lambda x: x[1]["value"], reverse=True)
    ]

    recent_sale_rows = db.execute(
        select(Sale, Product)
        .join(Product, Sale.product_id == Product.id)
        .order_by(Sale.sold_at.desc(), Sale.id.desc())
        .limit(6)
    ).all()

    recent_sales = [
        RecentSaleItem(
            sale_id=sale.id,
            product_name=product.name,
            sku=product.sku,
            quantity_sold=sale.quantity_sold,
            total_amount=round(float(sale.total_amount), 2),
            sold_at=sale.sold_at,
        )
        for sale, product in recent_sale_rows
    ]

    return DashboardOverviewResponse(
        db_backend=settings.active_db_backend,
        low_stock_threshold=threshold,
        total_products=total_products,
        total_units_in_stock=total_units,
        total_inventory_value=total_value,
        healthy_stock_count=healthy_stock_count,
        low_stock_count=low_stock_count,
        out_of_stock_count=out_of_stock_count,
        total_units_sold=total_units_sold,
        total_sales_revenue=total_sales_revenue,
        top_sellers=selling_items[:5],
        low_stock_alerts=low_stock_alerts,
        category_breakdown=category_breakdown,
        recent_sales=recent_sales,
    )
