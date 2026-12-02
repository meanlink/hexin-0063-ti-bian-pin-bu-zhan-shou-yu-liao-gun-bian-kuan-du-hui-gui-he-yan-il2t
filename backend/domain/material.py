from core.errors import DomainError

SWAP_LOCK=884302


def roll(conn,code,*,lock=False):
    query="SELECT * FROM binding_rolls WHERE code=%s"
    if lock:
        query+=" FOR UPDATE"
    row=conn.execute(query,(code,)).fetchone()
    if row is None:
        raise DomainError(404,"Binding roll not found")
    return row


def history(conn):
    return conn.execute(
        "SELECT trial_ref,station_code,head_code,raw_mm,feed_mm,bias_cut,final_mm,seamed_at "
        "FROM width_trials ORDER BY trial_ref").fetchall()


def stations(conn):
    return conn.execute(
        "SELECT s.code,s.label,i.head_code,i.installed_at FROM stitch_stations s "
        "LEFT JOIN station_head_installations i "
        "  ON i.station_code=s.code AND i.removed_at IS NULL ORDER BY s.code").fetchall()


def heads(conn):
    return conn.execute("SELECT code,label FROM machine_heads ORDER BY code").fetchall()


def trial_head(conn,station_code,seamed_at):
    """Resolve the physical head mounted on a station at the moment a seam was sewn.

    Archive trials carry no time: they belong to the station's original (earliest)
    mounting. A backfilled trial names its seam time and is attributed to the head
    that was actually mounted then.
    """
    if seamed_at is None:
        row=conn.execute(
            "SELECT head_code FROM station_head_installations WHERE station_code=%s "
            "ORDER BY installed_at LIMIT 1",(station_code,)).fetchone()
    else:
        row=conn.execute(
            "SELECT head_code FROM station_head_installations WHERE station_code=%s "
            "AND installed_at<=%s AND (removed_at IS NULL OR removed_at>%s) "
            "ORDER BY installed_at DESC LIMIT 1",(station_code,seamed_at,seamed_at)).fetchone()
    if row is None:
        raise DomainError(409,"No head mounting on record for that stitching time")
    return row["head_code"]


def current_head(conn,station_code):
    row=conn.execute(
        "SELECT h.code,h.label,i.installed_at FROM station_head_installations i "
        "JOIN machine_heads h ON h.code=i.head_code "
        "WHERE i.station_code=%s AND i.removed_at IS NULL",(station_code,)).fetchone()
    if row is None:
        raise DomainError(409,"Stitching station currently has no mounted head")
    return row


def current_mountings(conn):
    return conn.execute(
        "SELECT i.station_code,h.code AS head_code,h.label AS head_label,i.installed_at "
        "FROM station_head_installations i JOIN machine_heads h ON h.code=i.head_code "
        "WHERE i.removed_at IS NULL ORDER BY i.station_code").fetchall()


def swap_heads(conn,station_a,station_b,actor):
    """Exchange the two mounted heads as a single all-or-nothing change."""
    if station_a==station_b:
        raise DomainError(409,"Two distinct stitching stations are required for a head swap")
    for code in (station_a,station_b):
        if conn.execute("SELECT 1 FROM stitch_stations WHERE code=%s",(code,)).fetchone() is None:
            raise DomainError(404,"Stitching station not found")
    # Serialise concurrent swaps so two exchanges cannot interleave.
    conn.execute("SELECT pg_advisory_xact_lock(%s)",(SWAP_LOCK,))
    head_a=current_head(conn,station_a)
    head_b=current_head(conn,station_b)
    if head_a["code"]==head_b["code"]:
        raise DomainError(409,"The two stations already carry the same head")
    # clock_timestamp advances even inside one transaction, so a swap and an
    # immediately reversed swap still produce ordered mounting intervals.
    now=conn.execute("SELECT clock_timestamp() AS at").fetchone()["at"]
    for station,head in ((station_a,head_a),(station_b,head_b)):
        conn.execute(
            "UPDATE station_head_installations SET removed_at=%s "
            "WHERE station_code=%s AND head_code=%s AND removed_at IS NULL",
            (now,station,head["code"]))
    # Install both mountings in one pass; the partial unique indexes are only
    # satisfied once the complete exchange has been written.
    for station,head in ((station_a,head_b),(station_b,head_a)):
        conn.execute(
            "INSERT INTO station_head_installations(station_code,head_code,installed_at) "
            "VALUES (%s,%s,%s)",(station,head["code"],now))
    return {"swapped_at":now.isoformat(),
            "stations":[{"station":station_a,"head":head_b["code"]},
                        {"station":station_b,"head":head_a["code"]}]}


def debit(conn,roll_code,amount,*,purpose,order_id=None,station_code=None,head_code=None,
          forecast_version=None,idempotency_key=None):
    """Take binding off a roll. A repeated idempotency key reuses the original debit.

    The key is checked only after locking the roll, so a replay that raced the original
    waits for it to commit and then observes the debit instead of taking length twice.
    """
    current=roll(conn,roll_code,lock=True)
    if idempotency_key is not None:
        prior=conn.execute(
            "SELECT * FROM width_debits WHERE idempotency_key=%s",(idempotency_key,)).fetchone()
        if prior is not None:
            return prior,False
    if current["length_cm"]<amount:
        raise DomainError(409,"Requested length exceeds the physically available binding")
    conn.execute("UPDATE binding_rolls SET length_cm=length_cm-%s WHERE code=%s",(amount,roll_code))
    row=conn.execute(
        "INSERT INTO width_debits(roll_code,order_id,amount_cm,purpose,station_code,head_code,"
        "forecast_version,idempotency_key) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (roll_code,order_id,amount,purpose,station_code,head_code,forecast_version,
         idempotency_key)).fetchone()
    return row,True
