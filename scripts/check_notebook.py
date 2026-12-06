"""Execute the notebook in the current Python environment without registering a kernel."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import nbformat
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
from nbclient import NotebookClient


def main():
    root = Path(__file__).resolve().parents[1]
    notebook = nbformat.read(root / "notebooks/experiment.ipynb", as_version=4)
    nbformat.validate(notebook)
    with TemporaryDirectory(prefix="mailblocks-kernel-") as temporary:
        kernel = Path(temporary) / "mailblocks"
        kernel.mkdir()
        (kernel / "kernel.json").write_text(
            json.dumps(
                {
                    "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
                    "display_name": "MailBlocks check",
                    "language": "python",
                }
            ),
            encoding="utf-8",
        )
        manager = KernelManager(
            kernel_name="mailblocks", kernel_spec_manager=KernelSpecManager(kernel_dirs=[temporary])
        )
        client = NotebookClient(
            notebook, km=manager, timeout=120, resources={"metadata": {"path": str(root)}}
        )
        try:
            client.execute()
        finally:
            if manager.has_kernel:
                manager.shutdown_kernel(now=True)
    output = root / "outputs/experiment.executed.ipynb"
    output.parent.mkdir(exist_ok=True)
    nbformat.write(notebook, output)
    print(f"Executed all notebook cells: {output}")


if __name__ == "__main__":
    main()
