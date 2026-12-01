import re
import tempfile
import unittest
from pathlib import Path

from tests import ROOT, SCHEMAS
from tests.db import migration_files as files

MIGRATIONS = ROOT / "db" / "migrations"
ROLLBACKS = ROOT / "db" / "rollback"
HISTORY_MIGRATION = "revoke_service_access_to_history"
SCHEMA_CHANGES = r"(CREATE TABLE |CREATE INDEX |CREATE UNIQUE INDEX |REVOKE |ALTER TABLE |DROP )"
REVERSALS = r"(DROP |GRANT |REVOKE |ALTER TABLE |CREATE INDEX |CREATE UNIQUE INDEX )"
OBJECT_REFERENCE = re.compile(
    r"\b(?:CREATE TABLE|DROP TABLE|ALTER TABLE|REFERENCES|ON TABLE|INDEX \w+ ON|DROP INDEX)\s+([\w.]+)"
)
SCHEMA_QUALIFIER = re.compile(rf"\b({'|'.join(SCHEMAS)})\.")
TABLES_OF_THE_CONTRACT = {
    "contracts": {"buildings", "units", "unit_photos", "leases", "guarantors", "lease_documents",
                  "ipc_rates", "rent_changes", "outbox_events"},
    "payments": {"invoices", "invoice_items", "payments", "receipts", "late_fee_rates",
                 "outbox_events", "processed_events"},
    "maintenance": {"requests", "attachments", "status_history", "outbox_events"},
    "bot": {"chat_links", "link_codes"},
    "notifications": {"processed_events"},
}


def read(path):
    return path.read_text(encoding="utf-8")


def label(path):
    return path.relative_to(ROOT).as_posix()


class LayoutTest(unittest.TestCase):
    def test_each_folder_has_one_directory_per_schema(self):
        for directory in (MIGRATIONS, ROLLBACKS):
            with self.subTest(directory.name):
                self.assertEqual(files.schema_folders(directory), sorted(SCHEMAS))

    def test_folders_only_hold_sql_files_inside_a_schema(self):
        for directory in (MIGRATIONS, ROLLBACKS):
            with self.subTest(directory.name):
                self.assertEqual(files.stray_entries(directory), [])

    def test_every_migration_has_a_valid_name(self):
        self.assertTrue(files.sql_files(MIGRATIONS))
        for path in files.sql_files(MIGRATIONS):
            with self.subTest(label(path)):
                self.assertTrue(files.has_valid_name(path.name))

    def test_every_migration_has_its_rollback_and_the_reverse(self):
        without_rollback, without_migration = files.missing_pairs(MIGRATIONS, ROLLBACKS)
        self.assertEqual(without_rollback, [], "migraciones sin reversa")
        self.assertEqual(without_migration, [], "reversas sin migración")

    def test_versions_are_unique_across_every_schema(self):
        self.assertEqual(files.repeated_versions(MIGRATIONS), {})


class ContentTest(unittest.TestCase):
    def every_script(self):
        return files.sql_files(MIGRATIONS) + files.sql_files(ROLLBACKS)

    def test_scripts_have_no_comments(self):
        for path in self.every_script():
            with self.subTest(label(path)):
                self.assertFalse(files.has_comment(read(path)))

    def test_scripts_insert_no_data(self):
        for path in self.every_script():
            with self.subTest(label(path)):
                self.assertFalse(files.inserts_data(read(path)))

    def test_migrations_only_change_the_schema(self):
        for path in files.sql_files(MIGRATIONS):
            with self.subTest(label(path)):
                self.assertTrue(files.statements(read(path)))
                self.assertEqual(files.disallowed_statements(read(path), SCHEMA_CHANGES), [])

    def test_rollbacks_only_undo_the_schema(self):
        for path in files.sql_files(ROLLBACKS):
            with self.subTest(label(path)):
                self.assertTrue(files.statements(read(path)))
                self.assertEqual(files.disallowed_statements(read(path), REVERSALS), [])

    def test_scripts_cannot_escape_the_transaction_of_the_runner(self):
        for path in self.every_script():
            with self.subTest(label(path)):
                self.assertNotIn("\\", read(path))
                self.assertNotIn("CONCURRENTLY", read(path).upper())

    def test_rollbacks_never_hide_or_spread_a_drop(self):
        for path in files.sql_files(ROLLBACKS):
            with self.subTest(label(path)):
                self.assertNotRegex(read(path).upper(), r"\bCASCADE\b|\bIF EXISTS\b")

    def test_scripts_only_touch_their_own_schema(self):
        for path in self.every_script():
            schema = path.parent.name
            text = read(path)
            with self.subTest(label(path)):
                self.assertEqual(set(SCHEMA_QUALIFIER.findall(text)) - {schema}, set())
                unqualified = [name for name in OBJECT_REFERENCE.findall(text)
                               if not name.startswith(f"{schema}.")]
                self.assertEqual(unqualified, [])

    def test_the_first_migration_of_each_schema_revokes_access_to_its_history(self):
        for schema in SCHEMAS:
            with self.subTest(schema):
                first = sorted((MIGRATIONS / schema).glob("*.sql"))[0]
                self.assertTrue(first.name.endswith(f"__{HISTORY_MIGRATION}.sql"))
                self.assertEqual(
                    files.statements(read(first)),
                    [f"REVOKE ALL ON TABLE {schema}.flyway_schema_history FROM {schema}_app"])

    def test_migrations_create_the_tables_of_the_contract(self):
        for schema, tables in TABLES_OF_THE_CONTRACT.items():
            with self.subTest(schema):
                created = [table for path in sorted((MIGRATIONS / schema).glob("*.sql"))
                           for table in re.findall(rf"CREATE TABLE {schema}\.(\w+)", read(path))]
                self.assertEqual(sorted(created), sorted(tables))

    def test_each_rollback_drops_the_tables_its_migration_creates(self):
        for path in files.sql_files(MIGRATIONS):
            reverse = ROLLBACKS / path.parent.name / files.rollback_name(path.name)
            with self.subTest(label(path)):
                self.assertEqual(re.findall(r"CREATE TABLE ([\w.]+)", read(path)),
                                 re.findall(r"DROP TABLE ([\w.]+)", read(reverse)))


class DetectorTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.migrations = Path(temporary.name) / "migrations"
        self.rollbacks = Path(temporary.name) / "rollback"

    def write(self, directory, relative):
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("DROP TABLE bot.example;\n", encoding="utf-8")

    def test_finds_a_migration_without_rollback_and_a_rollback_without_migration(self):
        self.write(self.migrations, "bot/V2026.01.01.01__one.sql")
        self.write(self.rollbacks, "bot/V2026.01.01.02__two_rollback.sql")
        self.assertEqual(files.missing_pairs(self.migrations, self.rollbacks),
                         ([("bot", "V2026.01.01.01__one_rollback.sql")],
                          [("bot", "V2026.01.01.02__two_rollback.sql")]))

    def test_finds_a_version_used_in_two_schemas(self):
        self.write(self.migrations, "bot/V2026.01.01.01__one.sql")
        self.write(self.migrations, "payments/V2026.01.01.01__two.sql")
        self.assertEqual(list(files.repeated_versions(self.migrations)), ["2026.01.01.01"])

    def test_finds_files_outside_a_schema_folder_and_other_extensions(self):
        self.write(self.migrations, "V2026.01.01.01__loose.sql")
        self.write(self.migrations, "bot/notes.txt")
        self.write(self.migrations, "bot/old/V2026.01.01.02__nested.sql")
        self.assertEqual(files.stray_entries(self.migrations),
                         ["V2026.01.01.01__loose.sql", "bot/notes.txt", "bot/old",
                          "bot/old/V2026.01.01.02__nested.sql"])

    def test_rejects_invalid_names(self):
        for name in ("V1__one.sql", "V2026.1.01.01__one.sql", "V2026.02.30.01__one.sql",
                     "V2026.01.01.00__one.sql", "V2026.01.01.01_one.sql",
                     "V2026.01.01.01__One.sql", "U2026.01.01.01__one.sql",
                     "V2026.01.01.01__one.SQL", "R__one.sql"):
            with self.subTest(name):
                self.assertFalse(files.has_valid_name(name))
        self.assertTrue(files.has_valid_name("V2026.01.31.99__create_one_2.sql"))

    def test_finds_comments_and_inserts(self):
        self.assertTrue(files.has_comment("DROP TABLE a; -- note"))
        self.assertTrue(files.has_comment("/* note */ DROP TABLE a;"))
        self.assertTrue(files.inserts_data("insert\n into a VALUES (1);"))
        self.assertFalse(files.inserts_data("GRANT SELECT, INSERT, UPDATE ON TABLE a TO b;"))

    def test_finds_data_and_transaction_statements(self):
        text = "BEGIN; UPDATE a SET b = 1; DROP TABLE a; COMMIT;"
        self.assertEqual(files.disallowed_statements(text, REVERSALS),
                         ["BEGIN", "UPDATE a SET b = 1", "COMMIT"])


if __name__ == "__main__":
    unittest.main()
