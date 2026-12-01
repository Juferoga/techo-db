CREATE TABLE maintenance.outbox_events (
    event_id uuid NOT NULL,
    event_type text NOT NULL,
    version int NOT NULL,
    occurred_at timestamptz NOT NULL,
    request_id text NOT NULL,
    traceparent text NOT NULL,
    payload jsonb NOT NULL,
    published_at timestamptz,
    attempts int NOT NULL DEFAULT 0,
    last_error text,
    CONSTRAINT outbox_events_pkey PRIMARY KEY (event_id)
);

CREATE INDEX outbox_events_pending_idx ON maintenance.outbox_events (occurred_at) WHERE published_at IS NULL;
