"""Layer 1 pilot: the real layer 1 stages on the S-1 sample, written under data/scoping/layer1-pilot.

The pilot is a rehearsal. It runs the same code as the full run on 17,844 sampled files
(long files read to wordPilot.maxPagesPerFile pages), so its report shows time, memory,
table sizes, and the distributions the thresholds are set from, before the full run is
committed to. Pilot tables are throwaway and are never layer tables; that is why these
stages do not require committed code.
"""
import collections

from .. import io as ssio
from .layer1_derive import Layer1Derive
from .layer1_read import Layer1Read
from .protected_pages import ProtectedPages
from .word_pilot import draw_sample

PILOT_DIR = "scoping/layer1-pilot"


class Layer1ReadPilot(Layer1Read):
    name = "layer1ReadPilot"
    layerDir = PILOT_DIR
    requiresCleanTree = False
    configKeys = ("excludedSets", "layer1", "seed", "wordPilot")

    def select_files(self, config, rows):
        sample, _ = draw_sample(config.manifestPath, config.excludedSets, config.wordPilot, config.seed)
        chosen = {(dataSet, fileName) for dataSet, fileName, _, _ in sample}
        cap = config.wordPilot["maxPagesPerFile"]
        bySet = collections.defaultdict(list)
        for row in rows:
            if (row["dataSet"], row["fileName"]) in chosen:
                bySet[row["dataSet"]].append(dict(row, pagesPlanned=min(row["pageCount"], cap)))
        return dict(bySet)

    def input_hashes(self, config):
        hashes = super().input_hashes(config)
        hashes["manifest"] = ssio.sha256_file(config.manifestPath)
        return hashes


class Layer1DerivePilot(Layer1Derive):
    name = "layer1DerivePilot"
    layerDir = PILOT_DIR
    requiresCleanTree = False
    sourceStage = Layer1ReadPilot


class ProtectedPagesPilot(ProtectedPages):
    name = "protectedPagesPilot"
    layerDir = PILOT_DIR
    requiresCleanTree = False
    readStage = Layer1ReadPilot
    deriveStage = Layer1DerivePilot
