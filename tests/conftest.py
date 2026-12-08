import os
import tempfile

# Las pruebas comprueban los textos en español (el idioma fuente), vengan los .mo compilados o no, y nunca
# tocan los datos reales del usuario: ajustes y base de datos van a una carpeta temporal. Se fija antes de
# importar nada del paquete.
os.environ["LANGUAGE"] = "es"
if not os.environ.get("GREPLEO_GUI"):   # las de interfaz traen ya su entorno aislado (tests/test_gui.py)
    _home = tempfile.mkdtemp(prefix="grepleo-tests-")
    os.environ["HOME"] = _home
    os.environ["XDG_CONFIG_HOME"] = os.path.join(_home, "config")
    os.environ["XDG_DATA_HOME"] = os.path.join(_home, "data")

# tests/gui solo se recoge dentro del entorno aislado que prepara test_gui.py: así un `pytest` normal
# nunca abre ventanas en el escritorio ni toca los datos del usuario.
collect_ignore = [] if os.environ.get("GREPLEO_GUI") else ["gui"]
