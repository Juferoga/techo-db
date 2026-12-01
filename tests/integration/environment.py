import os
import re
import secrets
import shlex
import subprocess
import time

from tests import ROOT, SCHEMAS

DIRECTORY = ROOT / "tests" / "integration"
PROJECT_PREFIX = "techo-dbtest-"
FIELD_SEPARATOR = "\x1f"
OWNER = "techo_owner"
READER = "grafana_reader"
SUPERUSER = "postgres"
SERVICE_USERS = {schema: f"{schema}_app" for schema in SCHEMAS}
PASSWORD_VARIABLES = {
    SUPERUSER: "POSTGRES_PASSWORD",
    OWNER: "DB_OWNER_PASSWORD",
    **{user: f"{schema.upper()}_DB_PASSWORD" for schema, user in SERVICE_USERS.items()},
    READER: "GRAFANA_DB_PASSWORD",
}
COMMAND_TIMEOUT = 600

_current = None


def use(database):
    global _current
    _current = database


def current():
    if _current is None:
        raise RuntimeError("Corre la integración con: python3 -B -m tests.integration")
    return _current


def expected_versions():
    return {schema: sorted(path.name.split("__")[0].removeprefix("V")
                           for path in (ROOT / "db" / "migrations" / schema).glob("*.sql"))
            for schema in SCHEMAS}


class DisposableDatabase:
    def __init__(self):
        identifier = secrets.token_hex(4)
        self.project = PROJECT_PREFIX + identifier
        self.images = {"postgres": f"{PROJECT_PREFIX}postgres:{identifier}",
                       "migrations": f"{PROJECT_PREFIX}migrations:{identifier}"}
        self.passwords = {user: secrets.token_urlsafe(24) for user in PASSWORD_VARIABLES}
        inherited = {key: value for key, value in os.environ.items()
                     if not key.startswith("COMPOSE_")}
        self.environment = {
            **inherited,
            **{PASSWORD_VARIABLES[user]: value for user, value in self.passwords.items()},
            "TECHO_DBTEST_POSTGRES_IMAGE": self.images["postgres"],
            "TECHO_DBTEST_MIGRATIONS_IMAGE": self.images["migrations"],
        }

    def execute(self, command, text=None, extra=None):
        return subprocess.run(command, input=text, env={**self.environment, **(extra or {})},
                              capture_output=True, text=True, check=False,
                              timeout=COMMAND_TIMEOUT)

    def checked(self, command, **options):
        result = self.execute(command, **options)
        if result.returncode != 0:
            raise AssertionError(f"Falló {' '.join(command)}\n{result.stdout}{result.stderr}")
        return result.stdout

    def compose_command(self, *arguments):
        return ["docker", "compose", "--project-name", self.project,
                "--project-directory", str(DIRECTORY),
                "--file", str(DIRECTORY / "compose.yaml"), *arguments]

    def build(self):
        wrapper = shlex.split(os.environ.get("DOCKER_BUILD_WRAPPER", ""))
        for name, context in (("postgres", DIRECTORY / "postgres"), ("migrations", ROOT)):
            print(f"Construyendo {self.images[name]}", flush=True)
            subprocess.run([*wrapper, "docker", "build", "--quiet", "--tag", self.images[name],
                            str(context)], check=True, timeout=COMMAND_TIMEOUT)

    def start(self):
        self.checked(self.compose_command("up", "--detach", "--wait", "--wait-timeout", "180",
                                          "postgres"))

    def destroy(self):
        self.execute(self.compose_command("down", "--volumes", "--remove-orphans",
                                          "--timeout", "5"))
        for image in self.images.values():
            self.execute(["docker", "image", "rm", image])
        return self.leftovers()

    def leftovers(self):
        label = f"label=com.docker.compose.project={self.project}"
        found = []
        for command in (["docker", "ps", "--all"], ["docker", "volume", "ls"],
                        ["docker", "network", "ls"]):
            found += self.checked([*command, "--quiet", "--filter", label]).split()
        for image in self.images.values():
            found += self.checked(["docker", "image", "ls", "--quiet", image]).split()
        return found

    def assert_no_password(self, text):
        leaked = [user for user, password in self.passwords.items() if password in text]
        if leaked:
            raise AssertionError(f"Aparece la contraseña de {', '.join(leaked)}")

    def run_image(self, *command, options=(), extra=None):
        result = self.execute(self.compose_command("run", "--rm", "--no-TTY", "--no-deps",
                                                   *options, "migrations", *command),
                              extra=extra)
        output = result.stdout + result.stderr
        self.assert_no_password(output)
        return result.returncode, output

    def migrate(self):
        code, output = self.run_image()
        if code != 0:
            raise AssertionError(f"migrate terminó con código {code}\n{output}")
        return output

    def rollback(self, *arguments):
        code, output = self.run_image("rollback", *arguments)
        if code != 0:
            raise AssertionError(f"rollback terminó con código {code}\n{output}")
        return output

    def psql_command(self, user, *options):
        return self.compose_command(
            "exec", "--no-TTY", "--env", "PGPASSWORD", "postgres", "psql",
            "--host", "127.0.0.1", "--username", user, "--dbname", "techo", "--no-psqlrc",
            "--quiet", "--tuples-only", "--no-align", "--field-separator", FIELD_SEPARATOR,
            "--set", "VERBOSITY=verbose", *options, "--file", "-")

    def psql(self, user, script, stop_on_error=True):
        options = ("--set", "ON_ERROR_STOP=1") if stop_on_error else ()
        return self.execute(self.psql_command(user, *options), text=script,
                            extra={"PGPASSWORD": self.passwords[user]})

    def sql(self, script, user=OWNER):
        result = self.psql(user, script)
        if result.returncode != 0:
            raise AssertionError(f"Falló como {user}: {script}\n{result.stderr}")
        return result.stdout

    def rows(self, query, user=OWNER):
        return [tuple(line.split(FIELD_SEPARATOR))
                for line in self.sql(query, user).split("\n") if line]

    def sqlstates(self, user, statements):
        script = "".join(f"BEGIN READ WRITE;\n{statement};\n"
                         f"\\echo @result {index} :SQLSTATE\nROLLBACK;\n"
                         for index, statement in enumerate(statements))
        result = self.psql(user, script, stop_on_error=False)
        found = dict(re.findall(r"^@result (\d+) (\w{5})$", result.stdout, re.MULTILINE))
        if len(found) != len(statements):
            raise AssertionError(f"psql no respondió todo como {user}\n{result.stderr}")
        return [found[str(index)] for index in range(len(statements))]

    def applied_versions(self):
        applied = {}
        for schema in SCHEMAS:
            [(exists,)] = self.rows(
                f"SELECT to_regclass('{schema}.flyway_schema_history') IS NOT NULL")
            applied[schema] = sorted(version for (version,) in self.rows(
                f"SELECT version FROM {schema}.flyway_schema_history "
                "WHERE type = 'SQL' AND success")) if exists == "t" else []
        return applied

    def wait_for(self, query, description, timeout=90):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.rows(query, user=SUPERUSER) == [("t",)]:
                return
            time.sleep(0.5)
        raise AssertionError(f"No se dio a tiempo: {description}")
