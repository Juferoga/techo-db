import datetime
import re

MIGRATION_NAME = re.compile(
    r"V(?P<version>(?P<year>\d{4})\.(?P<month>\d{2})\.(?P<day>\d{2})\.(?P<sequence>\d{2}))"
    r"__[a-z0-9]+(?:_[a-z0-9]+)*\.sql"
)
ROLLBACK_SUFFIX = "_rollback.sql"


def rollback_name(migration_name):
    return migration_name.removesuffix(".sql") + ROLLBACK_SUFFIX


def schema_folders(directory):
    return sorted(path.name for path in directory.iterdir() if path.is_dir())


def sql_files(directory):
    return sorted(directory.glob("*/*.sql"))


def stray_entries(directory):
    return sorted(
        path.relative_to(directory).as_posix()
        for path in directory.rglob("*")
        if len(path.relative_to(directory).parts) != (1 if path.is_dir() else 2)
        or (path.is_file() and path.suffix != ".sql")
    )


def version_of(name):
    match = MIGRATION_NAME.fullmatch(name)
    return match.group("version") if match else None


def has_valid_name(name):
    match = MIGRATION_NAME.fullmatch(name)
    if not match or match.group("sequence") == "00":
        return False
    try:
        datetime.date(*(int(match.group(part)) for part in ("year", "month", "day")))
    except ValueError:
        return False
    return True


def missing_pairs(migrations, rollbacks):
    expected = {(path.parent.name, rollback_name(path.name)) for path in sql_files(migrations)}
    found = {(path.parent.name, path.name) for path in sql_files(rollbacks)}
    return sorted(expected - found), sorted(found - expected)


def repeated_versions(migrations):
    owners = {}
    for path in sql_files(migrations):
        owners.setdefault(version_of(path.name), []).append(f"{path.parent.name}/{path.name}")
    return {version: names for version, names in owners.items() if len(names) > 1}


def statements(text):
    return [statement.strip() for statement in text.split(";") if statement.strip()]


def has_comment(text):
    return "--" in text or "/*" in text


def inserts_data(text):
    return re.search(r"\binsert\s+into\b", text, re.IGNORECASE) is not None


def disallowed_statements(text, allowed):
    return [statement for statement in statements(text) if not re.match(allowed, statement)]
