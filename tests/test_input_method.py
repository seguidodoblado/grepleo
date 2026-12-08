"""El paquete cambia el método de entrada IBus por el de GTK (tildes flotantes, #4)."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
CODE = "import os, grepleo; print(os.environ.get('GTK_IM_MODULE', '<sin definir>'))"


@pytest.mark.parametrize(("before", "after"), [
    ("ibus", "simple"),
    ("fcitx", "fcitx"),
    ("simple", "simple"),
    (None, "<sin definir>"),
])
def test_input_method(before, after):
    env = {k: v for k, v in os.environ.items() if k != "GTK_IM_MODULE"}
    env["PYTHONPATH"] = str(SRC)
    if before is not None:
        env["GTK_IM_MODULE"] = before
    out = subprocess.run([sys.executable, "-c", CODE], env=env, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == after
