import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ecl_engine.pipeline import run  # noqa: E402

if __name__ == "__main__":
    print(json.dumps(run(), indent=2, default=str))
