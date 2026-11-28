"""Shared repository/source/compiler scratch paths for MS51 host regressions."""
from pathlib import Path
import os
import tempfile

ROOT = Path(os.environ.get('MS51_REPO_DIR', Path(__file__).resolve().parents[1])).resolve()
MCU = Path(os.environ.get('MS51_SOURCE_DIR', ROOT / 'MS51_code' / '260502 add PIN')).resolve()
WORK = Path(os.environ.get('MS51_TEST_WORK', ROOT / 'build' / 'ms51-host-tests')).resolve()
WORK.mkdir(parents=True, exist_ok=True)

# Keep Python and compiler scratch files beside the selected checkout/work tree,
# rather than silently sending generated files to the operating system's TEMP.
tempfile.tempdir = str(WORK)
os.environ['TEMP'] = str(WORK)
os.environ['TMP'] = str(WORK)
