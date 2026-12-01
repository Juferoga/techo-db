import unittest

from tests import SCHEMAS
from tests.integration import environment

HISTORY_ROWS = " UNION ALL ".join(
    f"SELECT '{schema}', installed_rank::text, version, type, script, checksum::text, "
    f"installed_by, installed_on::text, success::text FROM {schema}.flyway_schema_history"
    for schema in SCHEMAS) + " ORDER BY 1, 2"


class ApplyCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database = environment.current()

    def test_applies_every_schema_on_an_empty_database_and_again_without_changes(self):
        self.assertEqual(self.database.applied_versions(),
                         {schema: [] for schema in SCHEMAS})
        self.database.migrate()
        expected = environment.expected_versions()
        self.assertEqual(self.database.applied_versions(), expected)
        history = self.database.rows(HISTORY_ROWS)
        self.assertEqual(len(history), sum(map(len, expected.values())))
        for schema, _, version, kind, script, _, installed_by, _, success in history:
            with self.subTest(schema=schema, version=version):
                self.assertEqual((kind, installed_by, success),
                                 ("SQL", environment.OWNER, "true"))
                self.assertTrue(script.startswith(f"V{version}__"))

        output = self.database.migrate()
        self.assertEqual(self.database.rows(HISTORY_ROWS), history)
        self.assertEqual(output.count("No migration necessary"), len(SCHEMAS), output)
        self.assertIn("Todos los esquemas están al día.", output)

    def test_the_image_runs_without_privileges(self):
        code, output = self.database.run_image("id", "-u")
        self.assertEqual(code, 0, output)
        self.assertIn("10001", output.splitlines())

    def test_a_wrong_password_fails_without_showing_any(self):
        wrong = "dbtest-wrong-password-value"
        for command in (("migrate",), ("rollback",)):
            with self.subTest(command):
                code, output = self.database.run_image(
                    *command, options=("--env", "DB_OWNER_PASSWORD=" + wrong))
                self.assertNotEqual(code, 0, output)
                self.assertIn("password authentication failed", output)
                self.assertNotIn(wrong, output)

    def test_a_missing_setting_fails_before_connecting(self):
        for command in (("migrate",), ("rollback",)):
            with self.subTest(command):
                code, output = self.database.run_image(
                    *command, options=("--env", "DB_OWNER_PASSWORD="))
                self.assertEqual(code, 2, output)
                self.assertIn("Falta la variable de entorno DB_OWNER_PASSWORD.", output)

    def test_a_database_without_the_schemas_fails_and_creates_nothing(self):
        code, output = self.database.run_image(options=("--env", "DB_NAME=postgres"))
        self.assertNotEqual(code, 0, output)
        self.assertIn("Fallaron las migraciones del esquema", output)
        created = self.database.checked(self.database.compose_command(
            "exec", "--no-TTY", "postgres", "psql", "--username", environment.SUPERUSER,
            "--dbname", "postgres", "--tuples-only", "--no-align", "--command",
            "SELECT count(*) FROM pg_class WHERE relname = 'flyway_schema_history'"))
        self.assertEqual(created.strip(), "0")


if __name__ == "__main__":
    unittest.main()
