from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain import material, planning
from domain.contracts import HeadSwapIn, TrialIn

router=APIRouter(tags=["Roll remnants and stitching stations"])


@router.get("/rolls/{code}")
def read_roll(code: str,_=Depends(allow())):
    with transaction() as conn:
        return material.roll(conn,code)


@router.get("/stations")
def read_stations(_=Depends(allow())):
    with transaction() as conn:
        return material.stations(conn)


@router.get("/heads")
def read_heads(_=Depends(allow())):
    with transaction() as conn:
        return material.heads(conn)


@router.get("/machine-heads/mountings")
def read_mountings(_=Depends(allow())):
    with transaction() as conn:
        return material.current_mountings(conn)


@router.post("/machine-heads/swap")
def swap_heads(body: HeadSwapIn,user=Depends(allow("admin"))):
    """Exchange both heads together, then re-forecast every uncut order."""
    with transaction() as conn:
        result=material.swap_heads(conn,body.station_a,body.station_b,user["id"])
        result["forecast"]=planning.requeue_for_head_change(conn)
        return result


@router.post("/width-trials",status_code=201)
def backfill_trial(body: TrialIn,user=Depends(allow("operator"))):
    """Backfill a trial sewn while a particular head was mounted.

    Without seamed_at the trial belongs to the station's original mounting; with it the
    mounting is resolved from the station's history at that moment.
    """
    with transaction() as conn:
        if body.seamed_at is None:
            head=material.trial_head(conn,body.station_code,None)
        else:
            head=material.trial_head(conn,body.station_code,body.seamed_at)
        row=conn.execute(
            "INSERT INTO width_trials(trial_ref,station_code,head_code,raw_mm,feed_mm,bias_cut,"
            "final_mm,seamed_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (trial_ref) DO NOTHING RETURNING *",
            (body.trial_ref,body.station_code,head,body.raw_mm,body.feed_mm,body.bias_cut,
             body.final_mm,body.seamed_at)).fetchone()
        if row is None:
            existing=conn.execute(
                "SELECT * FROM width_trials WHERE trial_ref=%s",(body.trial_ref,)).fetchone()
            raise DomainError(409,f"Trial {existing['trial_ref']} already exists on head {existing['head_code']}")
        return row
