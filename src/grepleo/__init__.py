"""Grepleo: búsqueda de empleo con evaluación de criterios, para escritorio GTK 4."""
import os as _os

# IBus 1.5.29 con GTK4 no confirma la tecla muerta (la tilde queda flotando). El método
# integrado de GTK compone bien las teclas muertas. Debe fijarse antes de que GTK arranque.
if _os.environ.get("GTK_IM_MODULE") == "ibus":
    _os.environ["GTK_IM_MODULE"] = "simple"

__version__ = "0.1.0"
