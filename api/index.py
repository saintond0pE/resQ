import importlib.util
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(project_root))

spec = importlib.util.spec_from_file_location("resq_api", project_root / "api.py")
if spec is None or spec.loader is None:
    raise RuntimeError("Unable to load FastAPI application")

module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
app = module.app