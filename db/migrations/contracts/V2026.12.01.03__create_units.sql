CREATE TABLE contracts.units (
    id uuid NOT NULL,
    building_id uuid NOT NULL,
    code text NOT NULL,
    type text NOT NULL,
    status text NOT NULL,
    area_m2 numeric(6,2) NOT NULL,
    bedrooms int NOT NULL,
    base_rent bigint NOT NULL,
    version bigint NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    CONSTRAINT units_pkey PRIMARY KEY (id),
    CONSTRAINT units_building_id_fkey FOREIGN KEY (building_id) REFERENCES contracts.buildings (id),
    CONSTRAINT units_building_id_code_key UNIQUE (building_id, code),
    CONSTRAINT units_type_check CHECK (type IN ('ROOM', 'STUDIO', 'APARTMENT')),
    CONSTRAINT units_status_check CHECK (status IN ('AVAILABLE', 'LEASED', 'UNDER_REPAIR'))
);
