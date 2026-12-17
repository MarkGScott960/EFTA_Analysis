"""Load schema files and check tables against them.

One YAML file per table lives in schemas/. A table is written only if its columns,
their order, and their types match its schema exactly, so the generated codebook
cannot drift from the data.
"""
import re
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import yaml

ARROW_TYPES = {
    "int32": pa.int32(),
    "int64": pa.int64(),
    "float32": pa.float32(),
    "float64": pa.float64(),
    "string": pa.string(),
    "bool": pa.bool_(),
    "date32": pa.date32(),
    "binary": pa.binary(),
}
KINDS = ("stored", "derived", "predicted")
TIERS = (1, 2, 3)
CAMEL_RE = re.compile(r"^[a-z][A-Za-z0-9]*$")
PARTITION_COLUMN = "dataSet"
EXTRA_PARTITIONS = ("textSource",)     # allowed outer partition levels, written as folders above dataSet


class SchemaError(Exception):
    """A schema file is malformed, or a table does not match its schema."""


def load_schema(tableName, schemasDir):
    path = Path(schemasDir) / f"{tableName}.yaml"
    try:
        with open(path, encoding="utf-8") as handle:
            schema = yaml.safe_load(handle)
    except FileNotFoundError:
        raise SchemaError(f"no schema file for table '{tableName}': {path}") from None
    validate_schema(schema, path)
    if schema["table"] != tableName:
        raise SchemaError(f"{path}: 'table' is '{schema['table']}', expected '{tableName}'")
    return schema


def load_all_schemas(schemasDir):
    return [load_schema(path.stem, schemasDir) for path in sorted(Path(schemasDir).glob("*.yaml"))]


def validate_schema(schema, path="schema"):
    if not isinstance(schema, dict):
        raise SchemaError(f"{path}: not a mapping")
    for key in ("table", "layer", "schemaVersion", "primaryKey", "columns"):
        if key not in schema:
            raise SchemaError(f"{path}: missing '{key}'")
    if not isinstance(schema["schemaVersion"], int) or schema["schemaVersion"] < 0:
        raise SchemaError(f"{path}: 'schemaVersion' must be a whole number")
    names = []
    for column in schema["columns"]:
        for key in ("name", "type", "kind", "definition", "tier"):
            if key not in column:
                raise SchemaError(f"{path}: a column is missing '{key}'")
        name = column["name"]
        if not CAMEL_RE.match(name):
            raise SchemaError(f"{path}: column '{name}' is not camelCase")
        if column["type"] not in ARROW_TYPES:
            raise SchemaError(f"{path}: column '{name}' has unknown type '{column['type']}'")
        if column["kind"] not in KINDS:
            raise SchemaError(f"{path}: column '{name}' has unknown kind '{column['kind']}'")
        if column["tier"] not in TIERS:
            raise SchemaError(f"{path}: column '{name}' has tier {column['tier']}; use 1, 2, or 3")
        if not str(column["definition"]).strip():
            raise SchemaError(f"{path}: column '{name}' has no definition")
        names.append(name)
    if len(set(names)) != len(names):
        raise SchemaError(f"{path}: duplicate column names")
    if names[:1] != [PARTITION_COLUMN]:
        raise SchemaError(f"{path}: the first column must be '{PARTITION_COLUMN}' (the partition)")
    if schema["columns"][0]["type"] != "string":
        raise SchemaError(f"{path}: '{PARTITION_COLUMN}' must be a string")
    for key in schema["primaryKey"]:
        if key not in names:
            raise SchemaError(f"{path}: primary key column '{key}' is not defined")
    if PARTITION_COLUMN not in schema["primaryKey"]:
        raise SchemaError(f"{path}: the primary key must include '{PARTITION_COLUMN}'")
    partitions = schema.get("partitionBy", [PARTITION_COLUMN])
    if (not isinstance(partitions, list) or not partitions or partitions[-1] != PARTITION_COLUMN
            or any(name not in EXTRA_PARTITIONS for name in partitions[:-1])
            or len(set(partitions)) != len(partitions)):
        raise SchemaError(f"{path}: 'partitionBy' must end with '{PARTITION_COLUMN}' and may start with "
                          f"{', '.join(EXTRA_PARTITIONS)}")
    types = {column["name"]: column["type"] for column in schema["columns"]}
    for name in partitions:
        if name not in schema["primaryKey"] or types.get(name) != "string":
            raise SchemaError(f"{path}: partition column '{name}' must be a string column of the primary key")
    if "tableTier" in schema and schema["tableTier"] not in TIERS:
        raise SchemaError(f"{path}: 'tableTier' must be 1, 2, or 3")


def partition_columns(schema):
    """Partition columns, outermost folder first. They live in folder names, not in the part files."""
    return list(schema.get("partitionBy", [PARTITION_COLUMN]))


def extra_partitions(schema):
    return [name for name in partition_columns(schema) if name != PARTITION_COLUMN]


def effective_tier(schema, columnName):
    """The lowest release tier a column may reach: its own tier, capped by the table's tier.

    A table with tableTier 1 stays in the working tier as a whole, whatever its columns say.
    """
    for column in schema["columns"]:
        if column["name"] == columnName:
            return min(column["tier"], schema.get("tableTier", max(TIERS)))
    raise SchemaError(f"table '{schema['table']}' has no column '{columnName}'")


def stored_columns(schema):
    """Columns written inside the Parquet files: all but the partition columns."""
    partitions = partition_columns(schema)
    return [column for column in schema["columns"] if column["name"] not in partitions]


def arrow_schema(schema):
    return pa.schema([(column["name"], ARROW_TYPES[column["type"]]) for column in stored_columns(schema)])


def key_columns(schema):
    """Primary key columns that are stored in the part files."""
    partitions = partition_columns(schema)
    return [name for name in schema["primaryKey"] if name not in partitions]


def table_from_columns(schema, columns):
    """Build a table with exactly the schema's columns and types from {name: list}."""
    target = arrow_schema(schema)
    extra = set(columns) - set(target.names)
    missing = set(target.names) - set(columns)
    if extra or missing:
        raise SchemaError(f"table '{schema['table']}': columns differ from schema "
                          f"(extra: {sorted(extra)}, missing: {sorted(missing)})")
    try:
        arrays = [pa.array(columns[field.name], type=field.type) for field in target]
    except (pa.ArrowInvalid, pa.ArrowTypeError) as exc:
        raise SchemaError(f"table '{schema['table']}': a value does not fit its column type: {exc}") from None
    return pa.Table.from_arrays(arrays, schema=target)


def key_order(table, keys):
    """(rows are in key order, two neighboring rows share a key), by comparing each row with the next.

    Uses a few one-bit columns of memory, where grouping by the key would need a copy of it.
    """
    count = table.num_rows
    if count < 2 or not keys:
        return True, False
    less = equal = None
    for key in keys:
        column = table.column(key).combine_chunks()
        first, second = column.slice(0, count - 1), column.slice(1)
        lower, same = pc.less(first, second), pc.equal(first, second)
        less = lower if less is None else pc.or_(less, pc.and_(equal, lower))
        equal = same if equal is None else pc.and_(equal, same)
    return bool(pc.all(pc.or_(less, equal)).as_py()), bool(pc.any(equal).as_py())


def check_table(table, schema):
    """Raise SchemaError unless the table matches its schema and its key is sound.

    Returns the table with its rows in key order (sorted only when they are not already).
    """
    name = schema["table"]
    target = arrow_schema(schema)
    if table.schema.names != target.names:
        raise SchemaError(f"table '{name}': columns {table.schema.names} differ from schema {target.names}")
    for field in target:
        actual = table.schema.field(field.name).type
        if actual != field.type:
            raise SchemaError(f"table '{name}': column '{field.name}' is {actual}, schema says {field.type}")
    keys = key_columns(schema)
    for key in keys:
        if table.column(key).null_count:
            raise SchemaError(f"table '{name}': key column '{key}' contains nulls")
    if keys and table.num_rows:
        ordered, repeated = key_order(table, keys)
        if not ordered:
            table = table.sort_by([(key, "ascending") for key in keys])
            ordered, repeated = key_order(table, keys)
        if repeated:
            raise SchemaError(f"table '{name}': primary key {schema['primaryKey']} is not unique")
    return table
