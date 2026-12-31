"""Flujos principales sobre la ventana real. No se ejecutan sueltos: los lanza tests/test_gui.py."""
import subprocess

from conftest import click, descendants, new_window, pump, settle, texts, visible_windows
from gi.repository import Gio, GLib, Gtk

from grepleo import secrets as token_store
from grepleo import settings
from grepleo.models import JobState
from grepleo.profiles import Profile
from grepleo.storage import Store


def answer(action, label: str | None = None) -> str:
    """Ejecuta `action`, espera su diálogo, pulsa `label` (sin él, su único botón) y devuelve su texto."""
    before = visible_windows()
    action()
    dialog = new_window(before)
    shown = "\n".join(texts(dialog))
    if label:
        click(dialog, label)
    else:   # el botón de cierre lo pone GTK, en el idioma del sistema
        [close] = [w for w in descendants(dialog) if isinstance(w, Gtk.Button) and w.get_label()]
        close.emit("clicked")
    pump(lambda: not dialog.get_visible(), what="que se cierre el diálogo")
    settle()
    return shown


def stored(search_name: str = "·última·"):
    reader = Store()
    try:
        saved = next(item for item in reader.list_searches() if item.name == search_name)
        return reader.jobs_for_search(saved.id)
    finally:
        reader.close()


def search(window, token: str | None = "token-de-prueba", keywords: str = "product owner") -> None:
    """Rellena la búsqueda con solo InfoJobs y pocas ofertas (así no pide confirmar el coste) y la lanza."""
    if token:
        token_store.set_token(token)
    for source_id, check in window.source_checks.items():
        check.set_active(source_id == "infojobs")
    window.limit.set_value(5)
    window.keywords.set_text(keywords)
    click(window, "Buscar")
    settle()


# --- Arranque, Ajustes y «Acerca de» -----------------------------------------


def test_starts_asking_for_a_profile(open_window):
    window = open_window()
    assert window.get_title() == "Grepleo"
    assert window.status.get_text().startswith("Crea un perfil")
    assert window.jobs == []


def test_activation_creates_and_reuses_the_window(app):
    app.activate()
    settle()
    [window] = app.get_windows()
    app.activate()
    assert app.get_windows() == [window]
    window.store.close()
    window.destroy()
    settle()


def test_about_dialog(open_window):
    window = open_window()
    before = visible_windows()
    window._open_about()
    about = new_window(before)
    assert isinstance(about, Gtk.AboutDialog)
    assert about.get_program_name() == "Grepleo"
    assert about.get_license_type() == Gtk.License.CUSTOM   # PolyForm Noncommercial: no es una de GTK
    about.close()
    settle()


def test_menu_opens_preferences(open_window):
    window = open_window()
    menu = next(w for w in descendants(window.get_titlebar()) if isinstance(w, Gtk.MenuButton)
                and w.get_tooltip_text() == "Menú principal")
    menu.popup()
    settle()
    before = visible_windows()
    click(menu.get_popover(), "Preferencias")
    preferences = new_window(before)
    assert preferences.get_title() == "Preferencias"
    assert not window.get_sensitive()   # la principal queda bloqueada mientras Preferencias está abierta
    preferences.close()
    settle()
    assert window.get_sensitive()


def test_preferences_save_token_and_budget_without_restart(open_window, secrets):
    window = open_window()
    before = visible_windows()
    window._open_preferences()
    preferences = new_window(before)
    assert "Todavía no hay ningún token guardado." in texts(preferences)
    preferences._token.set_text("secreto-de-prueba")
    preferences._budget.set_value(3.5)
    click(preferences, "Guardar")
    settle()
    assert secrets.values == {("grepleo", "apify_token"): "secreto-de-prueba"}
    assert settings.budget_usd() == 3.5
    assert not preferences.get_visible()   # sin cambio de idioma ni tema, no hay reinicio: se cierra
    assert window.get_sensitive()


def test_preferences_forget_token(open_window, secrets):
    token_store.set_token("viejo")
    window = open_window()
    before = visible_windows()
    window._open_preferences()
    preferences = new_window(before)
    assert "Hay un token guardado en el llavero." in texts(preferences)
    click(preferences, "Olvidar el token")
    assert secrets.values == {}
    assert "Token borrado del llavero." in texts(preferences)
    preferences.close()
    settle()


def test_changing_language_and_theme_restarts(open_window, app, monkeypatch):
    launched, quits = [], []
    monkeypatch.setattr(subprocess, "Popen", lambda command, **_kwargs: launched.append(command))
    monkeypatch.setattr(app, "quit", lambda: quits.append(True))
    window = open_window()
    before = visible_windows()
    window._open_preferences()
    preferences = new_window(before)
    preferences._language.set_selected(2)   # English
    preferences._theme.set_selected(2)      # Oscuro
    click(preferences, "Guardar")
    settle()
    assert settings.language() == "en"
    assert settings.dark_mode() is True
    assert launched == [["/proc/self/exe", "-m", "grepleo"]] and quits == [True]
    preferences.close()
    settle()


def test_invalid_assistant_command_is_not_saved(open_window):
    window = open_window()
    before = visible_windows()
    window._open_preferences()
    preferences = new_window(before)
    preferences._assistant.set_text("claude 'sin cerrar")
    click(preferences, "Guardar")
    assert preferences.get_visible()
    assert any(text.startswith("Comando no válido") for text in texts(preferences))
    assert settings.assistant_command() != "claude 'sin cerrar"
    preferences.close()
    settle()


# --- Búsqueda -----------------------------------------------------------------


def test_search_without_token_asks_for_it(open_window, apify):
    window = open_window()
    window.keywords.set_text("product owner")
    shown = answer(lambda: click(window, "Buscar"))
    assert "Falta el token de Apify." in shown
    assert apify.calls == []


def test_search_lists_and_stores_the_offers(open_window, apify):
    window = open_window()
    search(window)
    assert apify.calls == [("token-de-prueba", "product owner", ["infojobs"])]
    assert sorted(job.title for job in window.jobs) == ["Analista funcional", "Product owner"]
    assert not window.searching and window.search_button.get_sensitive()
    assert sorted(job.title for job in stored()) == ["Analista funcional", "Product owner"]


def test_search_error_is_shown_and_nothing_is_stored(open_window, apify):
    apify.error = "No se pudo conectar con Apify"
    window = open_window()
    shown = answer(lambda: search(window))
    assert "Alguna fuente ha fallado." in shown and "No se pudo conectar con Apify" in shown
    assert window.jobs == []
    assert window.status.get_text() == "La búsqueda no ha devuelto ofertas."
    assert not window.searching and window.search_button.get_sensitive()


def test_marking_an_offer_as_favorite_is_saved(open_window):
    window = open_window()
    search(window)
    pump(lambda: window.selection.get_n_items() == 2, what="la lista")
    window.selection.set_selected(0)
    settle()
    click(window, "Favorita")
    settle()
    states = {job.title: job.state for job in stored()}
    assert list(states.values()).count(JobState.FAVORITE) == 1


def test_applying_to_an_offer_hides_it_from_candidates(open_window):
    window = open_window()
    search(window)
    pump(lambda: window.selection.get_n_items() == 2, what="la lista")
    window.selection.set_selected(0)
    settle()
    click(window, "Postulada")
    settle()
    assert window.selection.get_n_items() == 1
    states = {job.title: job.state for job in stored()}
    assert list(states.values()).count(JobState.APPLIED) == 1


def test_export_csv_writes_the_visible_offers(open_window, monkeypatch, tmp_path):
    target = tmp_path / "ofertas.csv"
    monkeypatch.setattr(Gtk.FileDialog, "save",
                        lambda self, _parent, _cancellable, callback: callback(self, None))
    monkeypatch.setattr(Gtk.FileDialog, "save_finish", lambda self, _result: Gio.File.new_for_path(str(target)))
    window = open_window()
    search(window)
    window._export("csv")
    settle()
    content = target.read_text(encoding="utf-8")
    assert "Product owner" in content and "Analista funcional" in content


def test_cancelling_the_export_writes_nothing(open_window, monkeypatch, tmp_path):
    def cancel(_self, _result):
        raise GLib.Error("cancelado")

    monkeypatch.setattr(Gtk.FileDialog, "save",
                        lambda self, _parent, _cancellable, callback: callback(self, None))
    monkeypatch.setattr(Gtk.FileDialog, "save_finish", cancel)
    window = open_window()
    search(window)
    window._export("csv")
    settle()
    assert list(tmp_path.iterdir()) == []


# --- Perfiles -----------------------------------------------------------------


def test_deleting_a_profile_asks_first(open_window):
    writer = Store()
    writer.save_profile(Profile("Ana"))
    writer.close()
    window = open_window()
    assert [profile.name for _identifier, profile in window.profiles] == ["Ana"]
    window.profile_drop.set_selected(1)
    answer(lambda: window._delete_profile(None), "Cancelar")
    assert len(window.profiles) == 1
    shown = answer(lambda: window._delete_profile(None), "Borrar")
    assert shown
    assert window.profiles == []
