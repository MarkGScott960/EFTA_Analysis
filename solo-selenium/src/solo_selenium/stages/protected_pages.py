"""The protected-page list (phase-1-spec.md section 6). Opens no PDF.

A protected page is one that no person and no agentic LLM may open, render, or be shown.
Version 0 of the definition is provisional and is meant to err on the side of listing:

    readError             the page could not be read, so what it holds is unknown
    noText                the page has an image and no usable text (hasText is false)
    lowText               the page has an image and text, but little of it and little of that
                          looks like words: wordBoxCoverage below protectedPages.minWordBoxCoverage
                          and alphaWordShare below protectedPages.minAlphaWordShare. Both must
                          hold; a threshold left null is not asked for, and with both null the
                          rule is off.

The two thresholds were set from the layer 1 pilot report (0.02 and 0.3, ruled 2026-12-17),
which reports counts only. The two measures do not cleanly separate photographs from short
or numeric documents; a measure computed from the pixels is planned for version 1. The list is its own table so the definition can change without touching layer 1.
"""
from ..runner import PartResult, Stage, StageStop
from ..schemas import load_schema
from .layer1_derive import (Layer1Derive, connect, load_view, part_path, plan_from_source, source_hashes,
                            to_schema)
from .layer1_read import Layer1Read

PROTECTED_KEYS = ("definitionVersion", "minWordBoxCoverage", "minAlphaWordShare")


def protected_settings(config):
    settings = config.committed.get("protectedPages")
    ok = isinstance(settings, dict) and set(settings) == set(PROTECTED_KEYS)
    if ok:
        share = lambda key: settings[key] is None or (
            isinstance(settings[key], (int, float)) and not isinstance(settings[key], bool) and 0 <= settings[key] <= 1)
        ok = (isinstance(settings["definitionVersion"], int) and not isinstance(settings["definitionVersion"], bool)
              and settings["definitionVersion"] >= 0 and share("minWordBoxCoverage") and share("minAlphaWordShare"))
    if not ok:
        raise StageStop("config.yaml: 'protectedPages' needs definitionVersion (a whole number), "
                        "minWordBoxCoverage and minAlphaWordShare (null, or a share between 0 and 1).")
    return settings


def protected_sql(settings):
    coverage = settings["minWordBoxCoverage"]
    alpha = settings["minAlphaWordShare"]
    if coverage is None and alpha is None:
        coverageRule = alphaRule = "false"
    else:               # both must hold; a threshold that is null is not asked for
        coverageRule = "true" if coverage is None else f"coalesce(t.wordBoxCoverage, 0) < {float(coverage)}"
        alphaRule = "true" if alpha is None else f"coalesce(t.alphaWordShare, 0) < {float(alpha)}"
    return f"""
        with j as (
            select p.fileId, p.pageNo, p.readError is not null as failed,
                   coalesce(p.imageCount, 0) >= 1 or coalesce(p.imagePaintCount, 0) >= 1 as hasImage,
                   coalesce(t.hasText, false) as hasText, {coverageRule} as lowCoverage, {alphaRule} as lowAlpha
            from p left join t using (fileId, pageNo)),
        r as (
            select fileId, pageNo, concat_ws('+',
                       case when failed then 'readError' end,
                       case when not failed and hasImage and not hasText then 'noText' end,
                       case when not failed and hasImage and hasText and lowCoverage and lowAlpha then 'lowText' end) as reason
            from j)
        select fileId, pageNo, reason, cast({int(settings['definitionVersion'])} as integer) as definitionVersion
        from r where reason <> '' order by fileId, pageNo"""


class ProtectedPages(Stage):
    name = "protectedPages"
    layerDir = "layer1"
    tables = ("protectedPages",)
    parallel = True
    needsDataRoot = False
    configKeys = ("protectedPages",)
    logicVersion = 1
    fingerprintLibraries = ("duckdb",)
    requiresCleanTree = True
    unitLabel = "pages"
    readStage = Layer1Read
    deriveStage = Layer1Derive

    def before_run(self, config):
        protected_settings(config)

    def input_hashes(self, config):
        hashes = source_hashes(config, self.readStage(), ("pages",))
        hashes.update(source_hashes(config, self.deriveStage(), ("pageTextMeasures",)))
        return hashes

    def plan(self, config):
        return plan_from_source(config, self.readStage(), "pages")

    def process(self, config, part):
        settings = protected_settings(config)
        con = connect()
        try:
            load_view(con, "p", part_path(config, self.readStage(), "pages", part.payload))
            load_view(con, "t", part_path(config, self.deriveStage(), "pageTextMeasures", part.payload))
            table = to_schema(con, protected_sql(settings), load_schema("protectedPages", config.schemasDir))
        finally:
            con.close()
        return PartResult(tables={"protectedPages": table}, metrics={"protectedPages": table.num_rows})
