CREATE TABLE payments.invoice_items (
    id uuid NOT NULL,
    invoice_id uuid NOT NULL,
    concept text NOT NULL,
    description text NOT NULL,
    amount bigint NOT NULL,
    CONSTRAINT invoice_items_pkey PRIMARY KEY (id),
    CONSTRAINT invoice_items_invoice_id_fkey FOREIGN KEY (invoice_id) REFERENCES payments.invoices (id),
    CONSTRAINT invoice_items_concept_check CHECK (concept IN ('RENT', 'LATE_INTEREST', 'OTHER'))
);

CREATE INDEX invoice_items_invoice_id_idx ON payments.invoice_items (invoice_id);
