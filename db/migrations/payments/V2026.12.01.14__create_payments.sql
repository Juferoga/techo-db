CREATE TABLE payments.payments (
    id uuid NOT NULL,
    invoice_id uuid NOT NULL,
    amount bigint NOT NULL,
    method text NOT NULL,
    reference text NOT NULL,
    idempotency_key text NOT NULL,
    request_hash text NOT NULL,
    response_body jsonb NOT NULL,
    paid_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL,
    CONSTRAINT payments_pkey PRIMARY KEY (id),
    CONSTRAINT payments_invoice_id_fkey FOREIGN KEY (invoice_id) REFERENCES payments.invoices (id),
    CONSTRAINT payments_idempotency_key_key UNIQUE (idempotency_key),
    CONSTRAINT payments_amount_check CHECK (amount > 0),
    CONSTRAINT payments_method_check
        CHECK (method IN ('SIMULATED_TRANSFER', 'SIMULATED_CARD', 'SIMULATED_CASH'))
);

CREATE INDEX payments_invoice_id_idx ON payments.payments (invoice_id);
