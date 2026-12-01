CREATE TABLE contracts.lease_documents (
    id uuid NOT NULL,
    lease_id uuid NOT NULL,
    kind text NOT NULL,
    object_key text NOT NULL,
    file_name text NOT NULL,
    created_at timestamptz NOT NULL,
    CONSTRAINT lease_documents_pkey PRIMARY KEY (id),
    CONSTRAINT lease_documents_lease_id_fkey FOREIGN KEY (lease_id) REFERENCES contracts.leases (id),
    CONSTRAINT lease_documents_object_key_key UNIQUE (object_key),
    CONSTRAINT lease_documents_kind_check CHECK (kind IN ('CONTRACT', 'IDENTIFICATION', 'OTHER'))
);

CREATE INDEX lease_documents_lease_id_idx ON contracts.lease_documents (lease_id);
