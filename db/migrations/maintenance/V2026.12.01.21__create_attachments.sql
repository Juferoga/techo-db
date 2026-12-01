CREATE TABLE maintenance.attachments (
    id uuid NOT NULL,
    request_id uuid NOT NULL,
    kind text NOT NULL,
    status text NOT NULL,
    object_key text NOT NULL,
    content_type text NOT NULL,
    uploaded_by text NOT NULL,
    created_at timestamptz NOT NULL,
    CONSTRAINT attachments_pkey PRIMARY KEY (id),
    CONSTRAINT attachments_request_id_fkey FOREIGN KEY (request_id) REFERENCES maintenance.requests (id),
    CONSTRAINT attachments_object_key_key UNIQUE (object_key),
    CONSTRAINT attachments_kind_check CHECK (kind IN ('REPORT', 'EVIDENCE')),
    CONSTRAINT attachments_status_check CHECK (status IN ('PENDING', 'CONFIRMED'))
);

CREATE INDEX attachments_request_id_idx ON maintenance.attachments (request_id);
