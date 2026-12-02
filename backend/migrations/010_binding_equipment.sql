CREATE TABLE binding_rolls (
    code text PRIMARY KEY,
    pattern text NOT NULL,
    raw_mm double precision NOT NULL CHECK (raw_mm BETWEEN 12 AND 45),
    bias_cut boolean NOT NULL,
    length_cm integer NOT NULL CHECK (length_cm >= 0)
);
CREATE TABLE stitch_stations (
    code text PRIMARY KEY,
    label text NOT NULL
);
CREATE TABLE width_trials (
    trial_ref text PRIMARY KEY,
    station_code text NOT NULL REFERENCES stitch_stations,
    raw_mm double precision NOT NULL CHECK (raw_mm BETWEEN 12 AND 45),
    feed_mm double precision NOT NULL CHECK (feed_mm BETWEEN 2 AND 9),
    bias_cut boolean NOT NULL,
    final_mm double precision NOT NULL CHECK (final_mm BETWEEN 2 AND 45)
);
