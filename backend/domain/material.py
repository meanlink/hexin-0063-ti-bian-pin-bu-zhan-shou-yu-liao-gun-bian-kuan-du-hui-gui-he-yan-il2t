from core.errors import DomainError


def roll(conn,code,*,lock=False):
    query="SELECT * FROM binding_rolls WHERE code=%s"
    if lock:
        query+=" FOR UPDATE"
    row=conn.execute(query,(code,)).fetchone()
    if row is None:
        raise DomainError(404,"Binding roll not found")
    return row


def history(conn):
    return conn.execute("SELECT * FROM width_trials ORDER BY trial_ref").fetchall()


def stations(conn):
    return conn.execute("SELECT * FROM stitch_stations ORDER BY code").fetchall()


def debit(conn,roll_code,amount):
    current=roll(conn,roll_code,lock=True)
    if current["length_cm"]<amount:
        raise DomainError(409,"Requested length exceeds the physically available binding")
    return conn.execute("UPDATE binding_rolls SET length_cm=length_cm-%s WHERE code=%s RETURNING *",
                        (amount,roll_code)).fetchone()
