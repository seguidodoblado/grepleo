"""Andamiaje de las pruebas de interfaz. La primera parte vale para cualquier proyecto GTK 4; la segunda sustituye
los accesos de Grepleo al exterior (Apify, llavero, navegador, mapas y reinicio)."""
import logging
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser

import gi

gi.require_version("Gtk", "4.0")
import keyring
import pytest
from fakes import FakeApify, MemoryKeyring
from gi.repository import GLib, Gtk

from grepleo import settings, storage
from grepleo.ui import common, map_page
from grepleo.ui import gui as gui_module

# --- Genérico ----------------------------------------------------------------


def pump(condition=lambda: False, timeout: float = 15, what: str = ""):
    """Hace girar el bucle de GTK hasta que se cumpla `condition`."""
    context = GLib.MainContext.default()
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            pytest.fail(f"Se agotó el tiempo esperando: {what}")
        if not context.iteration(False):
            time.sleep(0.01)


def settle():
    """Espera a los hilos de trabajo y despacha lo que hayan dejado para la interfaz."""
    pump(lambda: threading.active_count() == 1, what="que terminen los hilos")
    context = GLib.MainContext.default()
    for _step in range(200):
        if not context.iteration(False):
            break


def descendants(widget):
    child = widget.get_first_child()
    while child is not None:
        yield child
        yield from descendants(child)
        child = child.get_next_sibling()


def texts(widget) -> list[str]:
    return [w.get_text() for w in descendants(widget) if isinstance(w, Gtk.Label)]


def button(widget, label: str):
    """El botón visible con ese texto (propio o de una etiqueta interior)."""
    found = [
        w for w in descendants(widget)
        if isinstance(w, Gtk.Button) and w.get_visible()
        and (w.get_label() == label or label in texts(w))
    ]
    assert len(found) == 1, f"botón «{label}»: {len(found)} coincidencias"
    return found[0]


def click(widget, label: str):
    target = button(widget, label)
    assert target.get_sensitive(), f"el botón «{label}» está desactivado"
    target.emit("clicked")


def visible_windows(excluding=()):
    return [w for w in Gtk.Window.list_toplevels() if w.get_visible() and w not in excluding]


def new_window(excluding):
    """Espera a la ventana (diálogo) que aparezca además de las de `excluding`."""
    pump(lambda: visible_windows(excluding), what="que aparezca un diálogo")
    found = visible_windows(excluding)
    assert len(found) == 1
    return found[0]


@pytest.fixture(autouse=True)
def no_silent_errors(monkeypatch, caplog):
    """Una excepción en un callback o un hilo hace fallar la prueba (GTK solo la imprime). También lo que la
    aplicación atrapa y registra: la prueba que provoque un error a propósito debe vaciarlo con `expected_log`."""
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda _type, error, _trace: errors.append(repr(error)))
    monkeypatch.setattr(threading, "excepthook", lambda args: errors.append(repr(args.exc_value)))
    monkeypatch.setattr(sys, "unraisablehook", lambda args: errors.append(repr(args.exc_value)))
    yield
    assert not errors
    logged = [r.getMessage() for r in caplog.get_records("call") if r.levelno >= logging.ERROR]
    assert not logged


@pytest.fixture
def expected_log(caplog):
    def check(*messages: str):
        assert [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR] == list(messages)
        caplog.get_records("call").clear()

    return check


@pytest.fixture(autouse=True)
def isolation(monkeypatch):
    """Comprueba el aislamiento que prepara test_gui.py y corta también los accesos desde Python."""
    assert os.environ.get("GREPLEO_GUI") == "1"
    assert settings.SETTINGS_PATH.is_relative_to(os.environ["XDG_CONFIG_HOME"])
    assert storage.DB_PATH.is_relative_to(os.environ["XDG_DATA_HOME"])
    assert [name for _index, name in socket.if_nameindex()] == ["lo"], "el proceso tiene red"

    def refuse(*args, **_kwargs):
        raise AssertionError(f"las pruebas de interfaz no salen al exterior: {args}")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(webbrowser, "open", refuse)
    monkeypatch.setattr(Gtk.UriLauncher, "launch", refuse)


# --- Grepleo -----------------------------------------------------------------


@pytest.fixture(scope="session")
def app():
    application = gui_module.create_application()
    assert application.register(None)
    common.install_css()
    return application


@pytest.fixture(autouse=True)
def clean_data(isolation):
    for path in (settings.SETTINGS_PATH, storage.DB_PATH, *storage.DB_PATH.parent.glob("grepleo.db-*")):
        path.unlink(missing_ok=True)


@pytest.fixture(autouse=True)
def secrets():
    backend = MemoryKeyring()
    previous = keyring.get_keyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


@pytest.fixture(autouse=True)
def apify(monkeypatch):
    """Apify en memoria: `run_search` es lo único que llega a las fuentes. El mapa no geolocaliza nada."""
    server = FakeApify()
    monkeypatch.setattr(gui_module, "run_search", server)
    monkeypatch.setattr(map_page, "Geocoder", lambda *_args, **_kwargs: pytest.fail("el mapa geolocalizó"))
    return server


@pytest.fixture
def open_window(app):
    opened = []

    def build():
        window = gui_module.MainWindow(app, storage.Store())
        opened.append(window)
        window.present()
        settle()
        return window

    yield build
    settle()
    for window in visible_windows():
        window.destroy()
    for window in opened:
        window.destroy()
        window.store.close()
    settle()
