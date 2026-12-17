"""Layer 1, derive stage: the judgments, computed from the as-read tables. Opens no PDF.

    stamps               every stamp candidate on a page, and which one is the page's stamp
    pageTextMeasures     per page and text source: counts without the stamp, hasText,
                         alphaWordShare, wordBoxCoverage, and the stamp result
    pageObjectMeasures   per page: image coverage and standard drawings

Every threshold comes from config.yaml (layer1Derive), so changing one means re-running
this stage (minutes), never re-reading the PDFs. The work is done in DuckDB, one part of
the read stage at a time.
"""
import pyarrow.parquet as pq

from .. import io as ssio
from ..runner import Part, PartResult, Stage, StageStop, latest_complete_record, table_base
from ..schemas import arrow_schema, load_schema
from .layer1_read import Layer1Read

DERIVE_KEYS = ("hasTextMinChars", "alphaWordMinLetters", "alphaWordMaxLetters", "fullPageImageMinCoverage",
               "standardDrawingMinAreaShare", "lightFillMinLuminance")
STAMP_WORD = "EFTA[0-9]{8}"             # the whole stamp in one word
STAMP_PREFIX, STAMP_DIGITS = "EFTA", "[0-9]{8}"     # or split over two neighboring words


def derive_settings(config):
    settings = config.committed.get("layer1Derive")
    ok = isinstance(settings, dict) and set(settings) == set(DERIVE_KEYS)
    if ok:
        whole = lambda key: isinstance(settings[key], int) and not isinstance(settings[key], bool) and settings[key] >= 0
        share = lambda key: isinstance(settings[key], (int, float)) and not isinstance(settings[key], bool) and 0 <= settings[key] <= 1
        ok = (whole("hasTextMinChars") and whole("alphaWordMinLetters") and whole("alphaWordMaxLetters")
              and 1 <= settings["alphaWordMinLetters"] <= settings["alphaWordMaxLetters"]
              and share("fullPageImageMinCoverage") and share("standardDrawingMinAreaShare")
              and whole("lightFillMinLuminance") and settings["lightFillMinLuminance"] <= 1000)
    if not ok:
        raise StageStop("config.yaml: 'layer1Derive' needs " + ", ".join(DERIVE_KEYS) + " (shares between 0 and 1; "
                        "lightFillMinLuminance in thousandths, 0 to 1000).")
    return settings


def source_parts(config, sourceStage, tableName):
    """{part key: path} for one table of a finished source stage, with that stage's latest complete record."""
    record = latest_complete_record(config, sourceStage.name)
    schema = load_schema(tableName, config.schemasDir)
    base = table_base(config, sourceStage, tableName, schema)
    found = {str(path.relative_to(base).with_suffix("")).replace("\\", "/"): path
             for path in sorted(base.glob("dataSet=*/part-*.parquet"))}
    if record is None or not found:
        raise StageStop(f"Stage {sourceStage.name} has no complete run under {config.dataDir}; run it first. "
                        "Nothing was written.")
    if record["outputs"][tableName]["partCount"] != len(found):
        raise StageStop(f"Table {tableName} has {len(found)} parts on disk but the last complete run of "
                        f"{sourceStage.name} recorded {record['outputs'][tableName]['partCount']}. "
                        "Finish or re-check that stage first. Nothing was written.")
    return found, record


def source_hashes(config, sourceStage, tableNames):
    hashes = {}
    for tableName in tableNames:
        _, record = source_parts(config, sourceStage, tableName)
        hashes[f"{sourceStage.name}.{tableName}"] = record["outputs"][tableName]["contentHash"]
    return hashes


def plan_from_source(config, sourceStage, tableName):
    found, _ = source_parts(config, sourceStage, tableName)
    parts = []
    for key, path in found.items():
        dataSet, partName = key.split("/")
        parts.append(Part(dataSet=dataSet.split("=", 1)[1], partNo=int(partName.split("-")[1]),
                          unitCount=pq.read_metadata(path).num_rows, payload=key))
    return parts


def part_path(config, sourceStage, tableName, key):
    schema = load_schema(tableName, config.schemasDir)
    return table_base(config, sourceStage, tableName, schema) / (key + ".parquet")


def connect():
    import duckdb
    con = duckdb.connect()
    con.execute("set threads = 1")              # the runner already uses one process per part
    return con


def load_view(con, name, path):
    literal = path.as_posix().replace("'", "''")
    con.execute(f"create temp table {name} as select * from read_parquet('{literal}')")


def to_schema(con, sql, schema):
    """Run a query and return its result with exactly the schema's stored columns and types."""
    target = arrow_schema(schema)
    result = con.sql(sql).to_arrow_table()
    return result.select(target.names).cast(target)


def derive_tables(con, settings):
    """Given temp tables w (words), p (pages), d (drawings), i (images), build the three results as SQL."""
    letters = f"\\p{{L}}{{{settings['alphaWordMinLetters']},{settings['alphaWordMaxLetters']}}}"
    con.execute(f"""
        create temp table cand as
        with x as (
            select *, lead(text) over win as nextText, lead(wordNo) over win as nextWordNo,
                   lead(isVisible) over win as nextVisible, lead(y1) over win as nextY1
            from w window win as (partition by fileId, pageNo, blockNo, lineNo order by wordNo))
        select fileId, pageNo, blockNo, lineNo, wordNo, 1 as wordCount,
               cast(substr(text, 5) as bigint) as stampNumber, coalesce(isVisible, false) as isVisible,
               y1 as bottom, x0
        from x where regexp_full_match(text, '{STAMP_WORD}')
        union all
        select fileId, pageNo, blockNo, lineNo, wordNo, 2, cast(nextText as bigint),
               coalesce(isVisible, false) and coalesce(nextVisible, false), greatest(y1, nextY1), x0
        from x where text = '{STAMP_PREFIX}' and regexp_full_match(nextText, '{STAMP_DIGITS}')
                 and nextWordNo = wordNo + 1""")
    con.execute("""
        create temp table ranked as
        select *, cast(row_number() over (partition by fileId, pageNo order by blockNo, lineNo, wordNo) as integer)
                      as candidateNo,
               row_number() over (partition by fileId, pageNo
                                  order by isVisible desc, bottom desc, x0 desc, blockNo, lineNo, wordNo) = 1
                      as isChosen
        from cand""")
    con.execute("""
        create temp table stamps as
        select r.*, r.stampNumber = c.stampNumber as matchesChosen
        from ranked r join (select fileId, pageNo, stampNumber from ranked where isChosen) c using (fileId, pageNo)""")
    con.execute("""
        create temp table stampWords as
        select fileId, pageNo, blockNo, lineNo, wordNo from stamps where matchesChosen
        union
        select fileId, pageNo, blockNo, lineNo, wordNo + 1 from stamps where matchesChosen and wordCount = 2""")
    con.execute(f"""
        create temp table textMeasures as
        with ww as (
            select w.*, s.wordNo is not null as isStamp
            from w left join stampWords s using (fileId, pageNo, blockNo, lineNo, wordNo)),
        agg as (
            select fileId, pageNo,
                   count(*) filter (where not isStamp) as wordCount,
                   coalesce(sum(length(text)) filter (where not isStamp), 0) as charCount,
                   count(*) filter (where not isStamp and regexp_full_match(text, '{letters}')) as alphaWords,
                   coalesce(sum(cast(x1 - x0 as double) * (y1 - y0)) filter (where not isStamp), 0) as boxArea,
                   coalesce(sum(length(text)) filter (where isStamp and isVisible), 0) as visibleStampChars,
                   coalesce(sum(length(text)) filter (where not isStamp and isVisible), 0) as visibleOtherChars
            from ww group by 1, 2),
        st as (
            select fileId, pageNo, count(*) as stampCandidates,
                   max(stampNumber) filter (where isChosen) as stampNumber,
                   bool_or(isChosen and isVisible) as chosenVisible
            from stamps group by 1, 2)
        select p.fileId, p.pageNo, p.readError is null as wasRead,
               coalesce(a.wordCount, 0) as wordCount, coalesce(a.charCount, 0) as charCount,
               coalesce(a.alphaWords, 0) as alphaWords, coalesce(a.boxArea, 0) as boxArea,
               coalesce(a.visibleStampChars, 0) as visibleStampChars,
               coalesce(a.visibleOtherChars, 0) as visibleOtherChars,
               coalesce(st.stampCandidates, 0) as stampCandidates, st.stampNumber, st.chosenVisible,
               p.eftaExpected, cast(p.pageWidth as double) * p.pageHeight as pageArea
        from p left join agg a using (fileId, pageNo) left join st using (fileId, pageNo)""")
    stampsSql = """
        select fileId, pageNo, candidateNo, blockNo, lineNo, wordNo, wordCount, stampNumber, isVisible, bottom,
               isChosen, matchesChosen
        from stamps order by fileId, pageNo, candidateNo"""
    textSql = f"""
        select fileId, pageNo,
               case when wasRead then wordCount end as wordCount,
               case when wasRead then charCount end as charCount,
               case when wasRead then charCount > {settings['hasTextMinChars']} end as hasText,
               case when wasRead and wordCount > 0 then cast(alphaWords as double) / wordCount end as alphaWordShare,
               case when wasRead and pageArea > 0 then least(boxArea / pageArea, 1.0) end as wordBoxCoverage,
               case when wasRead then stampNumber end as stampNumber,
               case when wasRead then stampNumber = eftaExpected end as stampMatches,
               case when wasRead then stampCandidates end as stampCandidates,
               case when not wasRead or stampNumber is null then null
                    when chosenVisible then 'visible' else 'invisibleOnly' end as stampFoundBy,
               case when wasRead then visibleStampChars end as visibleStampChars,
               case when wasRead then visibleOtherChars end as visibleOtherChars
        from textMeasures order by fileId, pageNo"""
    objectSql = f"""
        with ds as (
            select d.fileId, d.pageNo, count(*) as drawings,
                   count(*) filter (where d.fillLuminance >= {settings['lightFillMinLuminance']}
                       and cast(d.x1 - d.x0 as double) * (d.y1 - d.y0)
                           >= {settings['standardDrawingMinAreaShare']} * cast(p.pageWidth as double) * p.pageHeight)
                       as standardDrawings
            from d join p using (fileId, pageNo) group by 1, 2),
        im as (select fileId, pageNo, min(widthPx) as widthPx, min(heightPx) as heightPx from i group by 1, 2),
        base as (
            select p.*, coalesce(ds.drawings, 0) as drawings, coalesce(ds.standardDrawings, 0) as standardDrawings,
                   im.widthPx, im.heightPx, t.visibleOtherChars,
                   cast(p.pageWidth as double) * p.pageHeight as pageArea,
                   cast(greatest(least(p.imageX1, p.pageWidth) - greatest(p.imageX0, 0), 0) as double)
                       * greatest(least(p.imageY1, p.pageHeight) - greatest(p.imageY0, 0), 0) as imageArea
            from p left join ds using (fileId, pageNo) left join im using (fileId, pageNo)
                   left join textMeasures t using (fileId, pageNo)),
        m as (
            select *, case when readError is not null or pageArea <= 0 then null
                           when imagePaintCount = 0 then 0.0 else imageArea / pageArea end as coverage,
                   drawings = 1 and standardDrawings = 1 as standard
            from base)
        select fileId, pageNo, coverage as largestImageCoverage,
               coverage >= {settings['fullPageImageMinCoverage']} as fullPageImage,
               case when readError is null and imageCount = 1 and imagePaintCount = 1
                         and imageX1 > imageX0 and imageY1 > imageY0
                    then case when rotation in (90, 270) then widthPx * 7200.0 / (imageY1 - imageY0)
                              else widthPx * 7200.0 / (imageX1 - imageX0) end end as imageDpi,
               case when readError is null then standard end as drawingsAreStandard
        from m order by fileId, pageNo"""
    return stampsSql, textSql, objectSql


class Layer1Derive(Stage):
    name = "layer1Derive"
    layerDir = "layer1"
    tables = ("stamps", "pageTextMeasures", "pageObjectMeasures")
    parallel = True
    needsDataRoot = False
    configKeys = ("layer1Derive",)
    logicVersion = 1
    fingerprintLibraries = ("duckdb",)
    requiresCleanTree = True
    textSource = "dojLayer"
    unitLabel = "pages"
    sourceStage = Layer1Read
    sourceTables = ("words", "pages", "drawings", "images")

    def before_run(self, config):
        derive_settings(config)

    def input_hashes(self, config):
        return source_hashes(config, self.sourceStage(), self.sourceTables)

    def plan(self, config):
        return plan_from_source(config, self.sourceStage(), "pages")

    def process(self, config, part):
        settings = derive_settings(config)
        source = self.sourceStage()
        con = connect()
        try:
            for view, tableName in (("w", "words"), ("p", "pages"), ("d", "drawings"), ("i", "images")):
                load_view(con, view, part_path(config, source, tableName, part.payload))
            stampsSql, textSql, objectSql = derive_tables(con, settings)
            tables = {
                "stamps": to_schema(con, stampsSql, load_schema("stamps", config.schemasDir)),
                "pageTextMeasures": to_schema(con, textSql, load_schema("pageTextMeasures", config.schemasDir)),
                "pageObjectMeasures": to_schema(con, objectSql, load_schema("pageObjectMeasures", config.schemasDir)),
            }
        finally:
            con.close()
        return PartResult(tables=tables, metrics={"pages": tables["pageObjectMeasures"].num_rows,
                                                  "stampCandidates": tables["stamps"].num_rows})
