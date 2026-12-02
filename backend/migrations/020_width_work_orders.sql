CREATE TABLE binding_orders (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reference text NOT NULL UNIQUE,
    roll_code text NOT NULL REFERENCES binding_rolls,
    feed_mm double precision NOT NULL CHECK (feed_mm BETWEEN 2 AND 9),
    target_mm double precision NOT NULL CHECK (target_mm BETWEEN 5 AND 32),
    destination text NOT NULL,
    started_by bigint NOT NULL REFERENCES users,
    job_id bigint UNIQUE REFERENCES jobs,
    state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','full_sample','short_required','qualified','rejected','released')),
    suggested_station text REFERENCES stitch_stations,
    fit_digest text
);
CREATE UNIQUE INDEX one_active_binding_order ON binding_orders(roll_code)
    WHERE state IN ('queued','full_sample','short_required','qualified');
CREATE TABLE station_estimates (
    order_id bigint NOT NULL REFERENCES binding_orders,
    station_code text NOT NULL REFERENCES stitch_stations,
    random_intercept double precision NOT NULL,
    predicted_mm double precision NOT NULL CHECK (predicted_mm > 0),
    PRIMARY KEY (order_id,station_code)
);
