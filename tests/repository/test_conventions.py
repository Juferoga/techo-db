import hashlib
import io
import re
import string
import tokenize
import unittest

from tests import ROOT

GPL_VERSION_2_SHA256 = "8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643"
ALLOWED_CHARACTERS = set(string.ascii_letters + string.digits + string.punctuation + " \n"
                         + "áéíóúüñÁÉÍÓÚÜÑ¿¡")
SKIPPED_FOLDERS = {".git", "__pycache__"}
CONTAINER_FOLDERS = {"app", "bin", "opt", "proc", "tmp", "usr", "var",
                     "docker-entrypoint-initdb.d"}
ABSOLUTE_PATH = re.compile(r"(?:(?<=[\s\"'=(`:])|^)/([A-Za-z][\w.-]*)(?=/)", re.MULTILINE)
HASH_SUFFIXES = {".yml", ".yaml", ".sh", ".example"}
HASH_NAMES = {"Dockerfile", ".gitignore", ".dockerignore", "connection.sh", "migrate", "rollback"}
IMAGES_OF_THE_CONTRACT = {"python:3.12.16-slim-bookworm", "flyway/flyway:13.13.0-alpine",
                          "postgres:17.12-alpine"}
OWN_DECISION = "Decisión propia del proyecto"
CITATION = re.compile(r"\[([A-Z0-9]+(?:-[A-Z0-9]+)+)\]\((https://[^)\s]+)\)")
BARE_IDENTIFIER = re.compile(r"\[[A-Z0-9]+(?:-[A-Z0-9]+)+\](?!\()")


def repository_files():
    return sorted(path for path in ROOT.rglob("*")
                  if path.is_file() and path.name != ".env"
                  and not SKIPPED_FOLDERS & set(path.relative_to(ROOT).parts))


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def comments_in(path):
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".py":
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        return [token.string for token in tokens if token.type == tokenize.COMMENT]
    if path.suffix == ".sql":
        return re.findall(r"--|/\*", text)
    if path.suffix == ".md":
        return re.findall(r"<!--", text)
    if path.suffix in HASH_SUFFIXES or path.name in HASH_NAMES:
        lines = text.splitlines()
        if lines and lines[0].startswith("#!"):
            lines = lines[1:]
        return [line for line in lines if re.search(r"(^|\s)#", line)]
    return []


class StyleTest(unittest.TestCase):
    def test_no_file_has_comments(self):
        for path in repository_files():
            with self.subTest(path.relative_to(ROOT).as_posix()):
                self.assertEqual(comments_in(path), [])

    def test_text_only_uses_ascii_and_spanish_letters(self):
        for path in repository_files():
            if path.name == "LICENSE":
                continue
            with self.subTest(path.relative_to(ROOT).as_posix()):
                found = set(path.read_text(encoding="utf-8")) - ALLOWED_CHARACTERS
                self.assertEqual(sorted(hex(ord(character)) for character in found), [])

    def test_absolute_paths_stay_inside_a_container(self):
        for path in repository_files():
            if path.name == "LICENSE":
                continue
            with self.subTest(path.relative_to(ROOT).as_posix()):
                found = set(ABSOLUTE_PATH.findall(path.read_text(encoding="utf-8")))
                self.assertEqual(sorted(found - CONTAINER_FOLDERS), [])


class DeliverableTest(unittest.TestCase):
    def test_required_files_exist(self):
        for name in ("README.md", "PATRONES.md", "LICENSE", ".gitignore", ".env.example",
                     ".dockerignore", "Dockerfile", ".github/workflows/ci.yml"):
            with self.subTest(name):
                self.assertTrue(read(name).strip())

    def test_license_is_the_complete_gpl_version_2_and_the_readme_declares_it(self):
        digest = hashlib.sha256((ROOT / "LICENSE").read_bytes()).hexdigest()
        self.assertEqual(digest, GPL_VERSION_2_SHA256)
        section = read("README.md").split("\n## Licencia\n", 1)[1]
        self.assertIn("(LICENSE)", section)
        self.assertIn("`GPL-2.0-only`", section)

    def test_docker_contexts_are_allow_lists(self):
        for name in (".dockerignore", "tests/integration/postgres/.dockerignore"):
            with self.subTest(name):
                first, *allowed = read(name).splitlines()
                self.assertEqual(first, "*")
                self.assertTrue(allowed)
                self.assertTrue(all(line.startswith("!") for line in allowed))

    def test_git_only_ignores_project_system_and_editor_files(self):
        self.assertEqual(read(".gitignore").splitlines(),
                         [".env", ".env.*", "!.env.example", "__pycache__/", "*.pyc",
                          ".DS_Store", "._*", "Thumbs.db", "*~", "*.swp", "*.swo"])

    def test_the_example_environment_names_every_connection_setting(self):
        names = [line.split("=", 1)[0] for line in read(".env.example").splitlines()]
        self.assertEqual(names, ["DB_HOST", "DB_PORT", "DB_NAME", "DB_OWNER_PASSWORD",
                                 "DOCKER_BUILD_WRAPPER"])

    def test_ci_calls_the_python_workflow_and_builds_the_final_image(self):
        workflow = read(".github/workflows/ci.yml")
        self.assertIn("uses: Juferoga/techo-ci/.github/workflows/python.yml@main", workflow)
        self.assertIn("permissions:\n  contents: read\n", workflow)
        self.assertIn('on:\n  push:\n    branches: [main]\n'
                      '    tags: ["dev-v*", "staging-v*", "v*"]\n  pull_request:\n', workflow)
        self.assertNotIn("build-runtime", workflow)


class ImageTest(unittest.TestCase):
    def test_every_base_image_has_the_exact_version_of_the_contract(self):
        for name in ("Dockerfile", "tests/integration/postgres/Dockerfile"):
            with self.subTest(name):
                images = re.findall(r"^FROM (\S+)", read(name), re.MULTILINE)
                self.assertTrue(images)
                self.assertEqual(set(images) - IMAGES_OF_THE_CONTRACT, set())

    def test_there_is_a_test_stage_and_the_last_stage_runs_without_privileges(self):
        stages = re.split(r"^(?=FROM )", read("Dockerfile"), flags=re.MULTILINE)[1:]
        self.assertTrue(stages[0].splitlines()[0].endswith(" AS test"))
        self.assertIn("RUN python -m unittest discover", stages[0])
        self.assertTrue(stages[-1].splitlines()[0].endswith(" AS runtime"))
        self.assertEqual(re.findall(r"^USER (.+)$", stages[-1], re.MULTILINE), ["10001:10001"])


class CitationTest(unittest.TestCase):
    def test_every_pattern_names_its_support(self):
        rows = [line for line in read("PATRONES.md").splitlines() if line.startswith("|")][2:]
        self.assertTrue(rows)
        for row in rows:
            with self.subTest(row[:60]):
                support = row.rstrip().rstrip("|").rsplit("|", 1)[1].strip()
                self.assertTrue(CITATION.match(support) or support.startswith(OWN_DECISION))

    def test_identifiers_always_come_with_their_single_link(self):
        links = {}
        for name in ("README.md", "PATRONES.md"):
            self.assertEqual(BARE_IDENTIFIER.findall(read(name)), [], name)
            for identifier, address in CITATION.findall(read(name)):
                links.setdefault(identifier, set()).add(address)
        self.assertTrue(links)
        self.assertEqual({key: value for key, value in links.items() if len(value) > 1}, {})


if __name__ == "__main__":
    unittest.main()
