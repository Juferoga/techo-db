CREATE TABLE bot.link_codes (
    code text NOT NULL,
    user_id text NOT NULL,
    expires_at timestamptz NOT NULL,
    used_at timestamptz,
    CONSTRAINT link_codes_pkey PRIMARY KEY (code)
);
