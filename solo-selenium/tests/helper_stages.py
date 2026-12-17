"""Stages used only by the tests."""
import os

from solo_selenium import io as ssio
from solo_selenium.runner import PartResult
from solo_selenium.stages.word_pilot import WordPilot


class DyingWordPilot(WordPilot):
    """Dies without cleanup at the part named by SS_DIE_AT, as a power cut would."""

    parallel = False

    def process(self, config, part):
        if os.environ.get("SS_DIE_AT") == part.key:
            path = ssio.part_path(config.dataDir, self.layerDir, "pilotWords", 0, part.dataSet, part.partNo)
            path.parent.mkdir(parents=True, exist_ok=True)
            (path.parent / (path.name + ".tmp-99999")).write_bytes(b"half-written part")
            os._exit(9)
        return super().process(config, part)


class WrongColumnPilot(WordPilot):
    """Returns a table with a column the schema does not define."""

    parallel = False

    def process(self, config, part):
        result = super().process(config, part)
        result.tables["pilotWords"]["surprise"] = [1] * len(result.tables["pilotWords"]["text"])
        return PartResult(tables=result.tables, errors=result.errors, metrics=result.metrics)
