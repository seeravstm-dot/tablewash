"""tablewash: messy CSV/Excel in, clean typed data out - with a report of every change."""

from .pipeline import Options, Report, Table, wash_bytes, wash_file
from .writers import save, to_string

__version__ = "0.1.0"
__all__ = ["Options", "Report", "Table", "wash_bytes", "wash_file", "save", "to_string", "__version__"]
