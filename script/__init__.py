"""
Phase 12: makes script/ importable as a real package (e.g. from a future
web server as `from script.vector_store import get_collection`), while
every file inside still imports its siblings the plain way (e.g.
`from chunk_code import Chunk`) exactly as it always has.

Those plain imports only work if script/'s own folder is on Python's
import search path. Running a file directly (`python script/qa.py`)
already does that automatically. Importing this package from outside
(`import script.vector_store`) does not — so we add it here, once, the
first time anything in this package gets imported.
"""

import sys
from pathlib import Path

_this_dir = str(Path(__file__).resolve().parent)
if _this_dir not in sys.path:
    sys.path.insert(0, _this_dir)
