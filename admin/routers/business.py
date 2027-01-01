from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from admin.dependencies import DB, require_access
from core.crud import business, orders
from core.documents import document
from core.models import BusinessRequest, Organization, Seller
from core.schemas.business import OfferData, SellerData, Verify, Version

router = APIRouter(prefix="/business", dependencies=[Depends(require_access("business"))])


@router.get("")
async def listing(db: DB):
    seller = await db.get(Seller,1)
    orgs = await db.scalars(select(Organization).order_by(Organization.customer_id.desc()).limit(100))
    rows = await db.scalars(select(BusinessRequest).order_by(BusinessRequest.id.desc()).limit(100))
    return dict(seller=seller.details if seller else None,
        organizations=[dict(customer_id=o.customer_id,**business.organization_view(o)) for o in orgs],
        requests=[await business.request_view(db,r) for r in rows])


@router.put("/seller")
async def seller(data: SellerData, db: DB):
    row = await db.get(Seller,1,with_for_update=True)
    if row:
        row.details = data.model_dump()
    else:
        db.add(Seller(id=1,details=data.model_dump()))
    return data


@router.patch("/organizations/{customer_id}")
async def verify(customer_id: int, data: Verify, db: DB):
    org = await db.get(Organization,customer_id,with_for_update=True)
    if not org:
        raise HTTPException(404,"Организация не найдена")
    if org.version != data.version:
        orders.conflict("Реквизиты изменились")
    org.version += 1
    org.verified = data.verified
    await orders.flush(db)
    return business.organization_view(org)


@router.put("/requests/{number}/offer")
async def offer(number: int, data: OfferData, db: DB):
    row = await business.get_request(db,number,lock=True)
    return await business.request_view(db,await business.offer(db,row,data))


@router.post("/requests/{number}/decline")
async def decline(number: int, data: Version, db: DB):
    row = await business.get_request(db,number,lock=True)
    return await business.request_view(db,await business.reject(db,row,data.version))


@router.get("/requests/{number}/{kind}.pdf")
async def pdf(number: int, kind: Literal["offer","invoice"], db: DB):
    return await document(db,await business.get_request(db,number),kind)
