import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from tests import ROOT

SCRIPTS = ROOT / "scripts"
PASSWORD = "dbtest p@ss'word \"$;|&"

PSQL_DOUBLE = r'''
import json, os, re, sys
from pathlib import Path

arguments = sys.argv[1:]
state_file = Path(os.environ["DOUBLE_STATE"])
state = json.loads(state_file.read_text())
values = {flag: [arguments[index + 1] for index, item in enumerate(arguments) if item == flag]
          for flag in ("--command", "--file")}
with open(os.environ["DOUBLE_LOG"], "a") as log:
    log.write(json.dumps({"program": "psql", "arguments": arguments,
                          "environment": {key: value for key, value in os.environ.items()
                                          if key.startswith("PG")}}) + "\n")

if not values["--file"]:
    command = values["--command"][0]
    if state["failing_query"] and state["failing_query"] in command:
        sys.exit("psql: error: connection failed")
    schema = re.search(r"(\w+)\.flyway_schema_history", command).group(1)
    history = state["history"].get(schema)
    if "to_regclass" in command:
        print("f" if history is None else "t")
    else:
        for version in history:
            print(version)
    sys.exit(0)

script = values["--file"][0]
if state["failing_file"] and state["failing_file"] in script:
    print("psql: ERROR: the statement failed", file=sys.stderr)
    sys.exit(3)
removal = values["--command"][-1]
schema, version = re.search(r"DELETE FROM (\w+)\.flyway_schema_history WHERE version = '([^']+)'",
                            removal).groups()
state["history"][schema].remove(version)
state_file.write_text(json.dumps(state))
'''

FLYWAY_DOUBLE = r'''
import json, os, sys

with open(os.environ["DOUBLE_LOG"], "a") as log:
    log.write(json.dumps({"program": "flyway", "arguments": sys.argv[1:],
                          "environment": {key: value for key, value in os.environ.items()
                                          if key.startswith("FLYWAY_")}}) + "\n")
sys.exit(1 if os.environ["FLYWAY_DEFAULT_SCHEMA"] == os.environ.get("DOUBLE_FAILING_SCHEMA") else 0)
'''


class Sandbox:
    def __init__(self, test_case):
        temporary = tempfile.TemporaryDirectory()
        test_case.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.database = self.directory / "db"
        self.programs = self.directory / "programs"
        self.state_file = self.directory / "state.json"
        self.log_file = self.directory / "calls.jsonl"
        self.history = {}
        self.failing_file = None
        self.failing_query = None
        self.programs.mkdir()
        self.install("psql", PSQL_DOUBLE)
        self.install("flyway", FLYWAY_DOUBLE)

    def install(self, name, body):
        program = self.programs / name
        program.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
        program.chmod(0o755)

    def add_migration(self, schema, version, applied=True, with_rollback=True):
        migration = self.database / "migrations" / schema / f"V{version}__change.sql"
        migration.parent.mkdir(parents=True, exist_ok=True)
        migration.touch()
        if with_rollback:
            reverse = self.database / "rollback" / schema / f"V{version}__change_rollback.sql"
            reverse.parent.mkdir(parents=True, exist_ok=True)
            reverse.touch()
        if applied:
            self.history.setdefault(schema, []).append(version)

    def settings(self):
        return {"DB_HOST": "database", "DB_PORT": "5432", "DB_NAME": "techo",
                "DB_OWNER_PASSWORD": PASSWORD}

    def run(self, script, *arguments, settings=None, extra=None):
        self.state_file.write_text(json.dumps({"history": self.history,
                                               "failing_file": self.failing_file,
                                               "failing_query": self.failing_query}))
        environment = {
            "PATH": f"{self.programs}{os.pathsep}{os.environ['PATH']}",
            "TECHO_DB_ROOT": str(self.database),
            "DOUBLE_STATE": str(self.state_file),
            "DOUBLE_LOG": str(self.log_file),
            **(self.settings() if settings is None else settings),
            **(extra or {}),
        }
        result = subprocess.run(["bash", str(SCRIPTS / script), *arguments], env=environment,
                                capture_output=True, text=True, check=False, timeout=60)
        self.history = json.loads(self.state_file.read_text())["history"]
        return result

    def calls(self):
        if not self.log_file.exists():
            return []
        return [json.loads(line) for line in self.log_file.read_text().splitlines()]

    def reversals(self):
        return [call for call in self.calls() if "--file" in call["arguments"]]

    def reverted_files(self):
        return [Path(argument_after(call["arguments"], "--file")).name for call in self.reversals()]


def argument_after(arguments, flag):
    return arguments[arguments.index(flag) + 1]
