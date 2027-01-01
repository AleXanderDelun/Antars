from typing import Literal

from fastapi import APIRouter
from sqlalchemy import select

from core.crud import business, orders
from core.documents import document
from core.models import BusinessRequest, Organization
from core.schemas.business import OrganizationData, RequestData, Version
from store.routers.account import DB, Auth, identify

router = APIRouter(prefix="/business")


@router.get("")
async def profile(db: DB, auth: Auth = None):
    user = await identify(db, auth)
    org = await db.get(Organization, user.id)
    rows = await db.scalars(select(BusinessRequest).where(
        BusinessRequest.customer_id == user.id).order_by(BusinessRequest.id.desc()).limit(100))
    return dict(organization=business.organization_view(org),
                requests=[await business.request_view(db,r) for r in rows])


@router.put("/organization")
async def organization(data: OrganizationData, db: DB, auth: Auth = None):
    user = await identify(db, auth)
    org = await db.get(Organization, user.id, with_for_update=True)
    details = data.model_dump(exclude={"version"})
    if org is None and data.version == 0:
        org = Organization(customer_id=user.id, details=details, version=1, verified=False)
        db.add(org)
    elif org is None or org.version != data.version:
        orders.conflict("Реквизиты изменились, обновите страницу")
    elif org.details != details:
        org.details = details
        org.verified = False
        org.version += 1
    await orders.flush(db)
    return business.organization_view(org)


@router.post("/requests", status_code=201)
async def create(data: RequestData, db: DB, auth: Auth = None):
    user = await identify(db, auth)
    return await business.request_view(db, await business.create(db,user,data))


@router.post("/requests/{number}/accept")
async def accept(number: int, data: Version, db: DB, auth: Auth = None):
    user = await identify(db, auth)
    row = await business.get_request(db,number,user.id,lock=True)
    return await business.request_view(db,await business.accept(db,row,data.version))


@router.post("/requests/{number}/decline")
async def decline(number: int, data: Version, db: DB, auth: Auth = None):
    user = await identify(db, auth)
    row = await business.get_request(db,number,user.id,lock=True)
    return await business.request_view(db,await business.reject(db,row,data.version))


@router.post("/requests/{number}/repeat", status_code=201)
async def repeat(number: int, db: DB, auth: Auth = None):
    user = await identify(db, auth)
    row = await business.get_request(db,number,user.id)
    data = RequestData(method=row.method,address=row.address,comment=row.comment,
        lines=[{k:l[k] for k in ("product_id","variant","quantity")} for l in row.lines])
    return await business.request_view(db,await business.create(db,user,data))


@router.get("/requests/{number}/{kind}.pdf")
async def pdf(number: int, kind: Literal["offer","invoice"], db: DB, auth: Auth = None):
    user = await identify(db, auth)
    return await document(db, await business.get_request(db,number,user.id), kind)
