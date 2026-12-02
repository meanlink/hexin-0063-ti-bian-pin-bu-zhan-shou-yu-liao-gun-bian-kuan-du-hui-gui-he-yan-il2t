from domain.demo import STATIONS, examples


def seed(conn):
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO binding_rolls(code,pattern,raw_mm,bias_cut,length_cm) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT (code) DO NOTHING",
            [("ROLL-NAR-3","鹅黄碎点短边料",20.5,True,150),("ROLL-WIDE-7","条纹斜裁边料",30.2,True,258)],
        )
        cursor.executemany(
            "INSERT INTO stitch_stations(code,label) VALUES (%s,%s) ON CONFLICT (code) DO NOTHING",
            [(code,title) for code,title,_ in STATIONS],
        )
        cursor.executemany(
            "INSERT INTO width_trials(trial_ref,station_code,raw_mm,feed_mm,bias_cut,final_mm) VALUES (%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (trial_ref) DO NOTHING",examples(),
        )
