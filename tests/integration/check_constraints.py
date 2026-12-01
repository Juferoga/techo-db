import re
import unittest
from typing import NamedTuple

from tests.integration import environment
from tests.integration.expected_model import qualified_tables
from tests.integration.sample_rows import OMIT, ROWS, identifier, insert, parents

DONE = "00000"
NOT_NULL, FOREIGN_KEY, UNIQUE, CHECK = "23502", "23503", "23505", "23514"
TOO_LONG, BAD_TEXT = "22001", "22P02"
OTHER_ID = identifier(99)
REQUEST_STATES = ("OPEN", "ASSIGNED", "IN_PROGRESS", "CLOSED", "CANCELLED")

ALLOWED_VALUES = (
    ("contracts.buildings", "campus", "buildings_campus_check",
     ("INGENIERIA", "MACARENA", "TECNOLOGICA", "VIVERO", "ASAB", "BOSA"),
     ("CENTRO", "ingenieria", "")),
    ("contracts.units", "type", "units_type_check",
     ("ROOM", "STUDIO", "APARTMENT"), ("HOUSE", "room")),
    ("contracts.units", "status", "units_status_check",
     ("AVAILABLE", "LEASED", "UNDER_REPAIR"), ("FREE",)),
    ("contracts.leases", "status", "leases_status_check",
     ("DRAFT", "ACTIVE", "TERMINATED", "EXPIRED"), ("CANCELLED",)),
    ("contracts.leases", "payment_day", "leases_payment_day_check",
     (1, 28), (0, 29, -1)),
    ("contracts.lease_documents", "kind", "lease_documents_kind_check",
     ("CONTRACT", "IDENTIFICATION", "OTHER"), ("RECEIPT",)),
    ("payments.invoices", "period", "invoices_period_check",
     ("2026-01", "2026-09", "2026-10", "2026-12"),
     ("2026-00", "2026-13", "202601", "2026/01", "26-01", "2026-1", "aaaa-01")),
    ("payments.invoices", "status", "invoices_status_check",
     ("PENDING", "PARTIAL", "PAID", "OVERDUE"), ("CANCELLED",)),
    ("payments.invoices", "paid_amount", "invoices_paid_amount_check",
     (0, 1, 600000), (-1, 600001)),
    ("payments.invoice_items", "concept", "invoice_items_concept_check",
     ("RENT", "LATE_INTEREST", "OTHER"), ("DISCOUNT",)),
    ("payments.payments", "amount", "payments_amount_check", (1, 600000), (0, -1)),
    ("payments.payments", "method", "payments_method_check",
     ("SIMULATED_TRANSFER", "SIMULATED_CARD", "SIMULATED_CASH"), ("CASH",)),
    ("payments.receipts", "status", "receipts_status_check",
     ("REQUESTED", "READY", "FAILED"), ("PENDING",)),
    ("payments.late_fee_rates", "monthly_rate", "late_fee_rates_monthly_rate_check",
     ("0.0000", "99.9999"), ("-0.0001",)),
    ("maintenance.requests", "category", "requests_category_check",
     ("PLUMBING", "ELECTRICAL", "APPLIANCE", "STRUCTURE", "OTHER"), ("PAINT",)),
    ("maintenance.requests", "priority", "requests_priority_check",
     ("LOW", "MEDIUM", "HIGH"), ("URGENT",)),
    ("maintenance.requests", "status", "requests_status_check", REQUEST_STATES, ("DONE",)),
    ("maintenance.requests", "channel", "requests_channel_check",
     ("web", "admin", "bot"), ("WEB", "job")),
    ("maintenance.attachments", "kind", "attachments_kind_check",
     ("REPORT", "EVIDENCE"), ("OTHER",)),
    ("maintenance.attachments", "status", "attachments_status_check",
     ("PENDING", "CONFIRMED"), ("READY",)),
    ("maintenance.status_history", "from_status", "status_history_from_status_check",
     (None, *REQUEST_STATES), ("DONE",)),
    ("maintenance.status_history", "to_status", "status_history_to_status_check",
     REQUEST_STATES, ("DONE",)),
)


class Case(NamedTuple):
    schema: str
    name: str
    setup: list
    statement: str
    state: str = DONE
    mentions: str = ""


def row_case(label, table, /, state=DONE, mentions="", before=(), **changes):
    return Case(table.split(".")[0], label,
                [*parents(table), *(insert(table, **earlier) for earlier in before)],
                insert(table, **changes), state, mentions)


def allowed_value_cases():
    for table, column, constraint, valid, invalid in ALLOWED_VALUES:
        for value in valid:
            yield row_case(f"{table}.{column} admite {value!r}", table, **{column: value})
        for value in invalid:
            yield row_case(f"{table}.{column} rechaza {value!r}", table, CHECK,
                           f'"{constraint}"', **{column: value})


def required_value_cases():
    for table, definition in qualified_tables().items():
        yield row_case(f"{table} admite la fila de ejemplo", table)
        for column in definition.columns:
            if column.nullable:
                yield row_case(f"{table}.{column.name} admite nulo", table,
                               **{column.name: None})
            else:
                yield row_case(f"{table}.{column.name} rechaza nulo", table, NOT_NULL,
                               f'"{column.name}"', **{column.name: None})


def duplicate(name, table, constraint, **changes):
    return row_case(name, table, UNIQUE, f'"{constraint}"', before=({},), **changes)


def distinct(name, table, **changes):
    return row_case(name, table, before=({},), **changes)


def uniqueness_cases():
    yield duplicate("código repetido en el edificio", "contracts.units",
                    "units_building_id_code_key", id=OTHER_ID)
    yield distinct("otro código en el edificio", "contracts.units", id=OTHER_ID, code="102")
    other_building = [insert("contracts.buildings"),
                      insert("contracts.buildings", id=OTHER_ID), insert("contracts.units")]
    yield Case("contracts", "mismo código en otro edificio", other_building,
               insert("contracts.units", id=identifier(98), building_id=OTHER_ID))
    for table, constraint in (("contracts.unit_photos", "unit_photos_object_key_key"),
                              ("contracts.lease_documents", "lease_documents_object_key_key"),
                              ("maintenance.attachments", "attachments_object_key_key")):
        yield duplicate(f"{table} con la misma llave de objeto", table, constraint, id=OTHER_ID)
    yield duplicate("dos contratos activos en una unidad", "contracts.leases",
                    "leases_active_unit_key", id=OTHER_ID)
    for status in ("DRAFT", "TERMINATED", "EXPIRED"):
        yield distinct(f"un contrato {status} junto al activo", "contracts.leases",
                       id=OTHER_ID, status=status)
        yield row_case(f"dos contratos {status} en una unidad", "contracts.leases",
                       before=({"status": status},), id=OTHER_ID, status=status)
    yield Case(
        "contracts", "activar un borrador con otro contrato activo",
        [*parents("contracts.leases"), insert("contracts.leases"),
         insert("contracts.leases", id=OTHER_ID, status="DRAFT")],
        f"UPDATE contracts.leases SET status = 'ACTIVE' WHERE id = '{OTHER_ID}'",
        UNIQUE, '"leases_active_unit_key"')
    yield Case(
        "contracts", "contratos activos en unidades distintas",
        [*parents("contracts.leases"), insert("contracts.units", id=identifier(97), code="102"),
         insert("contracts.leases")],
        insert("contracts.leases", id=OTHER_ID, unit_id=identifier(97)))
    yield duplicate("año de IPC repetido", "contracts.ipc_rates", "ipc_rates_pkey")
    yield duplicate("dos cambios de canon el mismo día", "contracts.rent_changes",
                    "rent_changes_lease_id_effective_date_key", id=OTHER_ID)
    yield distinct("cambios de canon en días distintos", "contracts.rent_changes",
                   id=OTHER_ID, effective_date="2028-01-01")
    yield duplicate("dos cuentas del contrato en el periodo", "payments.invoices",
                    "invoices_lease_id_period_key", id=OTHER_ID)
    yield distinct("el mismo contrato en otro periodo", "payments.invoices",
                   id=OTHER_ID, period="2026-02")
    yield distinct("otro contrato en el mismo periodo", "payments.invoices",
                   id=OTHER_ID, lease_id=OTHER_ID)
    yield duplicate("llave de idempotencia repetida", "payments.payments",
                    "payments_idempotency_key_key", id=OTHER_ID)
    yield distinct("dos pagos de la misma cuenta", "payments.payments",
                   id=OTHER_ID, idempotency_key="dbtest-key-2")
    second_payment = [*parents("payments.receipts"), insert("payments.receipts"),
                      insert("payments.payments", id=OTHER_ID, idempotency_key="dbtest-key-2")]
    yield duplicate("dos recibos del mismo pago", "payments.receipts",
                    "receipts_payment_id_key", id=OTHER_ID, number="R-2")
    yield Case("payments", "número de recibo repetido", second_payment,
               insert("payments.receipts", id=identifier(96), payment_id=OTHER_ID),
               UNIQUE, '"receipts_number_key"')
    yield duplicate("tasa de mora repetida en la fecha", "payments.late_fee_rates",
                    "late_fee_rates_pkey")
    for schema in ("contracts", "payments", "maintenance"):
        yield duplicate(f"evento repetido en el outbox de {schema}", f"{schema}.outbox_events",
                        "outbox_events_pkey")
    for schema in ("payments", "notifications"):
        yield duplicate(f"evento procesado dos veces en {schema}", f"{schema}.processed_events",
                        "processed_events_pkey")
    yield duplicate("dos chats para un usuario", "bot.chat_links", "chat_links_pkey",
                    chat_id=1001)
    yield duplicate("un chat para dos usuarios", "bot.chat_links", "chat_links_chat_id_key",
                    user_id="tecnico.demo")
    yield duplicate("código de enlace repetido", "bot.link_codes", "link_codes_pkey")


def reference_cases():
    for table, definition in qualified_tables().items():
        for column, _, _ in definition.foreign:
            missing = 1900 if column == "ipc_year" else identifier(95)
            yield row_case(f"{table}.{column} sin fila referida", table, FOREIGN_KEY,
                           f'"{table.split(".")[1]}_{column}_fkey"', **{column: missing})
    yield Case("contracts", "borrar un edificio con unidades",
               [insert("contracts.buildings"), insert("contracts.units")],
               "DELETE FROM contracts.buildings", FOREIGN_KEY, '"units_building_id_fkey"')


def other_cases():
    for end_date in ("2026-01-01", "2025-12-31"):
        yield row_case(f"contrato que termina el {end_date}", "contracts.leases", CHECK,
                       '"leases_period_check"', end_date=end_date)
    yield row_case("contrato de un día", "contracts.leases", end_date="2026-01-02")
    yield row_case("periodo más largo que siete caracteres", "payments.invoices", TOO_LONG,
                   "character(7)", period="2026-011")
    yield row_case("respuesta que no es JSON", "payments.payments", BAD_TEXT,
                   "json", response_body="no es json")
    for table, column in (("contracts.outbox_events", "attempts"),
                          ("payments.outbox_events", "attempts"),
                          ("maintenance.outbox_events", "attempts"),
                          ("payments.receipts", "attempts"),
                          ("payments.invoices", "paid_amount")):
        yield Case(table.split(".")[0], f"{table}.{column} empieza en cero",
                   [*parents(table), insert(table, **{column: OMIT})],
                   f"SELECT 1 / (count(*) = 1)::int FROM {table} WHERE {column} = 0")


def all_cases():
    return [*required_value_cases(), *allowed_value_cases(), *uniqueness_cases(),
            *reference_cases(), *other_cases()]


def run_as_service(database, schema, cases):
    script = "".join(
        "BEGIN;\n" + "".join(f"{statement};\n" for statement in case.setup)
        + f"\\echo @setup {index} :SQLSTATE\n{case.statement};\n"
        + f"\\echo @result {index} :SQLSTATE :LAST_ERROR_MESSAGE\nROLLBACK;\n"
        for index, case in enumerate(cases))
    result = database.psql(environment.SERVICE_USERS[schema], script, stop_on_error=False)
    setups = dict(re.findall(r"^@setup (\d+) (\w{5})$", result.stdout, re.MULTILINE))
    results = {number: (state, message) for number, state, message in re.findall(
        r"^@result (\d+) (\w{5}) ?(.*)$", result.stdout, re.MULTILINE)}
    return [(case, setups.get(str(index)), results.get(str(index)))
            for index, case in enumerate(cases)], result.stderr


class ConstraintCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database = environment.current()
        cls.database.migrate()

    def test_every_table_has_a_sample_row(self):
        self.assertEqual(set(ROWS), set(qualified_tables()))

    def test_every_check_constraint_has_valid_and_invalid_cases(self):
        modelled = {name for definition in qualified_tables().values()
                    for name in definition.checks}
        covered = {constraint for _, _, constraint, valid, invalid in ALLOWED_VALUES
                   if valid and invalid}
        self.assertEqual(modelled - covered, {"leases_period_check"})

    def test_valid_rows_enter_and_invalid_rows_are_rejected(self):
        grouped = {}
        for case in all_cases():
            grouped.setdefault(case.schema, []).append(case)
        for schema, cases in grouped.items():
            outcomes, errors = run_as_service(self.database, schema, cases)
            for case, setup, result in outcomes:
                with self.subTest(case.name):
                    self.assertEqual(setup, DONE, f"falló la preparación\n{errors[-2000:]}")
                    self.assertIsNotNone(result)
                    state, message = result
                    self.assertEqual(state, case.state, message)
                    if case.state != DONE:
                        self.assertIn(case.mentions, message)
        print(f"({len(all_cases())} casos) ", end="", flush=True)

    def test_the_cases_leave_no_rows_behind(self):
        counts = " UNION ALL ".join(f"SELECT count(*) AS total FROM {table}"
                                    for table in qualified_tables())
        self.assertEqual(self.database.rows(f"SELECT sum(total) FROM ({counts}) counted"),
                         [("0",)])


if __name__ == "__main__":
    unittest.main()
