from decimal import Decimal

from fastapi import (APIRouter, BackgroundTasks, Depends, HTTPException,
                     Query, status)
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, require_roles
from app.db.database import get_db
from app.db.models import (Order, OrderItem, OrderStatus, Product, User,
                           UserRole)
from app.schemas.order import OrderCreate, OrderOut, OrderStatusUpdate
from app.services.email import order_confirmation_email, order_status_email
from app.services.notification import create_notification, push_notification_sync

router = APIRouter(prefix="/orders", tags=["orders"])

admin_or_staff = require_roles(UserRole.admin, UserRole.staff)


@router.post("", response_model=OrderOut, status_code=201)
def create_order(
    data: OrderCreate,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Create an order transactionally: validate stock, decrement it,
    snapshot prices, then notify + email in the background."""
    order = Order(user_id=user.id, status=OrderStatus.pending)
    db.add(order)
    total = Decimal("0.00")

    for item in data.items:
        # with_for_update() row-locks on PostgreSQL/MySQL to prevent
        # overselling under concurrency (SQLite ignores it)
        product = db.execute(
            select(Product).where(Product.id == item.product_id).with_for_update()
        ).scalar_one_or_none()

        if not product or not product.is_active:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                f"Product {item.product_id} not found")
        if product.stock < item.quantity:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"Insufficient stock for '{product.name}' "
                                f"(available: {product.stock})")

        product.stock -= item.quantity
        line_total = product.price * item.quantity
        total += line_total
        order.items.append(OrderItem(
            product_id=product.id,
            quantity=item.quantity,
            unit_price=product.price,  # snapshot — price changes won't affect history
        ))

    order.total = total
    notif = create_notification(
        db, user.id, "Order placed",
        f"Your order totalling {total} has been received.",
    )
    db.commit()
    db.refresh(order)

    background.add_task(order_confirmation_email, user.email,
                        user.full_name, order.id, str(total))
    background.add_task(push_notification_sync, user.id, {
        "id": notif.id, "title": notif.title, "message": notif.message,
        "created_at": notif.created_at,
    })
    return order


@router.get("/my", response_model=list[OrderOut])
def my_orders(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return db.scalars(
        select(Order)
        .where(Order.user_id == user.id)           # scoped server-side — prevents IDOR
        .options(selectinload(Order.items))        # avoids N+1 queries
        .order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()


@router.get("/{order_id}", response_model=OrderOut)
def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    order = db.scalar(
        select(Order).where(Order.id == order_id).options(selectinload(Order.items))
    )
    if not order:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    # Customers may only see their own orders; staff/admin can see all
    if user.role == UserRole.customer and order.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    return order


@router.get("", response_model=list[OrderOut])
def all_orders(
    db: Session = Depends(get_db),
    _: User = Depends(admin_or_staff),
    status_filter: OrderStatus | None = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    query = select(Order).options(selectinload(Order.items))
    if status_filter:
        query = query.where(Order.status == status_filter)
    return db.scalars(
        query.order_by(Order.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()


ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.pending: {OrderStatus.paid, OrderStatus.cancelled},
    OrderStatus.paid: {OrderStatus.shipped, OrderStatus.cancelled},
    OrderStatus.shipped: {OrderStatus.delivered},
    OrderStatus.delivered: set(),
    OrderStatus.cancelled: set(),
}


@router.patch("/{order_id}/status", response_model=OrderOut)
def update_status(
    order_id: int,
    data: OrderStatusUpdate,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(admin_or_staff),
):
    order = db.scalar(
        select(Order).where(Order.id == order_id)
        .options(selectinload(Order.items), selectinload(Order.user))
    )
    if not order:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    if data.status not in ALLOWED_TRANSITIONS[order.status]:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Cannot move order from {order.status.value} "
                            f"to {data.status.value}")

    # Return stock on cancellation
    if data.status == OrderStatus.cancelled:
        for item in order.items:
            product = db.get(Product, item.product_id)
            if product:
                product.stock += item.quantity

    order.status = data.status
    notif = create_notification(
        db, order.user_id, "Order update",
        f"Your order #{order.id} is now {data.status.value}.",
    )
    db.commit()
    db.refresh(order)

    background.add_task(order_status_email, order.user.email,
                        order.user.full_name, order.id, data.status.value)
    background.add_task(push_notification_sync, order.user_id, {
        "id": notif.id, "title": notif.title, "message": notif.message,
        "created_at": notif.created_at,
    })
    return order
