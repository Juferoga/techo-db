from tests import SCHEMAS

SCHEMA_LIST = ", ".join(f"'{schema}'" for schema in SCHEMAS)

COLUMNS = f"""
SELECT n.nspname || '.' || c.relname, a.attname, format_type(a.atttypid, a.atttypmod),
       NOT a.attnotnull, coalesce(pg_get_expr(d.adbin, d.adrelid), '')
FROM pg_attribute a
JOIN pg_class c ON c.oid = a.attrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
WHERE n.nspname IN ({SCHEMA_LIST}) AND c.relkind IN ('r', 'p') AND a.attnum > 0
  AND NOT a.attisdropped AND c.relname <> 'flyway_schema_history'
ORDER BY 1, a.attnum
"""

CONSTRAINTS = f"""
SELECT n.nspname || '.' || c.relname, k.conname, k.contype,
       (SELECT string_agg(a.attname, ',' ORDER BY item.position)
        FROM unnest(k.conkey) WITH ORDINALITY item(number, position)
        JOIN pg_attribute a ON a.attrelid = k.conrelid AND a.attnum = item.number),
       coalesce(fn.nspname || '.' || f.relname, ''),
       coalesce((SELECT string_agg(a.attname, ',' ORDER BY item.position)
        FROM unnest(k.confkey) WITH ORDINALITY item(number, position)
        JOIN pg_attribute a ON a.attrelid = k.confrelid AND a.attnum = item.number), ''),
       pg_get_constraintdef(k.oid), k.convalidated
FROM pg_constraint k
JOIN pg_class c ON c.oid = k.conrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
LEFT JOIN pg_class f ON f.oid = k.confrelid
LEFT JOIN pg_namespace fn ON fn.oid = f.relnamespace
WHERE n.nspname IN ({SCHEMA_LIST}) AND c.relname <> 'flyway_schema_history'
ORDER BY 1, 2
"""

INDEXES = f"""
SELECT n.nspname || '.' || t.relname, i.relname,
       (SELECT string_agg(a.attname, ',' ORDER BY item.position)
        FROM unnest(x.indkey::int2[]) WITH ORDINALITY item(number, position)
        JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = item.number),
       x.indisunique, coalesce(pg_get_expr(x.indpred, x.indrelid), ''),
       EXISTS (SELECT 1 FROM pg_constraint k
               WHERE k.conindid = x.indexrelid AND k.contype IN ('p', 'u'))
FROM pg_index x
JOIN pg_class i ON i.oid = x.indexrelid
JOIN pg_class t ON t.oid = x.indrelid
JOIN pg_namespace n ON n.oid = t.relnamespace
WHERE n.nspname IN ({SCHEMA_LIST}) AND t.relname <> 'flyway_schema_history'
ORDER BY 1, 2
"""

RELATIONS = f"""
SELECT n.nspname, c.relname, c.relkind, pg_get_userbyid(c.relowner)
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname IN ({SCHEMA_LIST})
ORDER BY 1, 2
"""

GRANTS = f"""
SELECT n.nspname || '.' || c.relname, pg_get_userbyid(entry.grantee),
       string_agg(entry.privilege_type, ',' ORDER BY entry.privilege_type)
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace,
LATERAL aclexplode(c.relacl) entry
WHERE n.nspname IN ({SCHEMA_LIST})
GROUP BY 1, 2
ORDER BY 1, 2
"""

LOOSE_OBJECTS = f"""
SELECT n.nspname, p.proname FROM pg_proc p
JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname IN ({SCHEMA_LIST})
UNION ALL
SELECT n.nspname, t.typname FROM pg_type t
JOIN pg_namespace n ON n.oid = t.typnamespace
WHERE n.nspname IN ({SCHEMA_LIST}) AND t.typrelid = 0 AND t.typelem = 0
ORDER BY 1, 2
"""


def snapshot(database):
    return {name: database.rows(query) for name, query in
            (("columns", COLUMNS), ("constraints", CONSTRAINTS), ("indexes", INDEXES),
             ("relations", RELATIONS), ("grants", GRANTS), ("loose", LOOSE_OBJECTS))}
