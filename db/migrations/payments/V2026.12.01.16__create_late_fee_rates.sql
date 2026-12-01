CREATE TABLE payments.late_fee_rates (
    valid_from date NOT NULL,
    monthly_rate numeric(6,4) NOT NULL,
    CONSTRAINT late_fee_rates_pkey PRIMARY KEY (valid_from),
    CONSTRAINT late_fee_rates_monthly_rate_check CHECK (monthly_rate >= 0)
);
