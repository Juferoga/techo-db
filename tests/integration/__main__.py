import signal
import sys
import unittest

from tests import ROOT
from tests.integration import environment

FIXTURE = environment.DIRECTORY / "postgres"
UPSTREAM = ROOT.parent.parent / "tools" / "techo-dev" / "images" / "postgres"


def contents(directory):
    return {path.relative_to(directory).as_posix(): path.read_bytes()
            for path in directory.rglob("*") if path.is_file()}


def fixture_differences():
    ours, theirs = contents(FIXTURE), contents(UPSTREAM)
    return sorted(name for name in ours.keys() | theirs.keys()
                  if ours.get(name) != theirs.get(name))


def interrupt(*_):
    raise KeyboardInterrupt


def run_checks():
    suite = unittest.defaultTestLoader.discover(
        str(environment.DIRECTORY), pattern="check_*.py", top_level_dir=str(ROOT))
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    return result.testsRun > 0 and result.wasSuccessful()


def main():
    if not UPSTREAM.is_dir():
        print("techo-dev no está al lado: no se compara la copia de su Postgres.")
    elif fixture_differences():
        print("La copia del Postgres de techo-dev está desactualizada: "
              f"{', '.join(fixture_differences())}")
        return 1
    else:
        print("La copia del Postgres es igual a la de techo-dev.")
    database = environment.DisposableDatabase()
    environment.use(database)
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGHUP, interrupt)
    successful = False
    try:
        database.build()
        print(f"Levantando el proyecto {database.project}", flush=True)
        database.start()
        successful = run_checks()
    finally:
        leftovers = database.destroy()
        print(f"Quedaron recursos de {database.project}: {leftovers}" if leftovers
              else f"Se borró todo lo de {database.project}.")
    return 0 if successful and not leftovers else 1


if __name__ == "__main__":
    sys.exit(main())
