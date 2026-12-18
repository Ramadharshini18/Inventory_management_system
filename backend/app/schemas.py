from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


# --- Module 1: Login ---
class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=150)
    password: str = Field(..., min_length=6, max_length=128)


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- Shared Product & Stock Schemas ---
class ProductOut(BaseModel):
    id: int
    display_order: int
    sku: str
    name: str
    category: str
    price: float
    quantity: int
    stock_value: float
    description: str
    status: Literal["In Stock", "Low Stock", "Out of Stock"]
    is_low_stock: bool
    updated_at: datetime


class AvailableStockResponse(BaseModel):
    threshold: int
    total_items: int
    total_units: int
    total_inventory_value: float
    products: list[ProductOut]


# --- Module 3: Low Stock ---
class LowStockProductOut(ProductOut):
    units_below_threshold: int


class LowStockResponse(BaseModel):
    threshold: int
    count: int
    out_of_stock_count: int
    products: list[LowStockProductOut]


# --- Module 4: Stock Levels & Selling Statistics ---
class SellingStatItem(BaseModel):
    product_id: int
    display_order: int
    sku: str
    name: str
    category: str
    price: float
    current_stock: int
    quantity_sold: int
    total_revenue: float
    sell_through_pct: float
    sales_rank: int
    performance_tier: Literal["Top Seller", "Steady", "Low Seller"]


class SellingStatisticsResponse(BaseModel):
    total_units_sold: int
    total_revenue: float
    highest_selling_product: Optional[str] = None
    lowest_selling_product: Optional[str] = None
    items: list[SellingStatItem]


class RecordSaleRequest(BaseModel):
    product_id: int
    quantity_sold: int = Field(..., gt=0, le=100000)
    note: str = Field(default="", max_length=255)


class RecordSaleResponse(BaseModel):
    sale_id: int
    product_id: int
    product_name: str
    quantity_sold: int
    unit_price: float
    total_amount: float
    remaining_stock: int
    sold_at: datetime


# --- Module 5: Dashboard ---
class RecentSaleItem(BaseModel):
    sale_id: int
    product_name: str
    sku: str
    quantity_sold: int
    total_amount: float
    sold_at: datetime


class CategoryBreakdownItem(BaseModel):
    category: str
    product_count: int
    total_units: int
    total_value: float


class DashboardOverviewResponse(BaseModel):
    db_backend: str
    low_stock_threshold: int
    total_products: int
    total_units_in_stock: int
    total_inventory_value: float
    healthy_stock_count: int
    low_stock_count: int
    out_of_stock_count: int
    total_units_sold: int
    total_sales_revenue: float
    top_sellers: list[SellingStatItem]
    low_stock_alerts: list[LowStockProductOut]
    category_breakdown: list[CategoryBreakdownItem]
    recent_sales: list[RecentSaleItem]


# --- Module 6: Update Panel ---
class ProductCreateRequest(BaseModel):
    sku: Optional[str] = Field(default=None, max_length=64)
    name: str = Field(..., min_length=1, max_length=200)
    category: str = Field(default="General", min_length=1, max_length=120)
    price: Decimal = Field(..., ge=Decimal("0.00"), le=Decimal("9999999.99"))
    quantity: int = Field(default=0, ge=0, le=1000000)
    display_order: Optional[int] = Field(default=None, ge=1)
    description: str = Field(default="", max_length=500)

    @field_validator("name", "category", "description", mode="before")
    @classmethod
    def strip_text(cls, v):
        return v.strip() if isinstance(v, str) else v


class ProductUpdateRequest(BaseModel):
    sku: Optional[str] = Field(default=None, min_length=1, max_length=64)
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    category: Optional[str] = Field(default=None, min_length=1, max_length=120)
    price: Optional[Decimal] = Field(default=None, ge=Decimal("0.00"), le=Decimal("9999999.99"))
    quantity: Optional[int] = Field(default=None, ge=0, le=1000000)
    display_order: Optional[int] = Field(default=None, ge=1)
    description: Optional[str] = Field(default=None, max_length=500)


class PriceUpdateRequest(BaseModel):
    price: Decimal = Field(..., ge=Decimal("0.00"), le=Decimal("9999999.99"))


class QuantityAlterRequest(BaseModel):
    mode: Literal["set", "delta"] = "set"
    value: int = Field(..., ge=-1000000, le=1000000)


class ThresholdUpdateRequest(BaseModel):
    low_stock_threshold: int = Field(..., ge=0, le=100000)


class ThresholdResponse(BaseModel):
    low_stock_threshold: int
    low_stock_count: int
