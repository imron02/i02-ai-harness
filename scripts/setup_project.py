from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from i02_harness.cli import main
raise SystemExit(main(["setup-project", *sys.argv[1:]]))
