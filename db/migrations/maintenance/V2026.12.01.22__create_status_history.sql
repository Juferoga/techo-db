CREATE TABLE maintenance.status_history (
    id uuid NOT NULL,
    request_id uuid NOT NULL,
    from_status text,
    to_status text NOT NULL,
    changed_by text NOT NULL,
    note text,
    changed_at timestamptz NOT NULL,
    CONSTRAINT status_history_pkey PRIMARY KEY (id),
    CONSTRAINT status_history_request_id_fkey
        FOREIGN KEY (request_id) REFERENCES maintenance.requests (id),
    CONSTRAINT status_history_from_status_check
        CHECK (from_status IN ('OPEN', 'ASSIGNED', 'IN_PROGRESS', 'CLOSED', 'CANCELLED')),
    CONSTRAINT status_history_to_status_check
        CHECK (to_status IN ('OPEN', 'ASSIGNED', 'IN_PROGRESS', 'CLOSED', 'CANCELLED'))
);

CREATE INDEX status_history_request_id_idx ON maintenance.status_history (request_id);
