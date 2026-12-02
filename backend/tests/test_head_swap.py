import pytest

from core.errors import DomainError
from domain import coupons, material, orders, planning, release
from domain.contracts import CheckIn, OrderIn, ReleaseIn
from domain.tasks import run


def open_and_fit(conn,*,reference,roll,actor=3,feed=5,target=15):
    order_id=orders.open_order(conn,OrderIn(reference=reference,roll_code=roll,feed_mm=feed,
                                            target_mm=target,destination="BIND-SALE"),actor)["order_id"]
    run(conn,"fit_binding_width",{"order_id":order_id,"forecast_version":1})
    return order_id


def queued_job(conn,order_id):
    return conn.execute(
        "SELECT payload FROM jobs WHERE kind='fit_binding_width' AND status='queued' "
        "AND payload->>'order_id'=%s ORDER BY id DESC",(str(order_id),)).fetchone()["payload"]


def state(conn,order_id):
    item=orders.order(conn,order_id)
    return {"state":item["state"],"station":item["suggested_station"],"head":item["suggested_head"],
            "applied":item["applied_version"],"forecast":item["forecast_version"]}


def test_archive_trials_keep_their_original_head(clean):
    rows=clean.execute("SELECT station_code,head_code FROM width_trials").fetchall()
    assert {row["head_code"] for row in rows}=={"HEAD-A3","HEAD-B7"}
    assert all(row["head_code"]==("HEAD-A3" if row["station_code"]=="MACHINE-A3" else "HEAD-B7")
               for row in rows)


def test_swap_moves_offsets_with_the_head(clean):
    order_id=open_and_fit(clean,reference="BIND-SWAP",roll="ROLL-WIDE-7")
    before=state(clean,order_id)
    assert (before["station"],before["head"])==("MACHINE-A3","HEAD-A3")

    material.swap_heads(clean,"MACHINE-A3","MACHINE-B7",1)
    planning.requeue_for_head_change(clean)
    run(clean,"fit_binding_width",queued_job(clean,order_id))

    after=state(clean,order_id)
    # The recommendation follows the head, which now sits on the other station.
    assert (after["station"],after["head"])==("MACHINE-B7","HEAD-A3")
    assert after["forecast"]==2 and after["applied"]==2
    mountings={row["station_code"]:row["head_code"] for row in material.current_mountings(clean)}
    assert mountings=={"MACHINE-A3":"HEAD-B7","MACHINE-B7":"HEAD-A3"}


def test_swap_is_atomic_and_reversible(clean):
    material.swap_heads(clean,"MACHINE-A3","MACHINE-B7",1)
    assert {r["station_code"]:r["head_code"] for r in material.current_mountings(clean)}=={
        "MACHINE-A3":"HEAD-B7","MACHINE-B7":"HEAD-A3"}
    material.swap_heads(clean,"MACHINE-B7","MACHINE-A3",1)
    assert {r["station_code"]:r["head_code"] for r in material.current_mountings(clean)}=={
        "MACHINE-A3":"HEAD-A3","MACHINE-B7":"HEAD-B7"}
    with pytest.raises(DomainError):
        material.swap_heads(clean,"MACHINE-A3","MACHINE-A3",1)


def test_stale_forecast_cannot_authorise_cut(clean):
    order_id=open_and_fit(clean,reference="BIND-STALE",roll="ROLL-WIDE-7")
    original=state(clean,order_id)
    assert original["state"]=="short_required"

    material.swap_heads(clean,"MACHINE-A3","MACHINE-B7",1)
    planning.requeue_for_head_change(clean)
    late=run(clean,"fit_binding_width",{"order_id":order_id,"forecast_version":1})
    assert late["stale"] is True and late["processed"] is False
    pending=state(clean,order_id)
    assert pending["state"]=="queued" and pending["applied"]==1 and pending["forecast"]==2

    with pytest.raises(DomainError) as error:
        coupons.cut(clean,orders.order(clean,order_id,lock=True),
                    CheckIn(station_code=original["station"],strip_code="STR-STALE",
                            strip_kind="short",length_cm=18,observed_mm=15.2),3)
    assert "pending" in error.value.detail


def test_cut_after_swap_uses_new_station_and_head(clean):
    order_id=open_and_fit(clean,reference="BIND-NEW",roll="ROLL-WIDE-7")
    material.swap_heads(clean,"MACHINE-A3","MACHINE-B7",1)
    planning.requeue_for_head_change(clean)
    run(clean,"fit_binding_width",queued_job(clean,order_id))
    detail=orders.detail(clean,order_id)
    station=detail["suggested_station"]

    result=coupons.cut(clean,orders.order(clean,order_id,lock=True),
                       CheckIn(station_code=station,strip_code="STR-NEW",strip_kind="short",
                               length_cm=18,observed_mm=15.2),3)
    check=result["sample"]
    assert check["station_code"]==station
    assert check["head_code"]==detail["suggested_head"]
    assert check["forecast_version"]==2


def test_cut_blocked_at_station_whose_mounted_head_differs(clean):
    order_id=open_and_fit(clean,reference="BIND-MISMATCH",roll="ROLL-WIDE-7")
    detail=orders.detail(clean,order_id)
    station=detail["suggested_station"]
    # A swap happens but the order has not yet been re-forecast; the old estimate
    # names a head that is no longer mounted there.
    material.swap_heads(clean,"MACHINE-A3","MACHINE-B7",1)
    with pytest.raises(DomainError) as error:
        coupons.cut(clean,orders.order(clean,order_id,lock=True),
                    CheckIn(station_code=station,strip_code="STR-WRONG",strip_kind="short",
                            length_cm=18,observed_mm=15.2),3)
    # Without a requeue the stored estimate still names HEAD-A3, which has moved away.
    assert "head" in error.value.detail


def test_requeue_after_failed_fit(clean):
    order_id=orders.open_order(clean,OrderIn(reference="BIND-RETRY",roll_code="ROLL-WIDE-7",
                                             feed_mm=5,target_mm=15,destination="BIND-SALE"),3)["order_id"]
    clean.execute("DELETE FROM width_trials WHERE head_code='HEAD-B7'")
    first=run(clean,"fit_binding_width",{"order_id":order_id,"forecast_version":1})
    assert first["state"]=="fit_failed"
    assert state(clean,order_id)["state"]=="fit_failed"

    clean.execute(
        "INSERT INTO width_trials(trial_ref,station_code,head_code,raw_mm,feed_mm,bias_cut,final_mm) "
        "SELECT 'RESTORE-'||g,'MACHINE-B7','HEAD-B7',24,5,false,18.8 FROM generate_series(1,20) g")
    requeue=orders.requeue(clean,order_id,3)
    run(clean,"fit_binding_width",{"order_id":order_id,"forecast_version":requeue["forecast_version"]})
    settled=state(clean,order_id)
    assert settled["state"] in ("short_required","full_sample")
    assert settled["applied"]==requeue["forecast_version"]


def test_lost_cut_receipt_does_not_double_debit(clean):
    order_id=open_and_fit(clean,reference="BIND-LOST",roll="ROLL-WIDE-7")
    detail=orders.detail(clean,order_id)
    body=CheckIn(station_code=detail["suggested_station"],strip_code="STR-LOST",strip_kind="short",
                 length_cm=18,observed_mm=15.2)
    before=material.roll(clean,"ROLL-WIDE-7")["length_cm"]

    coupons.cut(clean,orders.order(clean,order_id,lock=True),body,3)
    after=material.roll(clean,"ROLL-WIDE-7")["length_cm"]
    assert before-after==18
    assert clean.execute("SELECT count(*) AS n FROM width_debits WHERE order_id=%s",
                         (order_id,)).fetchone()["n"]==1

    coupons.cut(clean,orders.order(clean,order_id,lock=True),body,3)
    assert material.roll(clean,"ROLL-WIDE-7")["length_cm"]==after
    assert clean.execute("SELECT count(*) AS n FROM width_debits WHERE order_id=%s",
                         (order_id,)).fetchone()["n"]==1


def test_debit_without_receipt_is_still_measured(clean):
    order_id=open_and_fit(clean,reference="BIND-HALF",roll="ROLL-WIDE-7")
    detail=orders.detail(clean,order_id)
    station=detail["suggested_station"]
    body=CheckIn(station_code=station,strip_code="STR-HALF",strip_kind="short",length_cm=18,
                 observed_mm=15.2)
    before=material.roll(clean,"ROLL-WIDE-7")["length_cm"]
    # Simulate the length being taken while the receipt never committed.
    material.debit(clean,"ROLL-WIDE-7",18,purpose="sample",order_id=order_id,
                   station_code=station,head_code=detail["suggested_head"],
                   forecast_version=detail["applied_version"],idempotency_key="sample:STR-HALF")

    result=coupons.cut(clean,orders.order(clean,order_id,lock=True),body,3)
    check=result["sample"]
    assert check["strip_code"]=="STR-HALF" and check["accepted"] is True
    assert check["head_code"]==detail["suggested_head"]
    assert material.roll(clean,"ROLL-WIDE-7")["length_cm"]==before-18
    assert clean.execute("SELECT count(*) AS n FROM width_debits WHERE order_id=%s",
                         (order_id,)).fetchone()["n"]==1


def test_qualified_strip_survives_swap_and_releases_on_original_threshold(clean):
    order_id=open_and_fit(clean,reference="BIND-CUT",roll="ROLL-WIDE-7")
    detail=orders.detail(clean,order_id)
    coupons.cut(clean,orders.order(clean,order_id,lock=True),
                CheckIn(station_code=detail["suggested_station"],strip_code="STR-CUT",
                        strip_kind="short",length_cm=18,observed_mm=15.2),3)
    assert orders.detail(clean,order_id)["state"]=="qualified"

    material.swap_heads(clean,"MACHINE-A3","MACHINE-B7",1)
    planning.requeue_for_head_change(clean)
    after=orders.detail(clean,order_id)
    assert after["state"]=="qualified"
    assert after["sample"]["head_code"]==detail["suggested_head"]
    assert after["sample"]["station_code"]==detail["suggested_station"]
    assert after["sample"]["accepted"] is True

    roll_before=material.roll(clean,"ROLL-WIDE-7")["length_cm"]
    released=release.sign(clean,orders.order(clean,order_id,lock=True),
                          ReleaseIn(ticket="REL-CUT",length_cm=90),1)
    assert released["state"]=="released"
    roll_after=material.roll(clean,"ROLL-WIDE-7")["length_cm"]
    assert roll_before-roll_after==90

    again=release.sign(clean,orders.order(clean,order_id,lock=True),
                       ReleaseIn(ticket="REL-CUT",length_cm=90),1)
    assert again["release"]["ticket"]=="REL-CUT"
    assert material.roll(clean,"ROLL-WIDE-7")["length_cm"]==roll_after


def test_detail_exposes_suggested_and_cut_heads(clean):
    order_id=open_and_fit(clean,reference="BIND-READ",roll="ROLL-WIDE-7")
    detail=orders.detail(clean,order_id)
    assert detail["suggested_head"]=="HEAD-A3"
    assert {row["head_code"] for row in detail["predictions"]}=={"HEAD-A3","HEAD-B7"}
    assert {row["station_code"]:row["head_code"] for row in detail["mountings"]}=={
        "MACHINE-A3":"HEAD-A3","MACHINE-B7":"HEAD-B7"}


def test_backfilled_trial_uses_head_at_seam_time(clean):
    material.swap_heads(clean,"MACHINE-A3","MACHINE-B7",1)
    seam_time=clean.execute("SELECT clock_timestamp() AS at").fetchone()["at"]
    assert material.trial_head(clean,"MACHINE-A3",seam_time)=="HEAD-B7"
    assert material.current_head(clean,"MACHINE-A3")["code"]=="HEAD-B7"
    # Without a seam time the archive legend applies: the original mounting.
    assert material.trial_head(clean,"MACHINE-A3",None)=="HEAD-A3"


def test_release_receipt_lost_after_commit_records_without_double_debit(clean):
    order_id=open_and_fit(clean,reference="BIND-REL",roll="ROLL-WIDE-7")
    detail=orders.detail(clean,order_id)
    coupons.cut(clean,orders.order(clean,order_id,lock=True),
                CheckIn(station_code=detail["suggested_station"],strip_code="STR-REL",
                        strip_kind="short",length_cm=18,observed_mm=15.2),3)
    before=material.roll(clean,"ROLL-WIDE-7")["length_cm"]
    # Simulate the deduction committing while the release receipt is lost.
    material.debit(clean,"ROLL-WIDE-7",90,purpose="release",order_id=order_id,
                   station_code=detail["suggested_station"],head_code=detail["suggested_head"],
                   forecast_version=detail["applied_version"],idempotency_key="release:REL-HALF")

    result=release.sign(clean,orders.order(clean,order_id,lock=True),
                        ReleaseIn(ticket="REL-HALF",length_cm=90),1)
    assert result["state"]=="released"
    assert result["release"]["length_cm"]==90
    assert material.roll(clean,"ROLL-WIDE-7")["length_cm"]==before-90
    assert clean.execute("SELECT count(*) AS n FROM width_debits WHERE order_id=%s",
                         (order_id,)).fetchone()["n"]==2


def test_cut_before_forecast_is_refused(clean):
    order_id=orders.open_order(clean,OrderIn(reference="BIND-EARLY",roll_code="ROLL-WIDE-7",
                                             feed_mm=5,target_mm=15,destination="BIND-SALE"),3)["order_id"]
    with pytest.raises(DomainError) as error:
        coupons.cut(clean,orders.order(clean,order_id,lock=True),
                    CheckIn(station_code="MACHINE-A3",strip_code="STR-EARLY",strip_kind="short",
                            length_cm=18,observed_mm=15.2),3)
    assert "pending" in error.value.detail


def test_reml_groups_by_head_not_station(clean):
    from domain import reml
    rows=[dict(r) for r in material.history(clean)]
    # Put all MACHINE-B7 archive trials on HEAD-A3. A station grouping would split
    # HEAD-A3's 60 + 60 rows by station; head grouping must merge them into one effect.
    for row in rows:
        row["head_code"]="HEAD-A3"
    beta,effects,within,between=reml.fit(rows)
    assert list(effects)==["HEAD-A3"]
    assert abs(effects["HEAD-A3"])<0.2
