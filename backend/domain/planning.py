from hashlib import sha256
import json

from domain import features, material, orders, reml


def plan(conn,item_id):
    item=orders.order(conn,item_id,lock=True)
    if item["state"]!="queued":
        return {"state":item["state"],"processed":False}
    roll=material.roll(conn,item["roll_code"])
    history=material.history(conn)
    try:
        beta,observers,within,between=reml.fit(history)
    except ValueError as error:
        conn.execute("UPDATE binding_orders SET state='rejected' WHERE id=%s",(item_id,))
        return {"state":"rejected","reason":str(error)}
    center=float(beta@features.vector(roll["raw_mm"],item["feed_mm"],roll["bias_cut"]))
    predictions=[{"station":code,"adjustment":round(float(effect),5),"predicted_mm":round(center+float(effect),5)}
                 for code,effect in observers.items()]
    selected=min(predictions,key=lambda row:abs(row["predicted_mm"]-item["target_mm"]))
    short=roll["raw_mm"]<item["target_mm"]+7 or abs(selected["predicted_mm"]-item["target_mm"])>1.5
    state="short_required" if short else "full_sample"
    digest=sha256(json.dumps(history,sort_keys=True).encode()).hexdigest()
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO station_estimates(order_id,station_code,random_intercept,predicted_mm)"
                           " VALUES (%s,%s,%s,%s)",
                           [(item_id,row["station"],row["adjustment"],row["predicted_mm"]) for row in predictions])
    conn.execute("UPDATE binding_orders SET state=%s,suggested_station=%s,fit_digest=%s WHERE id=%s",
                 (state,selected["station"],digest,item_id))
    return {"state":state,"method":"REML linear mixed effects / machine random intercept","station_estimates":predictions,
            "between_station_variance":round(between,6),"residual_variance":round(within,6),
            "history_rows":len(history),"suggested_station":selected["station"],"digest":digest}
