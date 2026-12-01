CREATE TABLE maintenance.requests (
    id uuid NOT NULL,
    unit_id uuid NOT NULL,
    lease_id uuid NOT NULL,
    tenant_user_id text NOT NULL,
    owner_user_id text NOT NULL,
    technician_user_id text,
    category text NOT NULL,
    priority text NOT NULL,
    description text NOT NULL,
    status text NOT NULL,
    channel text NOT NULL,
    closing_notes text,
    closed_at timestamptz,
    version bigint NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    CONSTRAINT requests_pkey PRIMARY KEY (id),
    CONSTRAINT requests_category_check
        CHECK (category IN ('PLUMBING', 'ELECTRICAL', 'APPLIANCE', 'STRUCTURE', 'OTHER')),
    CONSTRAINT requests_priority_check CHECK (priority IN ('LOW', 'MEDIUM', 'HIGH')),
    CONSTRAINT requests_status_check
        CHECK (status IN ('OPEN', 'ASSIGNED', 'IN_PROGRESS', 'CLOSED', 'CANCELLED')),
    CONSTRAINT requests_channel_check CHECK (channel IN ('web', 'admin', 'bot'))
);
