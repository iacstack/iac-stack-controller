"""In the disposable fixture only, distinguish state names from chunk numbers."""
import os
from pathlib import Path

if Path.cwd() != Path(os.environ["D"]) / "tree" or os.environ.get("GROUP") != "original_tf":
    raise SystemExit("Expected the numbered Terraform test tree")
with Path("tests/e2e/parity/overlay.py").open("a") as f:
    f.write("""
edit("scripts/helpers/backend.sh", "secret_suffix=$stack", "secret_suffix=${stack}-fixture")
""")
