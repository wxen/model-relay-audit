"""Public metrics by default. Use --source with the optional, original private archive."""
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
if '--source' in sys.argv[1:]:
    command = [sys.executable,str(here/'原档复核.py'),*sys.argv[1:]]
else:
    command = [sys.executable,str(here.parents[2]/'tools/verify.py'),'--metrics-only']
raise SystemExit(subprocess.call(command))
