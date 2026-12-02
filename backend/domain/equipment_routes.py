from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import material

router=APIRouter(tags=["Roll remnants and stitching stations"])


@router.get("/rolls/{code}")
def read_roll(code: str,_=Depends(allow())):
    with transaction() as conn:
        return material.roll(conn,code)


@router.get("/stations")
def read_stations(_=Depends(allow())):
    with transaction() as conn:
        return material.stations(conn)
