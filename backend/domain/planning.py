from hashlib import sha256
import json

from core.jobs import enqueue
from domain import features, material, orders, reml


def _history_for_fit(conn):
    rows=material.history(conn)
    out=[]
    for row in rows:
        item=dict(row)
        if item["head_code"] is None:
            # Legacy rows predate head tracking. Attribute them to the head originally
            # installed on the recorded station, or to the mounting in force at seam time.
            item["head_code"]=material.trial_head(conn,item["station_code"],item["seamed_at"])
        out.append(item)
    return out


def plan(conn,item_id,forecast_version=None):
    item=orders.order(conn,item_id,lock=True)
    if forecast_version is not None and forecast_version != item["forecast_version"]:
        # A calculation from an older generation arrived late. It must not replace the
        # current station estimates nor make the order eligible for cutting.
        return {"state":item["state"],"processed":False,"stale":True,
                "forecast_version":item["forecast_version"]}
    if item["state"] in ("qualified","released","rejected"):
        return {"state":item["state"],"processed":False}

    roll=material.roll(conn,item["roll_code"])
    try:
        history=_history_for_fit(conn)
        beta,head_effects,within,between=reml.fit(history)
        mountings=material.current_mountings(conn)
        missing=[m["head_code"] for m in mountings if m["head_code"] not in head_effects]
        if missing:
            raise ValueError("no_calibration_trials_for_mounted_head:"+",".join(sorted(missing)))
    except ValueError as error:
        # Leave the order retryable rather than permanently rejected.
        conn.execute("UPDATE binding_orders SET state='fit_failed' WHERE id=%s",(item_id,))
        return {"state":"fit_failed","processed":False,"reason":str(error)}

    center=float(beta@features.vector(roll["raw_mm"],item["feed_mm"],roll["bias_cut"]))
    predictions=[{"station":m["station_code"],"head":m["head_code"],
                  "adjustment":round(float(head_effects[m["head_code"]]),5),
                  "predicted_mm":round(center+float(head_effects[m["head_code"]]),5)}
                 for m in mountings]
    selected=min(predictions,key=lambda row:abs(row["predicted_mm"]-item["target_mm"]))
    short=roll["raw_mm"]<item["target_mm"]+7 or abs(selected["predicted_mm"]-item["target_mm"])>1.5
    state="short_required" if short else "full_sample"
    digest=sha256(json.dumps(history,sort_keys=True,default=str).encode()).hexdigest()

    conn.execute(
        "DELETE FROM station_estimates WHERE order_id=%s AND forecast_version=%s",
        (item_id,item["forecast_version"]))
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO station_estimates(order_id,station_code,head_code,random_intercept,"
            "predicted_mm,forecast_version) VALUES (%s,%s,%s,%s,%s,%s)",
            [(item_id,row["station"],row["head"],row["adjustment"],row["predicted_mm"],
              item["forecast_version"]) for row in predictions])
    conn.execute(
        "UPDATE binding_orders SET state=%s,suggested_station=%s,suggested_head=%s,"
        "applied_version=%s,fit_digest=%s WHERE id=%s",
        (state,selected["station"],selected["head"],item["forecast_version"],digest,item_id))
    return {"state":state,"processed":True,"forecast_version":item["forecast_version"],
            "method":"REML linear mixed effects / stitching-head random intercept",
            "station_estimates":predictions,
            "between_head_variance":round(between,6),"residual_variance":round(within,6),
            "history_rows":len(history),"suggested_station":selected["station"],
            "suggested_head":selected["head"],"digest":digest}


def requeue_for_head_change(conn):
    """Invalidate uncut forecasts after the mounted heads change.

    Every affected order gets a new forecast generation and a fresh calculation job.
    Strips that were already cut stay qualified and keep their head, station and
    measurement; their business state is deliberately left alone.
    """
    rows=conn.execute(
        "SELECT id,forecast_version FROM binding_orders "
        "WHERE state IN ('queued','full_sample','short_required','fit_failed') "
        "ORDER BY id FOR UPDATE").fetchall()
    for row in rows:
        generation=row["forecast_version"]+1
        job=enqueue(conn,"fit_binding_width",
                    {"order_id":row["id"],"forecast_version":generation})
        conn.execute(
            "UPDATE binding_orders SET state='queued',forecast_version=%s,job_id=%s WHERE id=%s",
            (generation,job["id"],row["id"]))
    return {"invalidated_orders":len(rows)}
