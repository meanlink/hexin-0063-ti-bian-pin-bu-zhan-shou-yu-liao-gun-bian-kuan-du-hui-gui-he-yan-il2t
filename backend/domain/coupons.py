from core.errors import DomainError
from domain import material, orders
from domain.contracts import CheckIn


def cut(conn,item,body: CheckIn,actor):
    plan={"short_required":"short","full_sample":"full"}.get(item["state"])
    if plan is None:
        raise DomainError(409,"Only a planned roll can cut a test strip")
    if body.strip_kind!=plan or (plan=="short" and body.length_cm>22) or (plan=="full" and body.length_cm<30):
        raise DomainError(409,"This roll requires the planned test-strip type and length")
    if body.station_code!=item["suggested_station"]:
        raise DomainError(409,"Cut at the matched station used in the width forecast")
    material.debit(conn,item["roll_code"],body.length_cm)
    accepted=abs(body.observed_mm-item["target_mm"])<=1.2
    conn.execute(
        "INSERT INTO cut_strip_checks(order_id,station_code,strip_code,strip_kind,length_cm,observed_mm,observed_by,accepted) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (item["id"],body.station_code,body.strip_code,plan,body.length_cm,body.observed_mm,actor,accepted),
    )
    conn.execute("UPDATE binding_orders SET state=%s WHERE id=%s",("qualified" if accepted else "rejected",item["id"]))
    return orders.detail(conn,item["id"])
