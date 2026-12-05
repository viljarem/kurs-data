"""kursdata – daglige kurser (OHLCV) per børs, hentet fra Yahoo etter børsslutt."""
__version__ = "1.1.0"

from .konfig import BORSER
from .lager import les_priser, utbyttejuster

__all__ = ["BORSER", "les_priser", "utbyttejuster"]
