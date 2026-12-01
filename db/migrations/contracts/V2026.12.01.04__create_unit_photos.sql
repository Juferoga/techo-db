CREATE TABLE contracts.unit_photos (
    id uuid NOT NULL,
    unit_id uuid NOT NULL,
    object_key text NOT NULL,
    content_type text NOT NULL,
    created_at timestamptz NOT NULL,
    CONSTRAINT unit_photos_pkey PRIMARY KEY (id),
    CONSTRAINT unit_photos_unit_id_fkey FOREIGN KEY (unit_id) REFERENCES contracts.units (id),
    CONSTRAINT unit_photos_object_key_key UNIQUE (object_key)
);

CREATE INDEX unit_photos_unit_id_idx ON contracts.unit_photos (unit_id);
