OMIT = object()
MOMENT = "2026-01-15 10:00:00-05"


def identifier(number):
    return f"00000000-0000-4000-8000-{number:012d}"


BUILDING, UNIT, LEASE, INVOICE, PAYMENT, REQUEST = (identifier(number) for number in range(1, 7))
STAMPS = {"created_at": MOMENT, "updated_at": MOMENT}
OUTBOX_ROW = {"event_id": identifier(90), "event_type": "dbtest.happened", "version": 1,
              "occurred_at": MOMENT, "request_id": "dbtest-request", "traceparent": "dbtest-trace",
              "payload": '{"amount": 1}', "published_at": OMIT, "attempts": OMIT,
              "last_error": OMIT}
PROCESSED_ROW = {"event_id": identifier(91), "processed_at": MOMENT}

ROWS = {
    "contracts.buildings": {"id": BUILDING, "owner_user_id": "propietario.demo",
                            "name": "Edificio de prueba", "address": "Calle falsa 1",
                            "city": "Ciudad de prueba", "campus": "INGENIERIA", **STAMPS},
    "contracts.units": {"id": UNIT, "building_id": BUILDING, "code": "101", "type": "ROOM",
                        "status": "AVAILABLE", "area_m2": "12.50", "bedrooms": 1,
                        "base_rent": 600000, "version": 0, **STAMPS},
    "contracts.unit_photos": {"id": identifier(10), "unit_id": UNIT, "object_key": "units/a",
                              "content_type": "image/png", "created_at": MOMENT},
    "contracts.leases": {"id": LEASE, "unit_id": UNIT, "tenant_user_id": "inquilino.demo",
                         "rent_amount": 600000, "payment_day": 5, "start_date": "2026-01-01",
                         "end_date": "2026-12-31", "status": "ACTIVE", "terminated_at": OMIT,
                         "termination_reason": OMIT, "version": 0, **STAMPS},
    "contracts.guarantors": {"id": identifier(11), "lease_id": LEASE,
                             "full_name": "Persona de Prueba", "document_number": "0000000000",
                             "phone": "0000000", "email": "codeudor@techo.test"},
    "contracts.lease_documents": {"id": identifier(12), "lease_id": LEASE, "kind": "CONTRACT",
                                  "object_key": "leases/a", "file_name": "contrato.pdf",
                                  "created_at": MOMENT},
    "contracts.ipc_rates": {"year": 2025, "percentage": "5.10"},
    "contracts.rent_changes": {"id": identifier(13), "lease_id": LEASE, "ipc_year": 2025,
                               "effective_date": "2027-01-01", "previous_amount": 600000,
                               "new_amount": 630600, "created_at": MOMENT},
    "contracts.outbox_events": OUTBOX_ROW,
    "payments.invoices": {"id": INVOICE, "lease_id": LEASE, "unit_id": UNIT,
                          "tenant_user_id": "inquilino.demo",
                          "owner_user_id": "propietario.demo", "period": "2026-01",
                          "issue_date": "2026-01-01", "due_date": "2026-01-05",
                          "total_amount": 600000, "paid_amount": OMIT, "status": "PENDING",
                          "version": 0, **STAMPS},
    "payments.invoice_items": {"id": identifier(20), "invoice_id": INVOICE, "concept": "RENT",
                               "description": "Canon", "amount": 600000},
    "payments.payments": {"id": PAYMENT, "invoice_id": INVOICE, "amount": 1000,
                          "method": "SIMULATED_TRANSFER", "reference": "REF-1",
                          "idempotency_key": "dbtest-key-1", "request_hash": "dbtest-hash",
                          "response_body": '{"status": "ok"}', "paid_at": MOMENT,
                          "created_at": MOMENT},
    "payments.receipts": {"id": identifier(21), "payment_id": PAYMENT, "number": "R-1",
                          "object_key": f"receipts/{PAYMENT}.pdf", "status": "REQUESTED",
                          "attempts": OMIT, "last_error": OMIT, **STAMPS},
    "payments.late_fee_rates": {"valid_from": "2026-01-01", "monthly_rate": "0.0150"},
    "payments.outbox_events": OUTBOX_ROW,
    "payments.processed_events": PROCESSED_ROW,
    "maintenance.requests": {"id": REQUEST, "unit_id": UNIT, "lease_id": LEASE,
                             "tenant_user_id": "inquilino.demo",
                             "owner_user_id": "propietario.demo", "technician_user_id": OMIT,
                             "category": "PLUMBING", "priority": "LOW",
                             "description": "Gotea el lavamanos", "status": "OPEN",
                             "channel": "web", "closing_notes": OMIT, "closed_at": OMIT,
                             "version": 0, **STAMPS},
    "maintenance.attachments": {"id": identifier(30), "request_id": REQUEST, "kind": "REPORT",
                                "status": "PENDING", "object_key": "maintenance/a",
                                "content_type": "image/png", "uploaded_by": "inquilino.demo",
                                "created_at": MOMENT},
    "maintenance.status_history": {"id": identifier(31), "request_id": REQUEST,
                                   "from_status": OMIT, "to_status": "OPEN",
                                   "changed_by": "inquilino.demo", "note": OMIT,
                                   "changed_at": MOMENT},
    "maintenance.outbox_events": OUTBOX_ROW,
    "bot.chat_links": {"user_id": "inquilino.demo", "chat_id": 1000, "linked_at": MOMENT},
    "bot.link_codes": {"code": "dbtest-code", "user_id": "inquilino.demo",
                       "expires_at": MOMENT, "used_at": OMIT},
    "notifications.processed_events": PROCESSED_ROW,
}

LEASE_CHAIN = ("contracts.buildings", "contracts.units", "contracts.leases")
PARENTS = {
    "contracts.units": ("contracts.buildings",),
    "contracts.unit_photos": ("contracts.buildings", "contracts.units"),
    "contracts.leases": ("contracts.buildings", "contracts.units"),
    "contracts.guarantors": LEASE_CHAIN,
    "contracts.lease_documents": LEASE_CHAIN,
    "contracts.rent_changes": (*LEASE_CHAIN, "contracts.ipc_rates"),
    "payments.invoice_items": ("payments.invoices",),
    "payments.payments": ("payments.invoices",),
    "payments.receipts": ("payments.invoices", "payments.payments"),
    "maintenance.attachments": ("maintenance.requests",),
    "maintenance.status_history": ("maintenance.requests",),
}


def literal(value):
    if value is None:
        return "NULL"
    if isinstance(value, int):
        return str(value)
    return "'" + value.replace("'", "''") + "'"


def insert(table, /, **changes):
    row = {name: value for name, value in {**ROWS[table], **changes}.items()
           if value is not OMIT}
    return (f"INSERT INTO {table} ({', '.join(row)}) "
            f"VALUES ({', '.join(literal(value) for value in row.values())})")


def parents(table):
    return [insert(parent) for parent in PARENTS.get(table, ())]
