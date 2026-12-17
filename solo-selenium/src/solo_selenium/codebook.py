"""Generate docs/codebook.md from the schema files."""
from .schemas import load_all_schemas

TIER_NAMES = {1: "1 (working)", 2: "2 (research)", 3: "3 (public)"}


def render_codebook(schemasDir):
    lines = [
        "# Codebook",
        "",
        "Generated from the files in `schemas/` by `python -m solo_selenium codebook`. "
        "Do not edit by hand; change the schema file and regenerate.",
        "",
        "How to read it:",
        "",
        "- Kind: `stored` is read directly from the source, `derived` is computed by pinned code, "
        "`predicted` is a model or heuristic output.",
        "- Tier: the lowest release tier that may contain the column. Tier 1 is the working tier "
        "(Mark only), tier 2 the research tier, tier 3 the public tier. A tier 3 column may appear "
        "in every tier; a tier 1 column never leaves the working tier.",
        "- Every table is partitioned by `dataSet`, which is stored in the folder name, not inside "
        "the Parquet files. Tables that can hold more than one text source add a `textSource` folder above it.",
        "- Positions and sizes on a page are whole numbers in hundredths of a PDF point (7,200 is one inch), "
        "on the page as displayed, measured from its top left corner. Whole numbers keep the tables "
        "identical across operating systems.",
        "- An empty cell in the data (null) means the value is absent, not applicable, or could not "
        "be determined; each definition says which.",
        "",
    ]
    schemas = sorted(load_all_schemas(schemasDir), key=lambda s: (str(s["layer"]), s["table"]))
    for schema in schemas:
        lines.append(f"## {schema['table']}")
        lines.append("")
        lines.append(f"- Layer: {schema['layer']}")
        lines.append(f"- Schema version: {schema['schemaVersion']}")
        lines.append(f"- Primary key: {', '.join('`' + k + '`' for k in schema['primaryKey'])}")
        if schema.get("partitionBy"):
            lines.append(f"- Folders: {', '.join('`' + k + '`' for k in schema['partitionBy'])} "
                         "(outermost first; stored in folder names, not inside the Parquet files)")
        if schema.get("tableTier"):
            lines.append(f"- Table tier: {TIER_NAMES[schema['tableTier']]}. The whole table stays at or below "
                         "this tier, whatever the column tiers say.")
        if schema.get("status"):
            lines.append(f"- Status: {schema['status']}")
        if schema.get("description"):
            lines.append(f"- {schema['description']}")
        lines.append("")
        lines.append("| Column | Type | Kind | Tier | Definition |")
        lines.append("|---|---|---|---|---|")
        for column in schema["columns"]:
            definition = " ".join(str(column["definition"]).split()).replace("|", "\\|")
            lines.append(f"| `{column['name']}` | {column['type']} | {column['kind']} | "
                         f"{TIER_NAMES[column['tier']]} | {definition} |")
        lines.append("")
    return "\n".join(lines)
