from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import coupons, orders, release
from domain.contracts import CheckIn, OrderIn, ReleaseIn

router=APIRouter(prefix="/binding-orders",tags=["Short strip checks and binding release"])


@router.post("",status_code=202)
def submit(body: OrderIn,user=Depends(allow("operator"))):
    with transaction() as conn:
        return orders.open_order(conn,body,user["id"])


@router.get("/{item}")
def detail(item: int,_=Depends(allow())):
    with transaction() as conn:
        return orders.detail(conn,item)


@router.post("/{item}/recalculate",status_code=202)
def recalculate(item: int,user=Depends(allow("operator"))):
    with transaction() as conn:
        return orders.requeue(conn,item,user["id"])


@router.post("/{item}/cut-check")
def test_cut(item: int,body: CheckIn,user=Depends(allow("operator"))):
    with transaction() as conn:
        return coupons.cut(conn,orders.order(conn,item,lock=True),body,user["id"])


@router.post("/{item}/release")
def sign(item: int,body: ReleaseIn,user=Depends(allow("admin"))):
    with transaction() as conn:
        return release.sign(conn,orders.order(conn,item,lock=True),body,user["id"])
