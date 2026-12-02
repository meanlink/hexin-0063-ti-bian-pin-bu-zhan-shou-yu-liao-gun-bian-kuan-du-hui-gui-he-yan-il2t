from domain.demo import HEADS, STATIONS, examples


def seed(conn):
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO binding_rolls(code,pattern,raw_mm,bias_cut,length_cm) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT (code) DO NOTHING",
            [("ROLL-NAR-3","鹅黄碎点短边料",20.5,True,150),("ROLL-WIDE-7","条纹斜裁边料",30.2,True,258)],
        )
        cursor.executemany(
            "INSERT INTO machine_heads(code,label) VALUES (%s,%s) ON CONFLICT (code) DO NOTHING",
            [(code,label) for code,label,_ in HEADS],
        )
        cursor.executemany(
            "INSERT INTO stitch_stations(code,label) VALUES (%s,%s) ON CONFLICT (code) DO NOTHING",
            [(code,title) for code,title,_ in STATIONS],
        )
        # Initial mountings: the heads that were in place when the archive trials were sewn.
        # Never re-mount here: a demo restart after a real swap must preserve the swap.
        for station,_title,head in STATIONS:
            conn.execute(
                "INSERT INTO station_head_installations(station_code,head_code,installed_at) "
                "SELECT %s,%s,now()-interval '2 years' WHERE NOT EXISTS ("
                " SELECT 1 FROM station_head_installations WHERE station_code=%s)",
                (station,head,station),
            )
        cursor.executemany(
            "INSERT INTO width_trials(trial_ref,station_code,head_code,raw_mm,feed_mm,bias_cut,final_mm) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (trial_ref) DO NOTHING",examples(),
        )
