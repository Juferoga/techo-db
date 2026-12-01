from typing import NamedTuple, Optional

TYPE_ALIASES = {"timestamptz": "timestamp with time zone", "int": "integer",
                "char(7)": "character(7)"}


class Column(NamedTuple):
    name: str
    type: str
    nullable: bool
    default: str


class Table(NamedTuple):
    columns: tuple
    primary: str
    unique: tuple
    foreign: tuple
    checks: tuple
    indexes: tuple


class Index(NamedTuple):
    columns: str
    unique: bool = False
    predicate: Optional[str] = None


def column(definition):
    name, kind, *flags = definition.split()
    defaults = [flag[1:] for flag in flags if flag.startswith("=")]
    return Column(name, TYPE_ALIASES.get(kind, kind), "?" in flags,
                  defaults[0] if defaults else "")


def table(*definitions, primary="id", unique=(), foreign=(), checks=(), indexes=()):
    return Table(tuple(column(definition) for definition in definitions), primary, unique,
                 foreign, checks, indexes)


def timestamps(*names):
    return tuple(f"{name} timestamptz" for name in names)


OUTBOX = table(
    "event_id uuid", "event_type text", "version int", "occurred_at timestamptz",
    "request_id text", "traceparent text", "payload jsonb", "published_at timestamptz ?",
    "attempts int =0", "last_error text ?", primary="event_id",
    indexes=(Index("occurred_at", predicate="(published_at IS NULL)"),))

PROCESSED_EVENTS = table("event_id uuid", "processed_at timestamptz", primary="event_id")

MODEL = {
    "contracts": {
        "buildings": table(
            "id uuid", "owner_user_id text", "name text", "address text", "city text",
            "campus text", *timestamps("created_at", "updated_at"),
            checks=("buildings_campus_check",)),
        "units": table(
            "id uuid", "building_id uuid", "code text", "type text", "status text",
            "area_m2 numeric(6,2)", "bedrooms int", "base_rent bigint", "version bigint",
            *timestamps("created_at", "updated_at"),
            unique=("building_id,code",),
            foreign=(("building_id", "contracts.buildings", "id"),),
            checks=("units_type_check", "units_status_check")),
        "unit_photos": table(
            "id uuid", "unit_id uuid", "object_key text", "content_type text",
            "created_at timestamptz",
            unique=("object_key",), foreign=(("unit_id", "contracts.units", "id"),),
            indexes=(Index("unit_id"),)),
        "leases": table(
            "id uuid", "unit_id uuid", "tenant_user_id text", "rent_amount bigint",
            "payment_day int", "start_date date", "end_date date", "status text",
            "terminated_at timestamptz ?", "termination_reason text ?", "version bigint",
            *timestamps("created_at", "updated_at"),
            foreign=(("unit_id", "contracts.units", "id"),),
            checks=("leases_status_check", "leases_payment_day_check", "leases_period_check"),
            indexes=(Index("unit_id"),
                     Index("unit_id", unique=True, predicate="(status = 'ACTIVE'::text)"))),
        "guarantors": table(
            "id uuid", "lease_id uuid", "full_name text", "document_number text",
            "phone text", "email text",
            foreign=(("lease_id", "contracts.leases", "id"),), indexes=(Index("lease_id"),)),
        "lease_documents": table(
            "id uuid", "lease_id uuid", "kind text", "object_key text", "file_name text",
            "created_at timestamptz",
            unique=("object_key",), foreign=(("lease_id", "contracts.leases", "id"),),
            checks=("lease_documents_kind_check",), indexes=(Index("lease_id"),)),
        "ipc_rates": table("year int", "percentage numeric(5,2)", primary="year"),
        "rent_changes": table(
            "id uuid", "lease_id uuid", "ipc_year int", "effective_date date",
            "previous_amount bigint", "new_amount bigint", "created_at timestamptz",
            unique=("lease_id,effective_date",),
            foreign=(("lease_id", "contracts.leases", "id"),
                     ("ipc_year", "contracts.ipc_rates", "year")),
            indexes=(Index("ipc_year"),)),
        "outbox_events": OUTBOX,
    },
    "payments": {
        "invoices": table(
            "id uuid", "lease_id uuid", "unit_id uuid", "tenant_user_id text",
            "owner_user_id text", "period char(7)", "issue_date date", "due_date date",
            "total_amount bigint", "paid_amount bigint =0", "status text", "version bigint",
            *timestamps("created_at", "updated_at"),
            unique=("lease_id,period",),
            checks=("invoices_period_check", "invoices_status_check",
                    "invoices_paid_amount_check")),
        "invoice_items": table(
            "id uuid", "invoice_id uuid", "concept text", "description text", "amount bigint",
            foreign=(("invoice_id", "payments.invoices", "id"),),
            checks=("invoice_items_concept_check",), indexes=(Index("invoice_id"),)),
        "payments": table(
            "id uuid", "invoice_id uuid", "amount bigint", "method text", "reference text",
            "idempotency_key text", "request_hash text", "response_body jsonb",
            *timestamps("paid_at", "created_at"),
            unique=("idempotency_key",),
            foreign=(("invoice_id", "payments.invoices", "id"),),
            checks=("payments_amount_check", "payments_method_check"),
            indexes=(Index("invoice_id"),)),
        "receipts": table(
            "id uuid", "payment_id uuid", "number text", "object_key text", "status text",
            "attempts int =0", "last_error text ?", *timestamps("created_at", "updated_at"),
            unique=("payment_id", "number"),
            foreign=(("payment_id", "payments.payments", "id"),),
            checks=("receipts_status_check",)),
        "late_fee_rates": table(
            "valid_from date", "monthly_rate numeric(6,4)", primary="valid_from",
            checks=("late_fee_rates_monthly_rate_check",)),
        "outbox_events": OUTBOX,
        "processed_events": PROCESSED_EVENTS,
    },
    "maintenance": {
        "requests": table(
            "id uuid", "unit_id uuid", "lease_id uuid", "tenant_user_id text",
            "owner_user_id text", "technician_user_id text ?", "category text",
            "priority text", "description text", "status text", "channel text",
            "closing_notes text ?", "closed_at timestamptz ?", "version bigint",
            *timestamps("created_at", "updated_at"),
            checks=("requests_category_check", "requests_priority_check",
                    "requests_status_check", "requests_channel_check")),
        "attachments": table(
            "id uuid", "request_id uuid", "kind text", "status text", "object_key text",
            "content_type text", "uploaded_by text", "created_at timestamptz",
            unique=("object_key",),
            foreign=(("request_id", "maintenance.requests", "id"),),
            checks=("attachments_kind_check", "attachments_status_check"),
            indexes=(Index("request_id"),)),
        "status_history": table(
            "id uuid", "request_id uuid", "from_status text ?", "to_status text",
            "changed_by text", "note text ?", "changed_at timestamptz",
            foreign=(("request_id", "maintenance.requests", "id"),),
            checks=("status_history_from_status_check", "status_history_to_status_check"),
            indexes=(Index("request_id"),)),
        "outbox_events": OUTBOX,
    },
    "bot": {
        "chat_links": table(
            "user_id text", "chat_id bigint", "linked_at timestamptz", primary="user_id",
            unique=("chat_id",)),
        "link_codes": table(
            "code text", "user_id text", "expires_at timestamptz", "used_at timestamptz ?",
            primary="code"),
    },
    "notifications": {
        "processed_events": PROCESSED_EVENTS,
    },
}


def qualified_tables():
    return {f"{schema}.{name}": definition
            for schema, tables in MODEL.items() for name, definition in tables.items()}
