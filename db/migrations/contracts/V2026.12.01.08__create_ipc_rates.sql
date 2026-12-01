CREATE TABLE contracts.ipc_rates (
    year int NOT NULL,
    percentage numeric(5,2) NOT NULL,
    CONSTRAINT ipc_rates_pkey PRIMARY KEY (year)
);
