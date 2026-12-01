CREATE TABLE contracts.guarantors (
    id uuid NOT NULL,
    lease_id uuid NOT NULL,
    full_name text NOT NULL,
    document_number text NOT NULL,
    phone text NOT NULL,
    email text NOT NULL,
    CONSTRAINT guarantors_pkey PRIMARY KEY (id),
    CONSTRAINT guarantors_lease_id_fkey FOREIGN KEY (lease_id) REFERENCES contracts.leases (id)
);

CREATE INDEX guarantors_lease_id_idx ON contracts.guarantors (lease_id);
