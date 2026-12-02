CREATE TABLE machine_heads (
    code text PRIMARY KEY,
    label text NOT NULL
);

CREATE TABLE station_head_installations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    station_code text NOT NULL REFERENCES stitch_stations,
    head_code text NOT NULL REFERENCES machine_heads,
    installed_at timestamptz NOT NULL DEFAULT now(),
    removed_at timestamptz,
    CHECK (removed_at IS NULL OR removed_at > installed_at)
);
CREATE UNIQUE INDEX one_current_head_per_station ON station_head_installations(station_code)
    WHERE removed_at IS NULL;
CREATE UNIQUE INDEX one_current_station_per_head ON station_head_installations(head_code)
    WHERE removed_at IS NULL;
CREATE INDEX station_head_intervals ON station_head_installations(station_code, installed_at, removed_at);

-- Width trials belong to the physical head that sewed them, not to the table they sat on.
ALTER TABLE width_trials ADD COLUMN head_code text REFERENCES machine_heads;
ALTER TABLE width_trials ADD COLUMN seamed_at timestamptz;
CREATE INDEX width_trials_by_head ON width_trials(head_code);

-- forecast_version is the generation that must be calculated; applied_version is the
-- generation whose station estimates are currently stored on the order. A cut is only
-- allowed while the two agree, so a prediction from before a swap cannot authorise one.
ALTER TABLE binding_orders ADD COLUMN forecast_version integer NOT NULL DEFAULT 1;
ALTER TABLE binding_orders ADD COLUMN applied_version integer NOT NULL DEFAULT 0;
ALTER TABLE binding_orders ADD COLUMN suggested_head text REFERENCES machine_heads;
-- Orders that already have estimates were calculated under generation 1.
UPDATE binding_orders o SET applied_version=1
WHERE EXISTS (SELECT 1 FROM station_estimates e WHERE e.order_id=o.id);

-- A failed fit is retryable, so it must count as active on the roll and be an allowed state.
ALTER TABLE binding_orders DROP CONSTRAINT binding_orders_state_check;
ALTER TABLE binding_orders ADD CONSTRAINT binding_orders_state_check CHECK (
    state IN ('queued','full_sample','short_required','fit_failed','qualified','rejected','released'));
DROP INDEX one_active_binding_order;
CREATE UNIQUE INDEX one_active_binding_order ON binding_orders(roll_code)
    WHERE state IN ('queued','full_sample','short_required','fit_failed','qualified');

-- Station estimates are kept per forecast generation so an older prediction, an
-- already-cut strip and the audit trail stay readable after a swap triggers a new one.
ALTER TABLE station_estimates ADD COLUMN head_code text REFERENCES machine_heads;
ALTER TABLE station_estimates ADD COLUMN forecast_version integer NOT NULL DEFAULT 1;
ALTER TABLE cut_strip_checks ADD COLUMN head_code text REFERENCES machine_heads;
ALTER TABLE cut_strip_checks ADD COLUMN forecast_version integer NOT NULL DEFAULT 1;
ALTER TABLE cut_strip_checks DROP CONSTRAINT cut_strip_checks_order_id_station_code_fkey;
ALTER TABLE station_estimates DROP CONSTRAINT station_estimates_pkey;
ALTER TABLE station_estimates ADD CONSTRAINT station_estimates_pkey
    PRIMARY KEY (order_id, station_code, forecast_version);
ALTER TABLE cut_strip_checks ADD CONSTRAINT cut_strip_checks_estimate_fkey
    FOREIGN KEY (order_id, station_code, forecast_version)
    REFERENCES station_estimates(order_id, station_code, forecast_version);

CREATE TABLE width_debits (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    roll_code text NOT NULL REFERENCES binding_rolls,
    order_id bigint REFERENCES binding_orders,
    amount_cm integer NOT NULL CHECK (amount_cm > 0),
    purpose text NOT NULL CHECK (purpose IN ('sample', 'release')),
    station_code text REFERENCES stitch_stations,
    head_code text REFERENCES machine_heads,
    forecast_version integer,
    idempotency_key text UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);
