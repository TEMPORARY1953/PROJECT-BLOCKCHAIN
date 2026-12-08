"""Execute notebook with workspace venv; do not install global Jupyter kernels."""

import sys
import os
from pathlib import Path
import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager, KernelSpec

ROOT = Path(__file__).resolve().parents[1]
os.environ["IPYTHONDIR"] = str(ROOT / "tmp/ipython")
os.environ["JUPYTER_RUNTIME_DIR"] = str(ROOT / "tmp/jupyter")


class LocalKernelSpecManager(KernelSpecManager):
    def get_kernel_spec(self, kernel_name):
        return KernelSpec(
            argv=[
                sys.executable,
                "-m",
                "ipykernel_launcher",
                "--log-level=ERROR",
                "-f",
                "{connection_file}",
            ],
            display_name="Workspace Python",
            language="python",
            resource_dir=str(ROOT),
        )


if __name__ == "__main__":
    path = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "notebooks/research.ipynb")
    nb = nbformat.read(path, as_version=4)
    km = KernelManager(
        kernel_name="python3", kernel_spec_manager=LocalKernelSpecManager()
    )
    client = NotebookClient(
        nb,
        km=km,
        timeout=180,
        resources={"metadata": {"path": str(ROOT)}},
        allow_errors=False,
    )
    client.execute()
    if km.has_kernel:
        km.shutdown_kernel(now=True)
    nbformat.write(nb, path)
    print("Executed notebook: all code cells completed, no error outputs")
