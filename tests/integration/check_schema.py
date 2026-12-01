import unittest

from tests import SCHEMAS
from tests.integration import catalog, environment
from tests.integration.expected_model import Column, Index, qualified_tables


class SchemaCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database = environment.current()
        cls.database.migrate()
        cls.snapshot = catalog.snapshot(cls.database)
        cls.expected = qualified_tables()

    def constraints(self, table, kind):
        return [row for row in self.snapshot["constraints"] if row[0] == table and row[2] == kind]

    def test_each_schema_has_exactly_the_tables_of_the_model(self):
        found = {f"{schema}.{name}" for schema, name, kind, _ in self.snapshot["relations"]
                 if kind == "r"}
        histories = {f"{schema}.flyway_schema_history" for schema in SCHEMAS}
        self.assertEqual(found, set(self.expected) | histories)

    def test_there_are_no_other_kinds_of_objects(self):
        kinds = {kind for _, _, kind, _ in self.snapshot["relations"]}
        self.assertEqual(kinds, {"r", "i"})
        self.assertEqual(self.snapshot["loose"], [])

    def test_everything_belongs_to_the_owner(self):
        owners = {owner for _, _, _, owner in self.snapshot["relations"]}
        self.assertEqual(owners, {environment.OWNER})

    def test_columns_types_nullability_and_defaults(self):
        for name, definition in self.expected.items():
            with self.subTest(name):
                found = [Column(column, kind, nullable == "t", default)
                         for table, column, kind, nullable, default in self.snapshot["columns"]
                         if table == name]
                self.assertEqual(sorted(found), sorted(definition.columns))

    def test_primary_and_unique_keys(self):
        for name, definition in self.expected.items():
            with self.subTest(name):
                self.assertEqual([row[3] for row in self.constraints(name, "p")],
                                 [definition.primary])
                self.assertEqual(sorted(row[3] for row in self.constraints(name, "u")),
                                 sorted(definition.unique))

    def test_foreign_keys(self):
        for name, definition in self.expected.items():
            with self.subTest(name):
                found = [(row[3], row[4], row[5]) for row in self.constraints(name, "f")]
                self.assertEqual(sorted(found), sorted(definition.foreign))

    def test_foreign_keys_never_leave_their_schema(self):
        for row in self.snapshot["constraints"]:
            if row[2] == "f":
                with self.subTest(row[1]):
                    self.assertEqual(row[0].split(".")[0], row[4].split(".")[0])

    def test_check_constraints(self):
        for name, definition in self.expected.items():
            with self.subTest(name):
                self.assertEqual(sorted(row[1] for row in self.constraints(name, "c")),
                                 sorted(definition.checks))

    def test_every_constraint_is_validated_and_of_a_known_kind(self):
        for row in self.snapshot["constraints"]:
            with self.subTest(row[1]):
                self.assertIn(row[2], ("p", "u", "f", "c"))
                self.assertEqual(row[7], "t")

    def test_every_foreign_key_has_a_full_index_that_starts_with_it(self):
        for row in self.snapshot["constraints"]:
            if row[2] != "f":
                continue
            columns = row[3].split(",")
            with self.subTest(row[1]):
                covering = [index for table, index, indexed, _, predicate, _
                            in self.snapshot["indexes"]
                            if table == row[0] and not predicate
                            and indexed.split(",")[:len(columns)] == columns]
                self.assertTrue(covering)

    def test_indexes_beyond_the_keys(self):
        for name, definition in self.expected.items():
            with self.subTest(name):
                found = [Index(columns, unique == "t", predicate or None)
                         for table, _, columns, unique, predicate, from_key
                         in self.snapshot["indexes"]
                         if table == name and from_key == "f"]
                self.assertEqual(sorted(found, key=repr), sorted(definition.indexes, key=repr))


if __name__ == "__main__":
    unittest.main()
