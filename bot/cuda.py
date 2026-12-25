"""Make the CUDA libraries from the virtual environment visible to faster-whisper."""

import ctypes
import importlib.util
from pathlib import Path

# Order matters: later libraries depend on earlier ones.
_LIBRARIES = (
    ("nvidia.cublas", "libcublasLt.so.12"),
    ("nvidia.cublas", "libcublas.so.12"),
    ("nvidia.cudnn", "libcudnn.so.9"),
)


def load_cuda_libraries() -> None:
    """Load cuBLAS and cuDNN, so that LD_LIBRARY_PATH does not have to be set.

    Call this before creating a WhisperModel on the GPU.
    """
    for package, filename in _LIBRARIES:
        spec = importlib.util.find_spec(package)
        if spec is None or not spec.submodule_search_locations:
            raise RuntimeError(f"{package} is not installed. Run `uv sync`.")
        path = Path(next(iter(spec.submodule_search_locations))) / "lib" / filename
        ctypes.CDLL(str(path), mode=ctypes.RTLD_GLOBAL)
