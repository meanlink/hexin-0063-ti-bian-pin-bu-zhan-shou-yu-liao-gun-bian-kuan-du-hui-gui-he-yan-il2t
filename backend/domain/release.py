from core.errors import DomainError
from domain import material, orders
from domain.contracts import ReleaseIn


def sign(conn,item,body: ReleaseIn,actor):
    if item["state"] != "qualified" or item["started_by"] == actor:
        raise DomainError(409,"A separate reviewer must release a measured and qualified binding order")
    material.debit(conn,item["roll_code"],body.length_cm)
    conn.execute(
        "INSERT INTO binding_releases(order_id,ticket,length_cm,verifier) VALUES (%s,%s,%s,%s)",
        (item["id"],body.ticket,body.length_cm,actor),
    )
    conn.execute("UPDATE binding_orders SET state='released' WHERE id=%s",(item["id"],))
    return orders.detail(conn,item["id"])
