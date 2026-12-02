from core.errors import DomainError
from core.jobs import enqueue
from domain import material
from domain.contracts import OrderIn


def open_order(conn,body: OrderIn,actor):
    material.roll(conn,body.roll_code,lock=True)
    item=conn.execute(
        "INSERT INTO binding_orders(reference,roll_code,feed_mm,target_mm,destination,started_by) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
        (body.reference,body.roll_code,body.feed_mm,body.target_mm,body.destination,actor),
    ).fetchone()
    job=enqueue(conn,"fit_binding_width",{"order_id":item["id"],"forecast_version":1})
    conn.execute("UPDATE binding_orders SET job_id=%s WHERE id=%s",(job["id"],item["id"]))
    return {"order_id":item["id"],"job_id":job["id"],"forecast_version":1}


def requeue(conn,item_id,actor):
    """Recalculate a failed or superseded forecast without opening a new order."""
    item=order(conn,item_id,lock=True)
    if item["state"] in ("qualified","released","rejected"):
        raise DomainError(409,"This binding order no longer needs a width forecast")
    generation=item["forecast_version"]+1
    job=enqueue(conn,"fit_binding_width",{"order_id":item_id,"forecast_version":generation})
    conn.execute(
        "UPDATE binding_orders SET state='queued',forecast_version=%s,job_id=%s WHERE id=%s",
        (generation,job["id"],item_id))
    return {"order_id":item_id,"job_id":job["id"],"forecast_version":generation}


def order(conn,item,*,lock=False):
    query="SELECT * FROM binding_orders WHERE id=%s"
    if lock:
        query+=" FOR UPDATE"
    row=conn.execute(query,(item,)).fetchone()
    if row is None:
        raise DomainError(404,"Binding width order not found")
    return row


def detail(conn,item):
    row=order(conn,item)
    row["mountings"]=material.current_mountings(conn)
    row["predictions"]=conn.execute(
        "SELECT * FROM station_estimates WHERE order_id=%s AND forecast_version=%s "
        "ORDER BY station_code",(item,row["applied_version"])).fetchall()
    row["sample"]=conn.execute(
        "SELECT * FROM cut_strip_checks WHERE order_id=%s",(item,)).fetchone()
    row["release"]=conn.execute("SELECT * FROM binding_releases WHERE order_id=%s",(item,)).fetchone()
    row["debits"]=conn.execute(
        "SELECT * FROM width_debits WHERE order_id=%s ORDER BY id",(item,)).fetchall()
    return row
