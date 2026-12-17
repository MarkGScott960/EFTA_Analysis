"""Stage registry: command-line name to stage class."""
from .layer0_files import Layer0Files
from .layer1_derive import Layer1Derive
from .layer1_pilot import Layer1DerivePilot, Layer1ReadPilot, ProtectedPagesPilot
from .layer1_read import Layer1Read
from .objects_pilot import ObjectsPilot
from .protected_pages import ProtectedPages
from .withdrawn_pilot import WithdrawnPilot
from .word_pilot import WordPilot

STAGES = {
    "layer0": Layer0Files,
    "layer1-read": Layer1Read,
    "layer1-derive": Layer1Derive,
    "protected-pages": ProtectedPages,
    "layer1-read-pilot": Layer1ReadPilot,
    "layer1-derive-pilot": Layer1DerivePilot,
    "protected-pages-pilot": ProtectedPagesPilot,
    "word-pilot": WordPilot,
    "objects-pilot": ObjectsPilot,
    "withdrawn-pilot": WithdrawnPilot,
}
