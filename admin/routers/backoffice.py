import asyncio
from collections import Counter
from datetime import datetime, timezone
from time import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError

from admin.dependencies import DB, audit_details, require_access
from admin.routers.auth import hasher
from admin.services import products
from core.config import settings
from core.models import EmailDelivery, Notification, Administrator, AdminSession, AuditEvent, Customer, CustomerOrder, CustomerSession, Order, Organization, Product

router = APIRouter()


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)


StaffRole = Literal["catalog", "sales", "analyst"]


class NewStaff(Input):
    username: str = Field(pattern=r"^[a-z0-9_-]{3,40}$")
    password: SecretStr = Field(min_length=12, max_length=128)
    role: StaffRole


class EditStaff(Input):
    role: StaffRole
    enabled: bool
    password: SecretStr | None = Field(default=None, min_length=12, max_length=128)


def staff_view(admin):
    return dict(id=admin.id, username=admin.username, role=admin.role, enabled=admin.enabled)


@router.get("/staff", dependencies=[Depends(require_access("staff"))])
async def staff(db: DB):
    return [staff_view(a) for a in await db.scalars(select(Administrator).order_by(Administrator.id))]


@router.post("/staff", status_code=201, dependencies=[Depends(require_access("staff"))])
async def create_staff(data: NewStaff, db: DB):
    admin = Administrator(username=data.username, role=data.role, enabled=True,
                          password_hash=await asyncio.to_thread(hasher.hash, data.password.get_secret_value()))
    db.add(admin)
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(409, "Логин уже занят") from None
    audit_details(db, {"staff_id":admin.id, "role":admin.role})
    return staff_view(admin)


@router.patch("/staff/{number}", dependencies=[Depends(require_access("staff"))])
async def edit_staff(number: int, data: EditStaff, db: DB):
    row = await db.get(Administrator,number,with_for_update=True)
    if not row:
        raise HTTPException(404,"Сотрудник не найден")
    if row.role == "owner" or row.id == 1:
        raise HTTPException(409,"Основной владелец защищён от изменения")
    row.role, row.enabled = data.role, data.enabled
    if data.password:
        row.password_hash = await asyncio.to_thread(hasher.hash, data.password.get_secret_value())
    await db.execute(delete(AdminSession).where(AdminSession.admin_id == number))
    audit_details(db, {"staff_id":number,"role":row.role,"enabled":row.enabled,"password_changed":bool(data.password)})
    return staff_view(row)


@router.get("/audit", dependencies=[Depends(require_access("audit"))])
async def audit(db: DB, before: int | None = Query(None,ge=1)):
    stmt = select(AuditEvent).order_by(AuditEvent.id.desc()).limit(100)
    if before:
        stmt = stmt.where(AuditEvent.id < before)
    return [dict(id=r.id, username=r.username, created=r.created, action=r.action, path=r.path, details=r.details)
            for r in await db.scalars(stmt)]


@router.get("/dashboard", dependencies=[Depends(require_access("dashboard"))])
async def dashboard(db: DB, days: int = Query(30,ge=1,le=90)):
    if days not in (7,30,90):
        raise HTTPException(422,"Выберите 7, 30 или 90 дней")
    end = int(time()) // 86400 * 86400
    start = end - (days-1)*86400
    dates = {d:dict(date=datetime.fromtimestamp(d,timezone.utc).strftime("%Y-%m-%d"), orders=0,total=0)
             for d in range(start,end+1,86400)}
    counts = Counter()
    best = Counter()
    revenue = 0
    rows = await db.stream(select(Order.created, Order.status, Order.total, Order.lines)
                           .where(Order.created>=start,Order.created<end+86400))
    async for created,status,total,lines in rows:
        day = dates[created//86400*86400]
        day["orders"] += 1
        counts[status] += 1
        if status=="completed":
            revenue += total
            day["total"] += total
            for line in lines:
                best[(line["sku"],line["name"])] += line["quantity"]
    return dict(days=list(dates.values()), counts=counts, revenue=revenue,
        average=revenue//counts["completed"] if counts["completed"] else 0,
        top=[dict(sku=sku,name=name,quantity=n) for (sku,name),n in best.most_common(10)])


def customer_view(row, org, count):
    return dict(id=row.id, email=row.email, name=row.name, phone=row.phone,
                blocked=row.blocked, organization=org.details["name"] if org else None, orders=count)


@router.get("/customers", dependencies=[Depends(require_access("customers"))])
async def customers(db: DB, search: str = Query("",max_length=120), before: int | None = Query(None,ge=1)):
    count = select(func.count(CustomerOrder.order_id)).where(CustomerOrder.customer_id==Customer.id).scalar_subquery()
    stmt = select(Customer,Organization,count).outerjoin(Organization,Organization.customer_id==Customer.id).order_by(Customer.id.desc()).limit(100)
    if search.strip():
        q=search.strip()
        stmt=stmt.where(or_(Customer.email.icontains(q,autoescape=True),
                           Customer.name.icontains(q,autoescape=True), Customer.phone.contains(q,autoescape=True)))
    if before:
        stmt=stmt.where(Customer.id<before)
    return [customer_view(*r) for r in await db.execute(stmt)]


class Block(Input):
    blocked: bool


@router.patch("/customers/{number}", dependencies=[Depends(require_access("customers"))])
async def block(number: int, data: Block, db: DB):
    row = await db.get(Customer,number,with_for_update=True)
    if not row:
        raise HTTPException(404,"Покупатель не найден")
    row.blocked=data.blocked
    if data.blocked:
        await db.execute(delete(CustomerSession).where(CustomerSession.customer_id==number))
    audit_details(db, {"customer_id":number,"blocked":data.blocked})
    return {"id":number,"blocked":data.blocked}


def warehouse_rows(item):
    rows = item.variants or [item]
    return [dict(id=item.id, version=item.version, sku=item.sku,name=item.name,
                 variant=getattr(r,"key",None), size=getattr(r,"size",""),
                 color=getattr(r,"color",""), height=getattr(r,"height",""),
                 stock=r.stock,reserved=r.reserved,free=r.stock-r.reserved) for r in rows]


@router.get("/warehouse",dependencies=[Depends(require_access("warehouse"))])
async def warehouse(db: DB, search: str = Query("",max_length=120),
                    threshold: int = Query(5,ge=0,le=999999999),
                    filter: Literal["all","low","empty","reserved"]="all",
                    before: int | None = Query(None,ge=1)):
    stmt=select(Product).where(~Product.archived).order_by(Product.id.desc()).limit(100)
    if search.strip():
        stmt=stmt.where(or_(Product.name.icontains(search.strip(),autoescape=True),
                            Product.sku.icontains(search.strip(),autoescape=True)))
    if before:
        stmt=stmt.where(Product.id<before)
    items=list(await db.scalars(stmt))
    rows=[row for item in items for row in warehouse_rows(item)]
    if filter!="all":
        rows=[r for r in rows if (filter=="low" and 0<r["free"]<=threshold)
              or (filter=="empty" and r["free"]==0) or (filter=="reserved" and r["reserved"]>0)]
    return dict(rows=rows, next=items[-1].id if len(items)==100 else None)


class Adjustment(Input):
    version: int = Field(ge=1)
    variant: str | None = Field(default=None,pattern=r"^[a-f0-9]{32}$")
    stock: int = Field(ge=0,le=999999999)
    reason: str = Field(min_length=2,max_length=200)


@router.patch("/warehouse/{number}",dependencies=[Depends(require_access("warehouse"))])
async def adjust(number: int,data: Adjustment,db: DB):
    item=await products.read(db,number,data.version)
    if item.archived:
        raise HTTPException(409,"Товар в архиве")
    row=next((v for v in item.variants if v.key==data.variant),None) if item.variants else item if data.variant is None else None
    if row is None:
        raise HTTPException(409,"Вариант недоступен")
    if data.stock<row.reserved:
        raise HTTPException(409,"Остаток не может быть меньше резерва")
    total=item.stock-row.stock+data.stock
    if total>999999999:
        raise HTTPException(422,"Превышен общий остаток")
    old=row.stock
    row.stock=data.stock
    item.stock=total
    item.version+=1
    await products.persist(db,item)
    audit_details(db,{"product_id":number,"variant":data.variant,"before":old,"after":data.stock,"reason":data.reason})
    return warehouse_rows(item)


@router.get("/notifications", dependencies=[Depends(require_access("notifications"))])
async def notification_status(db: DB):
    counts = dict((await db.execute(select(EmailDelivery.state, func.count()).group_by(EmailDelivery.state))).all())
    pending, oldest = (await db.execute(select(func.count(Notification.id), func.min(Notification.created)))).one()
    rows = await db.scalars(select(EmailDelivery).order_by(EmailDelivery.updated.desc(), EmailDelivery.id).limit(50))
    return dict(
        email_enabled=settings.email_enabled, redis_configured=bool(settings.redis_url),
        rabbitmq_configured=bool(settings.amqp_url), outbox_pending=pending, outbox_oldest=oldest,
        counts=counts, recent=[dict(id=r.id, topic=r.topic, state=r.state, attempts=r.attempts,
                                    updated=r.updated, error=r.error) for r in rows],
    )
