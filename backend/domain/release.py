from core.errors import DomainError
from domain import material, orders
from domain.contracts import ReleaseIn


def _record(conn,item,body,actor,length_cm):
    conn.execute(
        "INSERT INTO binding_releases(order_id,ticket,length_cm,verifier) VALUES (%s,%s,%s,%s)",
        (item["id"],body.ticket,length_cm,actor))
    conn.execute("UPDATE binding_orders SET state='released' WHERE id=%s",(item["id"],))


def sign(conn,item,body: ReleaseIn,actor):
    """Release a qualified strip against a shipment ticket.

    The ticket is the idempotency key for the shipment deduction, so a retry after a
    lost acknowledgement never takes length twice. If the deduction committed but the
    receipt did not, the retry records the receipt for the already-taken length.
    """
    key=f"release:{body.ticket}"
    existing=conn.execute("SELECT * FROM binding_releases WHERE ticket=%s",(body.ticket,)).fetchone()
    if existing is not None:
        if existing["order_id"]!=item["id"]:
            raise DomainError(409,"This release ticket already belongs to a different order")
        return orders.detail(conn,item["id"])

    prior=conn.execute("SELECT * FROM width_debits WHERE idempotency_key=%s",(key,)).fetchone()
    if prior is not None:
        if prior["order_id"]!=item["id"]:
            raise DomainError(409,"This release ticket already belongs to a different order")
        if body.length_cm!=prior["amount_cm"]:
            raise DomainError(409,"The retried release length differs from the recorded shipment")
        _record(conn,item,body,actor,prior["amount_cm"])
        return orders.detail(conn,item["id"])

    if item["state"] != "qualified" or item["started_by"] == actor:
        raise DomainError(409,"A separate reviewer must release a measured and qualified binding order")
    _,fresh=material.debit(
        conn,item["roll_code"],body.length_cm,purpose="release",order_id=item["id"],
        station_code=item["suggested_station"],head_code=item["suggested_head"],
        forecast_version=item["applied_version"],idempotency_key=key)
    if not fresh:
        return orders.detail(conn,item["id"])
    _record(conn,item,body,actor,body.length_cm)
    return orders.detail(conn,item["id"])
