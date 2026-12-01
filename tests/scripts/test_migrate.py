import unittest

from tests.scripts.doubles import PASSWORD, Sandbox


class MigrateTest(unittest.TestCase):
    def setUp(self):
        self.sandbox = Sandbox(self)
        self.sandbox.add_migration("alpha", "2026.01.01.01")
        self.sandbox.add_migration("beta", "2026.01.01.02")

    def test_runs_flyway_once_per_schema_with_its_own_history_and_location(self):
        result = self.sandbox.run("migrate")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.sandbox.calls()
        self.assertEqual([call["arguments"] for call in calls], [["migrate"], ["migrate"]])
        for schema, call in zip(("alpha", "beta"), calls):
            environment = call["environment"]
            self.assertEqual(environment["FLYWAY_SCHEMAS"], schema)
            self.assertEqual(environment["FLYWAY_DEFAULT_SCHEMA"], schema)
            self.assertEqual(environment["FLYWAY_LOCATIONS"],
                             f"filesystem:{self.sandbox.database}/migrations/{schema}")
            self.assertEqual(environment["FLYWAY_URL"], "jdbc:postgresql://database:5432/techo")
            self.assertEqual(environment["FLYWAY_USER"], "techo_owner")
            self.assertEqual(environment["FLYWAY_PASSWORD"], PASSWORD)

    def test_never_creates_schemas_cleans_or_adopts_an_unknown_database(self):
        self.sandbox.run("migrate")
        for call in self.sandbox.calls():
            self.assertEqual(call["environment"]["FLYWAY_CREATE_SCHEMAS"], "false")
            self.assertEqual(call["environment"]["FLYWAY_CLEAN_DISABLED"], "true")
            self.assertEqual(call["environment"]["FLYWAY_BASELINE_ON_MIGRATE"], "false")

    def test_gives_up_soon_when_it_cannot_connect(self):
        self.sandbox.run("migrate")
        for call in self.sandbox.calls():
            self.assertEqual(call["environment"]["FLYWAY_CONNECT_RETRIES"], "5")
            self.assertEqual(call["environment"]["FLYWAY_CONNECT_RETRIES_INTERVAL"], "5")

    def test_stops_at_the_first_schema_that_fails(self):
        result = self.sandbox.run("migrate", extra={"DOUBLE_FAILING_SCHEMA": "alpha"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Fallaron las migraciones del esquema alpha.", result.stderr)
        self.assertEqual(len(self.sandbox.calls()), 1)
        self.assertNotIn("al día", result.stdout)

    def test_the_password_never_reaches_arguments_or_output(self):
        for failing in ("", "beta"):
            result = self.sandbox.run("migrate", extra={"DOUBLE_FAILING_SCHEMA": failing})
            self.assertNotIn(PASSWORD, result.stdout + result.stderr)
        for call in self.sandbox.calls():
            self.assertNotIn(PASSWORD, " ".join(call["arguments"]))

    def test_each_setting_is_required(self):
        for name in self.sandbox.settings():
            with self.subTest(name):
                settings = self.sandbox.settings()
                del settings[name]
                result = self.sandbox.run("migrate", settings=settings)
                self.assertEqual(result.returncode, 2)
                self.assertIn(f"Falta la variable de entorno {name}.", result.stderr)
                self.assertEqual(self.sandbox.calls(), [])

    def test_fails_when_there_are_no_migrations(self):
        result = self.sandbox.run("migrate",
                                  extra={"TECHO_DB_ROOT": str(self.sandbox.directory / "empty")})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No hay carpetas de migraciones.", result.stderr)
        self.assertEqual(self.sandbox.calls(), [])

    def test_takes_no_arguments(self):
        result = self.sandbox.run("migrate", "clean")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.sandbox.calls(), [])


if __name__ == "__main__":
    unittest.main()
