from decimal import Decimal
from io import BytesIO
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from auth import get_current_user, require_restaurant_access
from database import get_db, test_connection
from models import Category, Product, Restaurant, RestaurantAdmin, RestaurantTable, Order, OrderItem
from schemas import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    ProductCreate,
    ProductResponse,
    ProductUpdate,
    RestaurantCreate,
    RestaurantMenuResponse,
    RestaurantResponse,
    RestaurantTableCreate,
    RestaurantTableResponse,
    TableContextResponse,
    OrderCreate,
    OrderResponse,
)
from storage import BUCKET_NAME, supabase

app = FastAPI(title="Dineria API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "https://dineria-frontend.onrender.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {"message": "Welcome to Dineria API!"}


@app.get("/api/health")
def health_check():
    return {"status": "ok", "application": "Dineria"}


@app.get("/api/database-test")
def database_test(user=Depends(get_current_user)):
    try:
        result = test_connection()
        return {"status": "connected", "database": "Supabase PostgreSQL", "result": result}
    except Exception:
        return {"status": "error", "message": "Database connection failed"}


@app.post("/api/restaurants", response_model=RestaurantResponse, status_code=201)
def create_restaurant(
    restaurant: RestaurantCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    new_restaurant = Restaurant(
        name=restaurant.name,
        slug=restaurant.slug,
        description=restaurant.description,
    )
    try:
        db.add(new_restaurant)
        db.flush()
        db.add(RestaurantAdmin(restaurant_id=new_restaurant.id, user_id=UUID(str(user.id))))
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Slug restorana već postoji.") from error
    db.refresh(new_restaurant)
    return new_restaurant


@app.post("/api/categories", response_model=CategoryResponse, status_code=201)
def create_category(
    category: CategoryCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    restaurant = db.get(Restaurant, category.restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    require_restaurant_access(restaurant.id, user, db)

    new_category = Category(name=category.name, restaurant_id=restaurant.id)
    db.add(new_category)
    db.commit()
    db.refresh(new_category)
    return new_category


@app.post("/api/products", response_model=ProductResponse, status_code=201)
def create_product(
    product: ProductCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    category = db.get(Category, product.category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    require_restaurant_access(category.restaurant_id, user, db)

    new_product = Product(
        name=product.name,
        description=product.description,
        price=product.price,
        category_id=category.id,
    )
    db.add(new_product)
    db.commit()
    db.refresh(new_product)
    return new_product


@app.get("/api/restaurants/{slug}/menu", response_model=RestaurantMenuResponse)
def get_restaurant_menu(slug: str, db: Session = Depends(get_db)):
    statement = (
        select(Restaurant)
        .where(Restaurant.slug == slug)
        .options(selectinload(Restaurant.categories).selectinload(Category.products))
    )
    restaurant = db.scalar(statement)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return restaurant


@app.patch("/api/products/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: int,
    product: ProductUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    existing_product = db.get(Product, product_id)
    if existing_product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    current_category = db.get(Category, existing_product.category_id)
    require_restaurant_access(current_category.restaurant_id, user, db)

    update_data = product.model_dump(exclude_unset=True)
    if "image_url" in update_data:
        raise HTTPException(status_code=422, detail="Fotografije mijenjaj putem image upload endpointa.")

    if "category_id" in update_data:
        new_category_id = update_data["category_id"]
        if new_category_id is None:
            raise HTTPException(status_code=422, detail="Category ID cannot be null")
        new_category = db.get(Category, new_category_id)
        if new_category is None:
            raise HTTPException(status_code=404, detail="Category not found")
        if new_category.restaurant_id != current_category.restaurant_id:
            raise HTTPException(status_code=400, detail="Category belongs to another restaurant")
        require_restaurant_access(new_category.restaurant_id, user, db)

    for field, value in update_data.items():
        setattr(existing_product, field, value)

    db.commit()
    db.refresh(existing_product)
    return existing_product


@app.delete("/api/products/{product_id}", status_code=204)
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    existing_product = db.get(Product, product_id)
    if existing_product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    category = db.get(Category, existing_product.category_id)
    require_restaurant_access(category.restaurant_id, user, db)
    db.delete(existing_product)
    db.commit()


MAX_IMAGE_SIZE = 5 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
}


@app.post("/api/products/{product_id}/image", response_model=ProductResponse)
async def upload_product_image(
    product_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    category = db.get(Category, product.category_id)
    require_restaurant_access(category.restaurant_id, user, db)

    image_bytes = await file.read(MAX_IMAGE_SIZE + 1)
    if len(image_bytes) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=413, detail="Image must be smaller than 5 MB")

    try:
        with Image.open(BytesIO(image_bytes)) as image:
            image_format = image.format
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail="Invalid image file") from error

    if image_format not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="Only JPEG, PNG and WEBP are allowed")

    content_type, extension = ALLOWED_IMAGE_TYPES[image_format]
    file_path = (
        f"restaurants/{category.restaurant_id}/"
        f"products/{product.id}/{uuid4().hex}.{extension}"
    )

    try:
        supabase.storage.from_(BUCKET_NAME).upload(
            path=file_path,
            file=image_bytes,
            file_options={"content-type": content_type, "upsert": "false"},
        )
        image_url = supabase.storage.from_(BUCKET_NAME).get_public_url(file_path)
    except Exception as error:
        raise HTTPException(status_code=502, detail="Image upload failed") from error

    product.image_url = image_url
    db.commit()
    db.refresh(product)
    return product


@app.patch("/api/categories/{category_id}", response_model=CategoryResponse)
def update_category(
    category_id: int,
    category_data: CategoryUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    require_restaurant_access(category.restaurant_id, user, db)

    category.name = category_data.name.strip()
    if not category.name:
        raise HTTPException(status_code=422, detail="Category name cannot be empty")
    db.commit()
    db.refresh(category)
    return category


@app.delete("/api/categories/{category_id}")
def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    require_restaurant_access(category.restaurant_id, user, db)

    if category.products:
        raise HTTPException(status_code=409, detail="Cannot delete a category that contains products")
    db.delete(category)
    db.commit()
    return {"message": "Category deleted successfully"}



@app.get("/api/my/restaurants", response_model=list[RestaurantResponse])
def get_my_restaurants(
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    statement = (
        select(Restaurant)
        .join(
            RestaurantAdmin,
            RestaurantAdmin.restaurant_id == Restaurant.id
        )
        .where(RestaurantAdmin.user_id == UUID(str(user.id)))
        .order_by(Restaurant.id)
    )

    restaurants = db.scalars(statement).all()

    return restaurants

# Zajednicka logika za brisanje restorana i korisnickog racuna.
# Storage i PostgreSQL nisu jedna transakcija; ako DB commit ne uspije,
# prethodno obrisane fotografije nije moguce automatski vratiti.
def _list_storage_entries(bucket, folder_path):
    entries = []
    offset = 0
    page_size = 100

    while True:
        page = bucket.list(folder_path, {"limit": page_size, "offset": offset})
        if not isinstance(page, list):
            raise RuntimeError("Storage nije vratio ocekivani popis datoteka.")
        entries.extend(page)
        if len(page) < page_size:
            break
        offset += page_size

    return entries


def _remove_restaurant_images(restaurant_id):
    bucket = supabase.storage.from_(BUCKET_NAME)
    folder_path = f"restaurants/{restaurant_id}/products"
    paths = []

    for product_folder in _list_storage_entries(bucket, folder_path):
        # Supabase Storage oznacava mape s id=None.
        if product_folder.get("id") is not None:
            raise RuntimeError("Neocekivana datoteka u mapi proizvoda.")
        product_path = f"{folder_path}/{product_folder['name']}"
        for entry in _list_storage_entries(bucket, product_path):
            if entry.get("id") is None:
                raise RuntimeError("Neocekivana podmapa u mapi fotografija.")
            paths.append(f"{product_path}/{entry['name']}")

    # Manje serije kako ne bismo presli ogranicenja Storage API-ja.
    for i in range(0, len(paths), 100):
        bucket.remove(paths[i:i + 100])


def _delete_restaurant_data(restaurant, db):
    try:
        _remove_restaurant_images(restaurant.id)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Brisanje fotografija nije uspjelo. Pokusaj ponovno."
        ) from exc

    try:
        db.delete(restaurant)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Brisanje restorana iz baze nije uspjelo."
        ) from exc


@app.delete("/api/restaurants/{restaurant_id}", status_code=204)
def delete_restaurant(
    restaurant_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restoran nije pronaden.")

    require_restaurant_access(restaurant.id, user, db)

    # Ako postoji vise administratora, nemamo model vlasnistva
    # koji bi dopustio jednom administratoru brisanje za sve.
    admin_count = db.scalar(
        select(func.count()).select_from(RestaurantAdmin).where(
            RestaurantAdmin.restaurant_id == restaurant_id
        )
    )
    if admin_count != 1:
        raise HTTPException(
            status_code=409,
            detail="Restoran ima vise administratora ili nema valjanog administratora."
        )

    _delete_restaurant_data(restaurant, db)


@app.delete("/api/me", status_code=204)
def delete_my_account(
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    user_id = UUID(str(user.id))
    restaurant_ids = db.scalars(
        select(RestaurantAdmin.restaurant_id)
        .where(RestaurantAdmin.user_id == user_id)
        .order_by(RestaurantAdmin.restaurant_id)
    ).all()
    restaurant_ids = list(dict.fromkeys(restaurant_ids))

    # Sve provjere prije prvog brisanja: nema djelomicnog brisanja
    # zbog poznatog sukoba s drugim administratorima.
    for restaurant_id in restaurant_ids:
        admin_count = db.scalar(
            select(func.count()).select_from(RestaurantAdmin).where(
                RestaurantAdmin.restaurant_id == restaurant_id
            )
        )
        if admin_count != 1:
            raise HTTPException(
                status_code=409,
                detail="Jedan od restorana ima vise administratora. Brisanje racuna je blokirano."
            )

    for restaurant_id in restaurant_ids:
        restaurant = db.get(Restaurant, restaurant_id)
        if restaurant is not None:
            _delete_restaurant_data(restaurant, db)

    # Poziv se izvrsava iskljucivo na backendu uz Supabase secret key.
    # Ako Auth brisanje padne, racun ostaje pa se zahtjev moze ponoviti.
    try:
        supabase.auth.admin.delete_user(str(user_id))
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Restorani su obrisani, ali brisanje korisnickog racuna nije uspjelo. Pokusaj ponovno."
        ) from exc


# RESTAURANT TABLES

@app.get("/api/restaurants/{restaurant_id}/tables", response_model=list[RestaurantTableResponse])
def get_restaurant_tables(
    restaurant_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restoran nije pronađen.")
    require_restaurant_access(restaurant.id, user, db)
    statement = (
        select(RestaurantTable)
        .where(RestaurantTable.restaurant_id == restaurant_id)
        .order_by(RestaurantTable.table_number)
    )
    return db.scalars(statement).all()


@app.post(
    "/api/restaurants/{restaurant_id}/tables",
    response_model=RestaurantTableResponse,
    status_code=201,
)
def create_restaurant_table(
    restaurant_id: int,
    table_data: RestaurantTableCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restoran nije pronađen.")
    require_restaurant_access(restaurant.id, user, db)

    new_table = RestaurantTable(
        restaurant_id=restaurant_id,
        table_number=table_data.table_number,
    )
    try:
        db.add(new_table)
        db.commit()
        db.refresh(new_table)
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Stol s tim brojem već postoji u restoranu.",
        ) from error
    return new_table


@app.delete("/api/tables/{table_id}", status_code=204)
def delete_restaurant_table(
    table_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    table = db.get(RestaurantTable, table_id)
    if table is None:
        raise HTTPException(status_code=404, detail="Stol nije pronađen.")
    require_restaurant_access(table.restaurant_id, user, db)
    db.delete(table)
    db.commit()


# PUBLIC TABLE CONTEXT AND ORDERS

from typing import Literal
from pydantic import BaseModel
from fastapi import Response
from schemas import OrderCreatedResponse, OrderTrackingRequest


def _resolve_table(
    slug: str,
    qr_token: UUID,
    db: Session,
    lock: bool = False
):
    statement = (
        select(RestaurantTable)
        .join(Restaurant)
        .where(
            Restaurant.slug == slug,
            RestaurantTable.qr_token == qr_token
        )
    )

    if lock:
        statement = statement.with_for_update(
            read=True,
            of=RestaurantTable
        )

    table = db.scalar(statement)

    if table is None:
        raise HTTPException(
            status_code=404,
            detail="QR kod stola nije valjan za ovaj restoran."
        )

    return table


@app.get(
    "/api/restaurants/{slug}/table-context",
    response_model=TableContextResponse
)
def get_table_context(
    slug: str,
    qr_token: UUID,
    db: Session = Depends(get_db)
):
    table = _resolve_table(slug, qr_token, db)

    return {
        "restaurant_id": table.restaurant_id,
        "table_number": table.table_number
    }


# KREIRANJE NARUDŽBE

@app.post(
    "/api/restaurants/{slug}/orders",
    response_model=OrderCreatedResponse,
    status_code=201
)
@app.post(
    "/api/restaurants/{slug}/orders",
    response_model=OrderCreatedResponse,
    status_code=201
)
def create_order(
    slug: str,
    data: OrderCreate,
    response: Response,
    db: Session = Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"

    table = _resolve_table(
        slug,
        data.qr_token,
        db,
        lock=True
    )

    quantities = {}

    for item in data.items:
        quantities[item.product_id] = (
            quantities.get(item.product_id, 0)
            + item.quantity
        )

        if quantities[item.product_id] > 99:
            raise HTTPException(
                status_code=422,
                detail="Najviše 99 komada istog proizvoda."
            )

    products = db.scalars(
        select(Product)
        .join(Category)
        .where(
            Category.restaurant_id == table.restaurant_id,
            Product.id.in_(quantities)
        )
        .order_by(Product.id)
        .with_for_update(read=True, of=Product)
    ).all()

    if len(products) != len(quantities):
        raise HTTPException(
            status_code=422,
            detail="Jedan ili više proizvoda više ne postoji u ovom restoranu."
        )

    # PROVJERA DOSTUPNOSTI

    unavailable_products = [
        product.name
        for product in products
        if not product.is_available
    ]

    if unavailable_products:
        product_names = ", ".join(
            unavailable_products
        )

        raise HTTPException(
            status_code=409,
            detail=(
                f"Sljedeći proizvodi trenutačno nisu dostupni: "
                f"{product_names}. "
                f"Uklonite ih iz košarice."
            )
        )

    # KREIRANJE NARUDŽBE

    order = Order(
        restaurant_id=table.restaurant_id,
        table_id=table.id,
        table_number=table.table_number,
        status="pending",
        total_price=Decimal("0.00"),
        tracking_token=uuid4()
    )

    for product in products:
        quantity = quantities[product.id]

        if product.price <= 0:
            raise HTTPException(
                status_code=422,
                detail="Proizvod nema valjanu cijenu."
            )

        order.items.append(
            OrderItem(
                product_id=product.id,
                product_name=product.name,
                quantity=quantity,
                unit_price=product.price
            )
        )

        order.total_price += (
            product.price * quantity
        )

    try:
        db.add(order)
        db.commit()
        db.refresh(order)

    except SQLAlchemyError as exc:
        db.rollback()

        import traceback
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail="Spremanje narudžbe nije uspjelo."
        ) from exc

    return order


# JAVNO PRAĆENJE NARUDŽBE

@app.post(
    "/api/orders/{order_id}/track",
    response_model=OrderResponse
)
def track_order(
    order_id: int,
    data: OrderTrackingRequest,
    response: Response,
    db: Session = Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"

    order = db.scalar(
        select(Order)
        .where(
            Order.id == order_id,
            Order.tracking_token == data.tracking_token
        )
        .options(selectinload(Order.items))
    )

    if order is None:
        raise HTTPException(
            status_code=404,
            detail="Narudžba nije pronađena."
        )

    return order


# DOHVAĆANJE NARUDŽBI ZA OSOBLJE

@app.get(
    "/api/restaurants/{restaurant_id}/orders",
    response_model=list[OrderResponse]
)
def get_restaurant_orders(
    restaurant_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    if db.get(Restaurant, restaurant_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Restoran nije pronađen."
        )

    require_restaurant_access(
        restaurant_id,
        user,
        db
    )

    # Dohvaćamo sve aktivne narudžbe.
    active_orders = db.scalars(
        select(Order)
        .where(
            Order.restaurant_id == restaurant_id,
            Order.status.in_([
                "pending",
                "accepted",
                "preparing",
                "ready"
            ])
        )
        .options(selectinload(Order.items))
        .order_by(Order.id.desc())
    ).all()

    # Dohvaćamo posljednjih 100 završenih narudžbi.
    finished_orders = db.scalars(
        select(Order)
        .where(
            Order.restaurant_id == restaurant_id,
            Order.status.in_([
                "served",
                "cancelled"
            ])
        )
        .options(selectinload(Order.items))
        .order_by(Order.id.desc())
        .limit(100)
    ).all()

    # Uklanjamo eventualne duplikate ako se status
    # promijenio između dva upita.
    combined = {
        order.id: order
        for order in [*active_orders, *finished_orders]
    }

    return sorted(
        combined.values(),
        key=lambda order: order.id,
        reverse=True
    )


# PROMJENA STATUSA NARUDŽBE

class OrderStatusUpdate(BaseModel):
    status: Literal[
        "pending",
        "accepted",
        "preparing",
        "ready",
        "served",
        "cancelled"
    ]


@app.patch(
    "/api/orders/{order_id}/status",
    response_model=OrderResponse
)
def update_order_status(
    order_id: int,
    data: OrderStatusUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    order = db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
    )

    if order is None:
        raise HTTPException(
            status_code=404,
            detail="Narudžba nije pronađena."
        )

    require_restaurant_access(
        order.restaurant_id,
        user,
        db
    )

    allowed_transitions = {
        "pending": ["accepted", "cancelled"],
        "accepted": ["preparing", "cancelled"],
        "preparing": ["ready", "cancelled"],
        "ready": ["served", "cancelled"],
        "served": [],
        "cancelled": []
    }

    if data.status == order.status:
        return order

    if data.status not in allowed_transitions.get(
        order.status, []
    ):
        raise HTTPException(
            status_code=409,
            detail="Nedozvoljena promjena statusa."
        )

    order.status = data.status

    try:
        db.commit()
        db.refresh(order)

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Promjena statusa nije uspjela."
        ) from exc

    return order

# PRODUCT AVAILABILITY

from schemas import ProductAvailabilityUpdate


@app.patch(
    "/api/products/{product_id}/availability",
    response_model=ProductResponse
)
def update_product_availability(
    product_id: int,
    data: ProductAvailabilityUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user)
):
    product = db.scalar(
        select(Product)
        .where(Product.id == product_id)
        .with_for_update()
    )

    if product is None:
        raise HTTPException(
            status_code=404,
            detail="Proizvod nije pronađen."
        )

    category = db.get(
        Category,
        product.category_id
    )

    require_restaurant_access(
        category.restaurant_id,
        user,
        db
    )

    product.is_available = data.is_available

    try:
        db.commit()
        db.refresh(product)

    except SQLAlchemyError as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Promjena dostupnosti proizvoda nije uspjela."
        ) from exc

    return product