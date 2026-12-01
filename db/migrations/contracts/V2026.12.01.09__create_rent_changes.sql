CREATE TABLE contracts.rent_changes (
    id uuid NOT NULL,
    lease_id uuid NOT NULL,
    ipc_year int NOT NULL,
    effective_date date NOT NULL,
    previous_amount bigint NOT NULL,
    new_amount bigint NOT NULL,
    created_at timestamptz NOT NULL,
    CONSTRAINT rent_changes_pkey PRIMARY KEY (id),
    CONSTRAINT rent_changes_lease_id_fkey FOREIGN KEY (lease_id) REFERENCES contracts.leases (id),
    CONSTRAINT rent_changes_ipc_year_fkey FOREIGN KEY (ipc_year) REFERENCES contracts.ipc_rates (year),
    CONSTRAINT rent_changes_lease_id_effective_date_key UNIQUE (lease_id, effective_date)
);

CREATE INDEX rent_changes_ipc_year_idx ON contracts.rent_changes (ipc_year);
