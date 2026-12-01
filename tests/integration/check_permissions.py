import unittest

from tests import SCHEMAS
from tests.integration import catalog, environment
from tests.integration.expected_model import MODEL

DENIED = "42501"
READ_ONLY = "25006"
DONE = "00000"
PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
READ_AND_WRITE = {"SELECT", "INSERT", "UPDATE", "DELETE"}
HISTORY = "flyway_schema_history"


def all_tables():
    return [(schema, name) for schema, tables in MODEL.items() for name in (*tables, HISTORY)]


def touching(schema, name):
    column = "version" if name == HISTORY else MODEL[schema][name].columns[0].name
    target = f"{schema}.{name}"
    return [f"SELECT * FROM {target} LIMIT 0",
            f"INSERT INTO {target} SELECT * FROM {target} WHERE false",
            f"UPDATE {target} SET {column} = {column} WHERE false",
            f"DELETE FROM {target} WHERE false"]


class PermissionCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database = environment.current()
        cls.database.migrate()

    def assert_states(self, user, statements, expected):
        found = self.database.sqlstates(user, statements)
        self.assertEqual({statement: state for statement, state in zip(statements, found)
                          if state != expected}, {}, f"{user} esperaba {expected}")

    def expected_privileges(self, user, schema, name):
        if user == environment.READER:
            return {"SELECT"}
        if user == environment.SERVICE_USERS[schema] and name != HISTORY:
            return READ_AND_WRITE
        return set()

    def test_table_privileges_of_every_user_on_every_table(self):
        users = [*environment.SERVICE_USERS.values(), environment.READER]
        checks = ", ".join(f"('{privilege}')" for privilege in PRIVILEGES)
        tables = ", ".join(f"('{schema}.{name}')" for schema, name in all_tables())
        names = ", ".join(f"('{user}')" for user in users)
        rows = self.database.rows(
            f"SELECT u.name, t.name, p.name FROM (VALUES {names}) u(name), "
            f"(VALUES {tables}) t(name), (VALUES {checks}) p(name) "
            "WHERE has_table_privilege(u.name, t.name, p.name)")
        granted = {}
        for user, table, privilege in rows:
            granted.setdefault((user, table), set()).add(privilege)
        for user in users:
            for schema, name in all_tables():
                with self.subTest(user=user, table=f"{schema}.{name}"):
                    self.assertEqual(granted.get((user, f"{schema}.{name}"), set()),
                                     self.expected_privileges(user, schema, name))

    def test_no_service_user_has_any_grant_on_a_history_even_by_column(self):
        for schema in SCHEMAS:
            history = f"{schema}.{HISTORY}"
            for user in environment.SERVICE_USERS.values():
                with self.subTest(user=user, table=history):
                    checks = " OR ".join(
                        f"has_any_column_privilege('{user}', '{history}', '{privilege}')"
                        for privilege in ("SELECT", "INSERT", "UPDATE", "REFERENCES"))
                    self.assertEqual(self.database.rows(f"SELECT {checks}"), [("f",)])

    def test_schema_privileges(self):
        for schema in SCHEMAS:
            for owner_schema, user in [*environment.SERVICE_USERS.items(),
                                       (None, environment.READER)]:
                with self.subTest(user=user, schema=schema):
                    [(usage, create)] = self.database.rows(
                        f"SELECT has_schema_privilege('{user}', '{schema}', 'USAGE'), "
                        f"has_schema_privilege('{user}', '{schema}', 'CREATE')")
                    allowed = user == environment.READER or owner_schema == schema
                    self.assertEqual((usage, create), ("t" if allowed else "f", "f"))

    def test_each_service_reads_and_writes_its_own_tables(self):
        for schema, user in environment.SERVICE_USERS.items():
            with self.subTest(user):
                statements = [statement for name in MODEL[schema]
                              for statement in touching(schema, name)]
                self.assert_states(user, statements, DONE)

    def test_each_service_is_rejected_in_the_other_schemas(self):
        for schema, user in environment.SERVICE_USERS.items():
            with self.subTest(user):
                statements = [statement for other, tables in MODEL.items() if other != schema
                              for name in (*tables, HISTORY)
                              for statement in touching(other, name)]
                self.assert_states(user, statements, DENIED)

    def test_each_service_is_rejected_on_its_own_history(self):
        for schema, user in environment.SERVICE_USERS.items():
            with self.subTest(user):
                self.assert_states(user, [*touching(schema, HISTORY),
                                          f"TRUNCATE {schema}.{HISTORY}"], DENIED)

    def test_services_never_change_the_structure(self):
        for schema, user in environment.SERVICE_USERS.items():
            name = next(iter(MODEL[schema]))
            with self.subTest(user):
                self.assert_states(user, [
                    f"CREATE TABLE {schema}.dbtest_extra (id int)",
                    "CREATE TABLE public.dbtest_extra (id int)",
                    f"ALTER TABLE {schema}.{name} ADD COLUMN dbtest_extra int",
                    f"DROP TABLE {schema}.{name} CASCADE",
                    f"TRUNCATE {schema}.{name} CASCADE",
                    "CREATE SCHEMA dbtest_extra",
                ], DENIED)

    def test_the_reader_reads_everything(self):
        self.assert_states(environment.READER,
                           [f"SELECT * FROM {schema}.{name} LIMIT 0"
                            for schema, name in all_tables()], DONE)

    def test_the_reader_cannot_write_even_in_a_read_write_transaction(self):
        statements = [statement for schema, name in all_tables()
                      for statement in touching(schema, name)[1:]]
        self.assert_states(environment.READER, statements, DENIED)
        self.assert_states(environment.READER,
                           ["CREATE TABLE contracts.dbtest_extra (id int)"], DENIED)

    def test_the_reader_session_is_read_only_by_default(self):
        result = self.database.psql(environment.READER,
                                    "DELETE FROM contracts.buildings WHERE false;")
        self.assertIn(READ_ONLY, result.stderr)

    def test_tables_created_by_the_owner_carry_the_default_privileges(self):
        grants = {(table, grantee): privileges for table, grantee, privileges
                  in self.database.rows(catalog.GRANTS)}
        for schema, user in environment.SERVICE_USERS.items():
            name = next(iter(MODEL[schema]))
            with self.subTest(schema):
                self.assertEqual(grants[(f"{schema}.{name}", user)],
                                 "DELETE,INSERT,SELECT,UPDATE")
                self.assertEqual(grants[(f"{schema}.{name}", environment.READER)], "SELECT")
                self.assertNotIn((f"{schema}.{HISTORY}", user), grants)


if __name__ == "__main__":
    unittest.main()
