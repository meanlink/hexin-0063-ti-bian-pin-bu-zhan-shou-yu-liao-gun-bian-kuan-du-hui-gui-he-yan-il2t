from core.errors import DomainError
from domain import material, orders
from domain.contracts import CheckIn

TOLERANCE_MM=1.2


def _planned_kind(state):
    return {"short_required":"short","full_sample":"full"}.get(state)


def _validate_plan(item,body):
    plan=_planned_kind(item["state"])
    if item["applied_version"]!=item["forecast_version"]:
        raise DomainError(409,"A newer head forecast is pending; wait for it before cutting")
    if plan is None:
        raise DomainError(409,"Only a planned roll can cut a test strip")
    if body.strip_kind!=plan or (plan=="short" and body.length_cm>22) or (plan=="full" and body.length_cm<30):
        raise DomainError(409,"This roll requires the planned test-strip type and length")


def _matched_estimate(conn,item,station_code):
    row=conn.execute(
        "SELECT * FROM station_estimates WHERE order_id=%s AND forecast_version=%s "
        "AND station_code=%s",(item["id"],item["applied_version"],station_code)).fetchone()
    if row is None:
        raise DomainError(409,"This station was not part of this order's forecast")
    mounted=material.current_head(conn,station_code)["code"]
    if mounted!=row["head_code"]:
        raise DomainError(409,"Cut at the matched station and head used in the width forecast")
    return row


def _insert_check(conn,item,body,station_code,head,forecast_version,length_cm,actor):
    accepted=abs(body.observed_mm-item["target_mm"])<=TOLERANCE_MM
    conn.execute(
        "INSERT INTO cut_strip_checks(order_id,station_code,head_code,forecast_version,strip_code,"
        "strip_kind,length_cm,observed_mm,observed_by,accepted) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (item["id"],station_code,head,forecast_version,body.strip_code,body.strip_kind,
         length_cm,body.observed_mm,actor,accepted))
    conn.execute("UPDATE binding_orders SET state=%s WHERE id=%s",
                 ("qualified" if accepted else "rejected",item["id"]))
    return accepted


def cut(conn,item,body: CheckIn,actor):
    """Record and judge a physically cut strip.

    Replays are harmless:
    * a lost receipt after a committed cut returns the existing check unchanged;
    * a length that was debited before the receipt landed is still measured and judged by
      the original acceptance threshold, without a second debit.
    A strip not yet cut must cut at the newly suggested station/head, so a forecast
    that predates a swap can never authorise a cut.
    """
    prior=conn.execute(
        "SELECT * FROM cut_strip_checks WHERE strip_code=%s",(body.strip_code,)).fetchone()
    if prior is not None:
        if prior["order_id"]!=item["id"]:
            raise DomainError(409,"This strip code already belongs to a different order")
        return orders.detail(conn,item["id"])

    debit_key=f"sample:{body.strip_code}"
    prior_debit=conn.execute(
        "SELECT * FROM width_debits WHERE idempotency_key=%s",(debit_key,)).fetchone()
    if prior_debit is not None:
        # Already cut and charged, but the receipt never arrived. The strip belongs to the
        # station and head written on the debit, whatever is mounted there now.
        if prior_debit["order_id"]!=item["id"]:
            raise DomainError(409,"This strip code already belongs to a different order")
        if body.station_code!=prior_debit["station_code"]:
            raise DomainError(409,"The retried strip station differs from the recorded cut")
        if body.length_cm!=prior_debit["amount_cm"]:
            raise DomainError(409,"The retried strip length differs from the recorded cut")
        _insert_check(conn,item,body,prior_debit["station_code"],prior_debit["head_code"],
                      prior_debit["forecast_version"] or item["applied_version"],
                      prior_debit["amount_cm"],actor)
        return orders.detail(conn,item["id"])

    _validate_plan(item,body)
    estimate=_matched_estimate(conn,item,body.station_code)
    _,fresh=material.debit(
        conn,item["roll_code"],body.length_cm,purpose="sample",order_id=item["id"],
        station_code=body.station_code,head_code=estimate["head_code"],
        forecast_version=item["applied_version"],idempotency_key=debit_key)
    if not fresh:
        raise DomainError(409,"This strip code is already being processed")
    _insert_check(conn,item,body,body.station_code,estimate["head_code"],
                  item["applied_version"],body.length_cm,actor)
    return orders.detail(conn,item["id"])
