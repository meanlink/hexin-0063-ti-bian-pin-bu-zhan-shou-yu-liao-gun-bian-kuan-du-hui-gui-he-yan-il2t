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
    job=enqueue(conn,"fit_binding_width",{"order_id":item["id"]})
    conn.execute("UPDATE binding_orders SET job_id=%s WHERE id=%s",(job["id"],item["id"]))
    return {"order_id":item["id"],"job_id":job["id"]}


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
    row["predictions"]=conn.execute("SELECT * FROM station_estimates WHERE order_id=%s ORDER BY station_code",
                                    (item,)).fetchall()
    row["sample"]=conn.execute("SELECT * FROM cut_strip_checks WHERE order_id=%s",(item,)).fetchone()
    row["release"]=conn.execute("SELECT * FROM binding_releases WHERE order_id=%s",(item,)).fetchone()
    return row
