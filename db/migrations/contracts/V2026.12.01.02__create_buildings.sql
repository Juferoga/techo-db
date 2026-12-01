CREATE TABLE contracts.buildings (
    id uuid NOT NULL,
    owner_user_id text NOT NULL,
    name text NOT NULL,
    address text NOT NULL,
    city text NOT NULL,
    campus text NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    CONSTRAINT buildings_pkey PRIMARY KEY (id),
    CONSTRAINT buildings_campus_check
        CHECK (campus IN ('INGENIERIA', 'MACARENA', 'TECNOLOGICA', 'VIVERO', 'ASAB', 'BOSA'))
);
