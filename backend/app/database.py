from decimal import Decimal
from typing import Generator

import bcrypt
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.models import Base, InventorySetting, Product, Sale, User


def _build_engine():
    db_url = settings.sqlalchemy_database_url
    connect_args = {}
    if db_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    elif db_url.startswith("mysql") and settings.MYSQL_SSL_CA:
        connect_args["ssl_ca"] = settings.MYSQL_SSL_CA

    return create_engine(
        db_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_low_stock_threshold(db: Session) -> int:
    setting = db.scalar(
        select(InventorySetting).where(InventorySetting.setting_key == "low_stock_threshold")
    )
    if not setting:
        return settings.DEFAULT_LOW_STOCK_THRESHOLD
    try:
        return max(0, int(setting.setting_value))
    except ValueError:
        return settings.DEFAULT_LOW_STOCK_THRESHOLD


def init_db_and_seed() -> None:
    """Create database tables and seed starter inventory data if empty."""
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        # 1. Seed default low_stock_threshold = 15
        threshold_row = db.scalar(
            select(InventorySetting).where(InventorySetting.setting_key == "low_stock_threshold")
        )
        if not threshold_row:
            db.add(
                InventorySetting(
                    setting_key="low_stock_threshold",
                    setting_value=str(settings.DEFAULT_LOW_STOCK_THRESHOLD),
                )
            )

        # 2. Seed default admin user
        admin_email = "admin@inventory.com"
        existing_admin = db.scalar(select(User).where(User.email == admin_email))
        if not existing_admin:
            pw_hash = bcrypt.hashpw(b"Admin@123", bcrypt.gensalt()).decode("utf-8")
            db.add(
                User(
                    email=admin_email,
                    full_name="Inventory Admin",
                    password_hash=pw_hash,
                    role="admin",
                )
            )

        # 3. Seed products & sales only if products table is empty
        has_products = db.scalar(select(Product.id).limit(1))
        if not has_products:
            starter_products = [
                (1, "SKU-101", "Matcha Ceramic Tea Set", "Home & Kitchen", Decimal("42.50"), 48, "Handcrafted sage-glazed stoneware tea set", 124),
                (2, "SKU-102", "Rosewater Linen Notebook", "Stationery", Decimal("18.00"), 12, "Hardcover A5 journal in blush linen", 96),
                (3, "SKU-103", "Botanical Soy Candle", "Home Fragrance", Decimal("24.00"), 64, "Eucalyptus & sweet almond wax candle", 185),
                (4, "SKU-104", "Oatmeal Knit Throw Blanket", "Textiles", Decimal("58.00"), 9, "Soft organic cotton waffle weave throw", 41),
                (5, "SKU-105", "Sage Glass Water Carafe", "Home & Kitchen", Decimal("31.00"), 35, "Borosilicate bedside carafe with tumbler", 73),
                (6, "SKU-106", "Peony Silk Hair Scrunchie Pack", "Accessories", Decimal("14.50"), 5, "Set of 3 mulberry silk scrunchies", 152),
                (7, "SKU-107", "Bamboo Desk Organizer", "Workspace", Decimal("36.00"), 27, "Modular 4-compartment natural bamboo tray", 28),
                (8, "SKU-108", "Pastel Ceramic Planter Duo", "Garden & Decor", Decimal("29.00"), 15, "Matte beige & mint succulent planters", 62),
                (9, "SKU-109", "Herbal Bath Salt Jar", "Wellness", Decimal("21.00"), 0, "Chamomile and pink Himalayan mineral soak", 110),
                (10, "SKU-110", "Artisan Brass Bookmark", "Stationery", Decimal("12.00"), 82, "Minimalist leaf-shaped page marker", 14),
            ]

            for order_num, sku, name, category, price, qty, desc, initial_sold in starter_products:
                product = Product(
                    display_order=order_num,
                    sku=sku,
                    name=name,
                    category=category,
                    price=price,
                    quantity=qty,
                    description=desc,
                )
                db.add(product)
                db.flush()
                if initial_sold > 0:
                    db.add(
                        Sale(
                            product_id=product.id,
                            quantity_sold=initial_sold,
                            unit_price=price,
                            total_amount=(price * initial_sold).quantize(Decimal("0.01")),
                            note="Historical baseline sales",
                        )
                    )

        db.commit()
