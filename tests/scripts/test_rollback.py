import unittest

from tests.scripts.doubles import PASSWORD, Sandbox, argument_after


def reverse_of(version):
    return f"V{version}__change_rollback.sql"


FIRST, SECOND, THIRD, FOURTH = ("2026.01.01.01", "2026.01.01.02", "2026.01.02.01",
                                "2026.02.01.01")


class RollbackTestCase(unittest.TestCase):
    def setUp(self):
        self.sandbox = Sandbox(self)
        self.sandbox.add_migration("alpha", FIRST)
        self.sandbox.add_migration("beta", SECOND)
        self.sandbox.add_migration("alpha", THIRD)
        self.sandbox.add_migration("beta", FOURTH)

    def assert_nothing_reverted(self, result, message):
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)
        self.assertEqual(self.sandbox.reversals(), [])


class SelectionTest(RollbackTestCase):
    def test_without_a_version_reverts_only_the_newest_of_all_schemas(self):
        result = self.sandbox.run("rollback")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.sandbox.reverted_files(), [reverse_of(FOURTH)])
        self.assertEqual(self.sandbox.history, {"alpha": [FIRST, THIRD], "beta": [SECOND]})

    def test_with_a_version_reverts_from_the_newest_down_to_it_included(self):
        result = self.sandbox.run("rollback", SECOND)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.sandbox.reverted_files(),
                         [reverse_of(FOURTH), reverse_of(THIRD), reverse_of(SECOND)])
        self.assertEqual(self.sandbox.history, {"alpha": [FIRST], "beta": []})
        self.assertIn("Reversas aplicadas: 3.", result.stdout)

    def test_the_oldest_version_reverts_everything(self):
        result = self.sandbox.run("rollback", FIRST)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.sandbox.history, {"alpha": [], "beta": []})

    def test_a_version_that_is_not_applied_changes_nothing(self):
        for version in ("2026.01.01.03", "2025.01.01.01", "2027.01.01.01"):
            with self.subTest(version):
                result = self.sandbox.run("rollback", version)
                self.assert_nothing_reverted(result, f"La versión {version} no está aplicada")

    def test_without_applied_migrations_ends_well_and_does_nothing(self):
        self.sandbox.history = {"alpha": [], "beta": []}
        result = self.sandbox.run("rollback")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No hay migraciones aplicadas.", result.stdout)
        self.assertEqual(self.sandbox.reversals(), [])

    def test_a_version_with_nothing_applied_is_an_error(self):
        self.sandbox.history = {}
        self.assert_nothing_reverted(self.sandbox.run("rollback", FIRST), "no está aplicada")

    def test_a_schema_without_history_is_skipped(self):
        del self.sandbox.history["beta"]
        result = self.sandbox.run("rollback")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.sandbox.reverted_files(), [reverse_of(THIRD)])


class TransactionTest(RollbackTestCase):
    def test_the_script_and_the_history_removal_share_one_transaction(self):
        self.sandbox.run("rollback")
        [call] = self.sandbox.reversals()
        arguments = call["arguments"]
        self.assertIn("--single-transaction", arguments)
        self.assertIn("--set=ON_ERROR_STOP=1", arguments)
        steps = [(flag, arguments[index + 1]) for index, flag in enumerate(arguments)
                 if flag in ("--command", "--file")]
        self.assertEqual([flag for flag, _ in steps], ["--command", "--file", "--command"])
        self.assertEqual(steps[0][1],
                         "LOCK TABLE beta.flyway_schema_history IN EXCLUSIVE MODE")
        self.assertTrue(argument_after(arguments, "--file").endswith(
            f"rollback/beta/{reverse_of(FOURTH)}"))
        self.assertIn(f"DELETE FROM beta.flyway_schema_history WHERE version = '{FOURTH}'",
                      steps[2][1])
        self.assertIn("IF removed <> 1 THEN", steps[2][1])
        self.assertIn("RAISE EXCEPTION", steps[2][1])

    def test_stops_at_the_first_error(self):
        self.sandbox.failing_file = reverse_of(THIRD)
        result = self.sandbox.run("rollback", FIRST)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"Falló la reversa de alpha {THIRD}", result.stderr)
        self.assertEqual(self.sandbox.reverted_files(), [reverse_of(FOURTH), reverse_of(THIRD)])
        self.assertEqual(self.sandbox.history, {"alpha": [FIRST, THIRD], "beta": [SECOND]})
        self.assertNotIn("Reversas aplicadas", result.stdout)


class PreconditionTest(RollbackTestCase):
    def test_a_missing_script_anywhere_in_the_plan_stops_before_starting(self):
        (self.sandbox.database / "rollback" / "beta" / reverse_of(SECOND)).unlink()
        self.assert_nothing_reverted(self.sandbox.run("rollback", FIRST),
                                     f"No hay una reversa única para beta {SECOND}")

    def test_an_applied_version_unknown_to_this_image_stops_before_starting(self):
        self.sandbox.history["alpha"].append("2026.03.01.01")
        self.assert_nothing_reverted(self.sandbox.run("rollback"),
                                     "No hay una reversa única para alpha 2026.03.01.01")

    def test_an_unexpected_version_in_the_history_stops_before_starting(self):
        self.sandbox.history["alpha"].append("1'; DROP")
        self.assert_nothing_reverted(self.sandbox.run("rollback"), "versión no válida")

    def test_a_failed_query_is_never_read_as_an_empty_history(self):
        for failing in ("to_regclass('beta.", "SELECT version FROM beta."):
            with self.subTest(failing):
                self.sandbox.failing_query = failing
                result = self.sandbox.run("rollback", FIRST)
                self.assert_nothing_reverted(result, "No se pudo leer el historial")
                self.assertEqual(result.returncode, 1)
                self.assertIn("connection failed", result.stderr)
                self.assertNotIn("No hay migraciones aplicadas", result.stdout)

    def test_invalid_arguments_do_not_reach_the_database(self):
        for arguments in (("latest",), ("",), ("2026.1.1.1",), ("V2026.01.01.01",),
                          (FIRST, SECOND), (f"{FIRST}' OR true",)):
            with self.subTest(arguments=arguments):
                result = self.sandbox.run("rollback", *arguments)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("Uso: rollback", result.stderr)
                self.assertEqual(self.sandbox.calls(), [])


class ConnectionTest(RollbackTestCase):
    def test_connects_as_the_owner_with_settings_from_the_environment(self):
        self.sandbox.run("rollback")
        self.assertTrue(self.sandbox.calls())
        for call in self.sandbox.calls():
            environment = call["environment"]
            self.assertEqual(
                {key: environment[key] for key in
                 ("PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD")},
                {"PGHOST": "database", "PGPORT": "5432", "PGDATABASE": "techo",
                 "PGUSER": "techo_owner", "PGPASSWORD": PASSWORD})
            self.assertIn("--no-password", call["arguments"])
            self.assertIn("--no-psqlrc", call["arguments"])

    def test_the_password_never_reaches_arguments_or_output(self):
        for failing in (None, reverse_of(THIRD)):
            self.sandbox.failing_file = failing
            result = self.sandbox.run("rollback", FIRST)
            self.assertNotIn(PASSWORD, result.stdout + result.stderr)
        for call in self.sandbox.calls():
            self.assertNotIn(PASSWORD, " ".join(call["arguments"]))

    def test_each_setting_is_required(self):
        for name in self.sandbox.settings():
            with self.subTest(name):
                settings = self.sandbox.settings()
                del settings[name]
                result = self.sandbox.run("rollback", settings=settings)
                self.assertEqual(result.returncode, 2)
                self.assertIn(f"Falta la variable de entorno {name}.", result.stderr)
                self.assertNotIn(PASSWORD, result.stderr)
                self.assertEqual(self.sandbox.calls(), [])

    def test_settings_with_unexpected_characters_are_rejected(self):
        for name, value in (("DB_HOST", "database/other?x=1"), ("DB_PORT", "54a2"),
                            ("DB_NAME", "techo?password=1")):
            with self.subTest(name):
                result = self.sandbox.run(
                    "rollback", settings={**self.sandbox.settings(), name: value})
                self.assertEqual(result.returncode, 2)
                self.assertIn(name, result.stderr)
                self.assertEqual(self.sandbox.calls(), [])


if __name__ == "__main__":
    unittest.main()
