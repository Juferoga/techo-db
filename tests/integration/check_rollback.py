import subprocess
import unittest

from tests import ROOT, SCHEMAS
from tests.integration import catalog, environment

OLDEST = "2026.12.01.01"
NOTIFICATIONS_TABLE = "notifications.processed_events"
LOCKER = "dbtest-locker"
COMMAND_LINES = ("for entry in /proc/[0-9]*/cmdline; do "
                 "tr '\\000' ' ' < \"$entry\" 2>/dev/null; echo; done")


def expected_from(predicate):
    return {schema: [version for version in versions if predicate(version)]
            for schema, versions in environment.expected_versions().items()}


class RollbackTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database = environment.current()
        cls.database.migrate()
        cls.applied = catalog.snapshot(cls.database)

    def setUp(self):
        self.database.migrate()

    def tables(self, schema):
        return sorted(name for (name,) in self.database.rows(
            f"SELECT tablename FROM pg_tables WHERE schemaname = '{schema}' "
            "AND tablename <> 'flyway_schema_history'"))

    def newest(self):
        return max(version for versions in environment.expected_versions().values()
                   for version in versions)


class RollbackCheck(RollbackTestCase):
    def test_reverting_everything_leaves_it_empty_and_it_can_be_applied_again(self):
        output = self.database.rollback(OLDEST)
        total = sum(map(len, environment.expected_versions().values()))
        self.assertIn(f"Reversas aplicadas: {total}.", output)
        order = [line.split()[2].rstrip(".") for line in output.splitlines()
                 if line.startswith("Revirtiendo ")]
        self.assertEqual(order, sorted(order, reverse=True))
        self.assertEqual(len(order), total)

        empty = catalog.snapshot(self.database)
        for section in ("columns", "constraints", "indexes", "loose"):
            self.assertEqual(empty[section], [], section)
        self.assertEqual({(schema, name) for schema, name, kind, _ in empty["relations"]
                          if kind != "i"},
                         {(schema, "flyway_schema_history") for schema in SCHEMAS})
        self.assertEqual({name for _, name, kind, _ in empty["relations"] if kind == "i"},
                         {"flyway_schema_history_pk", "flyway_schema_history_s_idx"})
        for schema in SCHEMAS:
            self.assertEqual(self.database.rows(
                f"SELECT count(*) FROM {schema}.flyway_schema_history"), [("0",)])

        again = self.database.rollback()
        self.assertIn("No hay migraciones aplicadas.", again)

        self.database.migrate()
        self.assertEqual(self.database.applied_versions(), environment.expected_versions())
        self.assertEqual(catalog.snapshot(self.database), self.applied)

    def test_each_migration_can_be_reverted_one_at_a_time(self):
        total = sum(map(len, environment.expected_versions().values()))
        script = ("set -e; step=0; while [ $step -lt " + str(total) + " ]; do rollback; "
                  "step=$((step + 1)); done; rollback")
        code, output = self.database.run_image("sh", "-c", script)
        self.assertEqual(code, 0, output)
        self.assertEqual(output.count("Reversas aplicadas: 1."), total)
        self.assertIn("No hay migraciones aplicadas.", output)
        self.assertEqual(self.database.applied_versions(), {schema: [] for schema in SCHEMAS})
        self.database.migrate()
        self.assertEqual(catalog.snapshot(self.database), self.applied)

    def test_without_a_version_only_the_newest_is_reverted(self):
        output = self.database.rollback()
        self.assertIn("Reversas aplicadas: 1.", output)
        self.assertEqual(self.database.applied_versions(),
                         expected_from(lambda version: version != self.newest()))
        self.assertEqual(self.tables("notifications"), [])

    def test_a_version_is_reverted_with_every_newer_one_in_all_schemas(self):
        target = environment.expected_versions()["bot"][0]
        self.database.rollback(target)
        self.assertEqual(self.database.applied_versions(),
                         expected_from(lambda version: version < target))
        self.assertEqual(self.tables("bot") + self.tables("notifications"), [])
        self.assertTrue(self.tables("maintenance"))
        restored = self.database.rows(
            "SELECT has_table_privilege('bot_app', 'bot.flyway_schema_history', 'DELETE')")
        self.assertEqual(restored, [("t",)])
        self.database.migrate()
        self.assertEqual(catalog.snapshot(self.database), self.applied)

    def test_a_version_that_is_not_applied_changes_nothing(self):
        for version in ("2026.12.01.99", "2025.01.01.01"):
            with self.subTest(version):
                code, output = self.database.run_image("rollback", version)
                self.assertEqual(code, 1, output)
                self.assertIn("no está aplicada", output)
        self.assertEqual(catalog.snapshot(self.database), self.applied)


class FailureCheck(RollbackTestCase):
    def test_stops_at_the_first_failing_script_with_history_and_tables_in_step(self):
        blocked = next(path.name for path in (ROOT / "db" / "migrations"
                                              / "contracts").glob("*__create_guarantors.sql"))
        blocked_version = blocked.split("__")[0].removeprefix("V")
        self.database.sql("CREATE VIEW contracts.dbtest_blocker AS "
                          "SELECT full_name FROM contracts.guarantors")
        try:
            code, output = self.database.run_image("rollback", OLDEST)
            self.assertEqual(code, 1, output)
            self.assertIn(f"Falló la reversa de contracts {blocked_version}", output)
            self.assertIn("dbtest_blocker", output)
            self.assertEqual(self.database.applied_versions(),
                             expected_from(lambda version: version <= blocked_version))
            self.assertEqual(self.tables("contracts"),
                             ["buildings", "guarantors", "leases", "unit_photos", "units"])
        finally:
            self.database.sql("DROP VIEW contracts.dbtest_blocker")
        self.database.rollback(OLDEST)
        self.assertEqual(self.database.applied_versions(), {schema: [] for schema in SCHEMAS})
        self.database.migrate()
        self.assertEqual(catalog.snapshot(self.database), self.applied)

    def test_if_the_history_cannot_be_updated_the_script_is_undone_too(self):
        failures = {
            "raise": "RAISE EXCEPTION 'dbtest keeps the row';",
            "skip": "RETURN NULL;",
        }
        for name, body in failures.items():
            with self.subTest(name):
                self.database.sql(
                    "CREATE FUNCTION notifications.dbtest_keep_row() RETURNS trigger "
                    f"LANGUAGE plpgsql AS $$ BEGIN {body} END $$; "
                    "CREATE TRIGGER dbtest_keep_row BEFORE DELETE "
                    "ON notifications.flyway_schema_history FOR EACH ROW "
                    "EXECUTE FUNCTION notifications.dbtest_keep_row()")
                try:
                    code, output = self.database.run_image("rollback")
                    self.assertEqual(code, 1, output)
                    self.assertIn("Falló la reversa de notifications", output)
                    self.assertEqual(self.tables("notifications"), ["processed_events"])
                    self.assertEqual(self.database.applied_versions(),
                                     environment.expected_versions())
                finally:
                    self.database.sql(
                        "DROP TRIGGER dbtest_keep_row ON notifications.flyway_schema_history; "
                        "DROP FUNCTION notifications.dbtest_keep_row()")
        self.assertEqual(catalog.snapshot(self.database), self.applied)


class CommandLineCheck(RollbackTestCase):
    def locked(self, table):
        database = self.database
        locker = subprocess.Popen(
            database.psql_command(environment.SUPERUSER, "--set", "ON_ERROR_STOP=1"),
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env={**database.environment,
                 "PGPASSWORD": database.passwords[environment.SUPERUSER]}, text=True)
        locker.stdin.write(f"SET application_name = '{LOCKER}';\nBEGIN;\n"
                           f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE;\n"
                           "SELECT pg_sleep(120);\n")
        locker.stdin.close()
        database.wait_for(
            "SELECT count(*) > 0 FROM pg_locks l JOIN pg_stat_activity a USING (pid) "
            f"WHERE a.application_name = '{LOCKER}' AND l.mode = 'AccessExclusiveLock' "
            f"AND l.granted AND l.relation = '{table}'::regclass", f"bloqueo de {table}")
        return locker

    def release(self, locker):
        self.database.sql("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                          f"WHERE application_name = '{LOCKER}'", user=environment.SUPERUSER)
        locker.wait(timeout=60)

    def command_lines_while_waiting(self, table, *command):
        database = self.database
        name = f"{database.project}-observed"
        locker = self.locked(table)
        try:
            database.checked(database.compose_command(
                "run", "--detach", "--no-deps", "--name", name, "migrations", *command))
            database.wait_for(
                "SELECT count(*) > 0 FROM pg_stat_activity WHERE usename = 'techo_owner' "
                "AND wait_event_type = 'Lock'", f"{command[0]} esperando el bloqueo")
            lines = database.checked(["docker", "exec", name, "sh", "-c", COMMAND_LINES])
        finally:
            self.release(locker)
        try:
            code = database.checked(["docker", "wait", name]).strip()
            logs = database.execute(["docker", "logs", name])
            self.assertEqual(code, "0", logs.stdout + logs.stderr)
            database.assert_no_password(logs.stdout + logs.stderr)
        finally:
            database.execute(["docker", "rm", "--force", name])
        database.assert_no_password(lines)
        return lines

    def test_rollback_keeps_the_password_out_of_every_command_line(self):
        lines = self.command_lines_while_waiting(NOTIFICATIONS_TABLE, "rollback")
        self.assertIn("psql --no-psqlrc --no-password", lines)

    def test_migrate_keeps_the_password_out_of_every_command_line(self):
        self.database.rollback()
        lines = self.command_lines_while_waiting("notifications.flyway_schema_history",
                                                 "migrate")
        self.assertIn("org.flywaydb.commandline.Main migrate", lines)


if __name__ == "__main__":
    unittest.main()
