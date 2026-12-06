from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RestaurantCreate(BaseModel):
    name: str
    slug: str
    description: str | None = None


class RestaurantResponse(RestaurantCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)


class CategoryCreate(BaseModel):
    name: str
    restaurant_id: int


class CategoryUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class CategoryResponse(CategoryCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)


class ProductCreate(BaseModel):
    name: str
    description: str | None = None
    price: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=2
    )
    category_id: int
    image_url: str | None = None


class ProductResponse(ProductCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)


class CategoryWithProducts(BaseModel):
    id: int
    name: str
    products: list[ProductResponse]
    model_config = ConfigDict(from_attributes=True)


class RestaurantMenuResponse(BaseModel):
    id: int
    name: str
    slug: str
    description: str | None
    categories: list[CategoryWithProducts]
    model_config = ConfigDict(from_attributes=True)


class ProductUpdate(BaseModel):
    name: str | None = None
    category_id: int | None = Field(default=None, gt=0)
    description: str | None = None
    price: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=10,
        decimal_places=2
    )
    image_url: str | None = None


class RestaurantTableCreate(BaseModel):
    table_number: int = Field(gt=0)


class RestaurantTableResponse(BaseModel):
    id: int
    restaurant_id: int
    table_number: int
    qr_token: UUID
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class TableContextResponse(BaseModel):
    restaurant_id: int
    table_number: int


class OrderItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(gt=0, strict=True)
    quantity: int = Field(ge=1, le=99, strict=True)


class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    qr_token: UUID
    items: list[OrderItemCreate] = Field(
        min_length=1,
        max_length=50
    )


class OrderItemResponse(BaseModel):
    id: int
    product_id: int | None
    product_name: str
    quantity: int
    unit_price: Decimal

    model_config = ConfigDict(from_attributes=True)


from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RestaurantCreate(BaseModel):
    name: str
    slug: str
    description: str | None = None


class RestaurantResponse(RestaurantCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)


class CategoryCreate(BaseModel):
    name: str
    restaurant_id: int


class CategoryUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class CategoryResponse(CategoryCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)


class ProductCreate(BaseModel):
    name: str
    description: str | None = None
    price: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=2
    )
    category_id: int
    image_url: str | None = None


class ProductResponse(ProductCreate):
    id: int
    is_available: bool

    model_config = ConfigDict(from_attributes=True)


class CategoryWithProducts(BaseModel):
    id: int
    name: str
    products: list[ProductResponse]

    model_config = ConfigDict(from_attributes=True)


class RestaurantMenuResponse(BaseModel):
    id: int
    name: str
    slug: str
    description: str | None
    categories: list[CategoryWithProducts]

    model_config = ConfigDict(from_attributes=True)


class ProductUpdate(BaseModel):
    name: str | None = None
    category_id: int | None = Field(default=None, gt=0)
    description: str | None = None
    price: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=10,
        decimal_places=2
    )
    image_url: str | None = None


class ProductAvailabilityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_available: bool = Field(strict=True)


class RestaurantTableCreate(BaseModel):
    table_number: int = Field(gt=0)


class RestaurantTableResponse(BaseModel):
    id: int
    restaurant_id: int
    table_number: int
    qr_token: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TableContextResponse(BaseModel):
    restaurant_id: int
    table_number: int


class OrderItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(gt=0, strict=True)
    quantity: int = Field(ge=1, le=99, strict=True)


class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    qr_token: UUID
    items: list[OrderItemCreate] = Field(
        min_length=1,
        max_length=50
    )


class OrderItemResponse(BaseModel):
    id: int
    product_id: int | None
    product_name: str
    quantity: int
    unit_price: Decimal

    model_config = ConfigDict(from_attributes=True)


class OrderResponse(BaseModel):
    id: int
    restaurant_id: int
    table_id: int | None
    table_number: int
    status: str
    total_price: Decimal
    created_at: datetime
    items: list[OrderItemResponse]

    model_config = ConfigDict(from_attributes=True)


class OrderCreatedResponse(OrderResponse):
    tracking_token: UUID


class OrderTrackingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tracking_token: UUID