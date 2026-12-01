CREATE TABLE contracts.leases (
    id uuid NOT NULL,
    unit_id uuid NOT NULL,
    tenant_user_id text NOT NULL,
    rent_amount bigint NOT NULL,
    payment_day int NOT NULL,
    start_date date NOT NULL,
    end_date date NOT NULL,
    status text NOT NULL,
    terminated_at timestamptz,
    termination_reason text,
    version bigint NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    CONSTRAINT leases_pkey PRIMARY KEY (id),
    CONSTRAINT leases_unit_id_fkey FOREIGN KEY (unit_id) REFERENCES contracts.units (id),
    CONSTRAINT leases_status_check CHECK (status IN ('DRAFT', 'ACTIVE', 'TERMINATED', 'EXPIRED')),
    CONSTRAINT leases_payment_day_check CHECK (payment_day BETWEEN 1 AND 28),
    CONSTRAINT leases_period_check CHECK (end_date > start_date)
);

CREATE INDEX leases_unit_id_idx ON contracts.leases (unit_id);

CREATE UNIQUE INDEX leases_active_unit_key ON contracts.leases (unit_id) WHERE status = 'ACTIVE';
