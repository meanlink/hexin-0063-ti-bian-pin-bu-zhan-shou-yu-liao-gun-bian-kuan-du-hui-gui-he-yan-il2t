CREATE TABLE binding_releases (
    order_id bigint PRIMARY KEY REFERENCES cut_strip_checks,
    ticket text NOT NULL UNIQUE,
    length_cm integer NOT NULL CHECK (length_cm > 0),
    verifier bigint NOT NULL REFERENCES users,
    released_at timestamptz NOT NULL DEFAULT now()
);
