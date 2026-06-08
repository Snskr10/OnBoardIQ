from pathlib import Path
import sys

from IPython.display import Image, display

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = PROJECT_ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from onboardiq.graph.builder import build_onboardiq_graph


def show_graph_image(output_file: Path | None = None) -> Path:
    """
    Build the graph, render it as PNG, save it, and display it inline.
    """
    app = build_onboardiq_graph()
    png_bytes = app.get_graph().draw_mermaid_png()

    if output_file is None:
        output_file = PROJECT_ROOT / "graph.png"

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_bytes(png_bytes)

    display(Image(data=png_bytes))
    return output_file


if __name__ == "__main__":
    saved_path = show_graph_image()
    print(f"Graph image saved to: {saved_path}")
