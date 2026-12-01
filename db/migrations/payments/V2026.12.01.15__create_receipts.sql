CREATE TABLE payments.receipts (
    id uuid NOT NULL,
    payment_id uuid NOT NULL,
    number text NOT NULL,
    object_key text NOT NULL,
    status text NOT NULL,
    attempts int NOT NULL DEFAULT 0,
    last_error text,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    CONSTRAINT receipts_pkey PRIMARY KEY (id),
    CONSTRAINT receipts_payment_id_fkey FOREIGN KEY (payment_id) REFERENCES payments.payments (id),
    CONSTRAINT receipts_payment_id_key UNIQUE (payment_id),
    CONSTRAINT receipts_number_key UNIQUE (number),
    CONSTRAINT receipts_status_check CHECK (status IN ('REQUESTED', 'READY', 'FAILED'))
);
