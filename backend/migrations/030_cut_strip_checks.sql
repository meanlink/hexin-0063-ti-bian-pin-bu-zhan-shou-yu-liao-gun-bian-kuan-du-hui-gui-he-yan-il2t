CREATE TABLE cut_strip_checks (
    order_id bigint PRIMARY KEY REFERENCES binding_orders,
    station_code text NOT NULL,
    strip_code text NOT NULL UNIQUE,
    strip_kind text NOT NULL CHECK (strip_kind IN ('short','full')),
    length_cm integer NOT NULL CHECK (length_cm BETWEEN 12 AND 45),
    observed_mm double precision NOT NULL CHECK (observed_mm BETWEEN 2 AND 45),
    observed_by bigint NOT NULL REFERENCES users,
    accepted boolean NOT NULL,
    FOREIGN KEY (order_id,station_code) REFERENCES station_estimates
);
