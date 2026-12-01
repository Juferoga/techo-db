CREATE TABLE notifications.processed_events (
    event_id uuid NOT NULL,
    processed_at timestamptz NOT NULL,
    CONSTRAINT processed_events_pkey PRIMARY KEY (event_id)
);
