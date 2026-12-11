import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _lib
handler = _lib.make(get=_lib.health)
