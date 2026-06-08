import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = PROJECT_ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from onboardiq.rag.indexing.build_faiss_index import build_index


def main() -> None:
    saved_path = build_index()
    print(f"Policy index built successfully at: {saved_path}")


if __name__ == "__main__":
    main()
