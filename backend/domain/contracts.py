from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

Code=Annotated[str,Field(min_length=3,max_length=32,pattern=r"^[A-Z0-9]+(?:-[A-Z0-9]+)*$")]


class OrderIn(BaseModel):
    reference: Code
    roll_code: Code
    feed_mm: float=Field(ge=2,le=9,allow_inf_nan=False)
    target_mm: float=Field(ge=5,le=32,allow_inf_nan=False)
    destination: Code


class CheckIn(BaseModel):
    station_code: Code
    strip_code: Code
    strip_kind: Literal["short","full"]
    length_cm: int=Field(ge=12,le=45)
    observed_mm: float=Field(ge=2,le=45,allow_inf_nan=False)


class ReleaseIn(BaseModel):
    ticket: Code
    length_cm: int=Field(gt=0,le=2000)


class HeadSwapIn(BaseModel):
    station_a: Code
    station_b: Code


class TrialIn(BaseModel):
    trial_ref: Code
    station_code: Code
    raw_mm: float=Field(ge=12,le=45,allow_inf_nan=False)
    feed_mm: float=Field(ge=2,le=9,allow_inf_nan=False)
    bias_cut: bool
    final_mm: float=Field(ge=2,le=45,allow_inf_nan=False)
    # Present for a backfilled trial: the head is the one that was mounted when the
    # seam was actually sewn. Omit it for archive trials, which belong to the head
    # that was originally installed on the station.
    seamed_at: datetime | None=None
