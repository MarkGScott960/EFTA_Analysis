import pyarrow as pa
import pytest

from conftest import REPO_DIR
from solo_selenium import io as ssio
from solo_selenium.codebook import render_codebook
from solo_selenium.schemas import (SchemaError, check_table, load_all_schemas, load_schema,
                                   table_from_columns)

SCHEMAS = REPO_DIR / "schemas"


def gaps_columns(**changes):
    columns = {"afterFileId": [4, 9], "eftaFrom": [5, 12], "eftaTo": [6, 13], "pagesMissing": [2, 2],
               "kind": ["gap", "gap"], "kindReason": [None, None]}
    columns.update(changes)
    return columns


def test_every_schema_file_is_valid_and_layer0_columns_have_tiers():
    schemas = {s["table"]: s for s in load_all_schemas(SCHEMAS)}
    assert {"files", "gaps", "errors", "words"} <= set(schemas)
    assert schemas["files"]["primaryKey"] == ["dataSet", "fileId"]
    for table in ("files", "gaps"):
        assert all(column["tier"] in (1, 2, 3) for column in schemas[table]["columns"])


def test_codebook_is_up_to_date():
    committed = (REPO_DIR / "docs" / "codebook.md").read_text(encoding="utf-8")
    assert committed == render_codebook(SCHEMAS), "run: python -m solo_selenium codebook"


def test_table_must_match_schema():
    schema = load_schema("gaps", SCHEMAS)
    check_table(table_from_columns(schema, gaps_columns()), schema)
    with pytest.raises(SchemaError, match="columns differ"):
        table_from_columns(schema, gaps_columns(surprise=[1, 2]))
    with pytest.raises(SchemaError, match="does not fit"):
        table_from_columns(schema, gaps_columns(pagesMissing=["two", "2"]))
    wrongType = table_from_columns(schema, gaps_columns()).set_column(
        0, "afterFileId", pa.array([4, 9], type=pa.int32()))
    with pytest.raises(SchemaError, match="schema says int64"):
        check_table(wrongType, schema)
    with pytest.raises(SchemaError, match="not unique"):
        check_table(table_from_columns(schema, gaps_columns(afterFileId=[4, 4])), schema)
    with pytest.raises(SchemaError, match="nulls"):
        check_table(table_from_columns(schema, gaps_columns(kind=["gap", None])), schema)


def test_atomic_write_leaves_no_temporary_file(tmp_path):
    schema = load_schema("gaps", SCHEMAS)
    path = tmp_path / "out" / "dataSet=Data_Set_01" / "part-00000.parquet"
    ssio.write_parquet_atomic(table_from_columns(schema, gaps_columns()), path, dataRoot=tmp_path / "raw")
    assert path.is_file()
    assert ssio.find_temp_files(tmp_path) == []
    assert ssio.read_table_dir(tmp_path / "out").column("dataSet").to_pylist() == ["Data_Set_01"] * 2


def test_writes_under_the_raw_release_are_refused(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    schema = load_schema("gaps", SCHEMAS)
    table = table_from_columns(schema, gaps_columns())
    for write in (lambda p: ssio.write_parquet_atomic(table, p, raw),
                  lambda p: ssio.write_text_atomic("x", p, raw),
                  lambda p: ssio.write_json_atomic({}, p, raw)):
        with pytest.raises(ssio.WriteGuardError):
            write(raw / "sub" / "file.out")
    assert list(raw.iterdir()) == []


def test_content_hash_ignores_row_order_and_tells_null_from_empty():
    schema = load_schema("gaps", SCHEMAS)
    forward = table_from_columns(schema, gaps_columns())
    backward = table_from_columns(schema, {name: values[::-1] for name, values in gaps_columns().items()})
    keys = ["afterFileId", "kind"]
    assert ssio.content_hash(forward, keys) == ssio.content_hash(backward, keys)
    empty = table_from_columns(schema, gaps_columns(kindReason=["", None]))
    assert ssio.content_hash(forward, keys) != ssio.content_hash(empty, keys)
    changed = table_from_columns(schema, gaps_columns(eftaTo=[6, 14]))
    assert ssio.content_hash(forward, keys) != ssio.content_hash(changed, keys)
