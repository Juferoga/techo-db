CREATE TABLE bot.chat_links (
    user_id text NOT NULL,
    chat_id bigint NOT NULL,
    linked_at timestamptz NOT NULL,
    CONSTRAINT chat_links_pkey PRIMARY KEY (user_id),
    CONSTRAINT chat_links_chat_id_key UNIQUE (chat_id)
);
