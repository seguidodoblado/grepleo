"""Dobles de los servicios externos."""
from keyring.backend import KeyringBackend

from grepleo.models import Job
from grepleo.sources import SOURCES, SourceResult


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self):
        super().__init__()
        self.values = {}

    def get_password(self, service, username):
        return self.values.get((service, username))

    def set_password(self, service, username, password):
        self.values[service, username] = password

    def delete_password(self, service, username):
        del self.values[service, username]


def job(number: int, title: str, **extra) -> Job:
    values = {"company": f"Empresa {number}", "location": "Madrid", "description": f"Texto de {title}",
              "url": f"https://oferta-{number}.invalid/", **extra}
    return Job(key=f"infojobs:{number}", source="infojobs", title=title, **values)


class FakeApify:
    """Sustituye a `run_search`: devuelve las ofertas preparadas y anota qué se le pidió (nada sale a Apify)."""

    def __init__(self):
        self.jobs = [job(1, "Product owner"), job(2, "Analista funcional")]
        self.error = ""
        self.calls = []

    def __call__(self, token, query, runs, runner=None, progress=None):
        self.calls.append((token, query.keywords, [run.source.id for run in runs]))
        result = SourceResult(SOURCES["infojobs"])
        if self.error:
            result.error = self.error
        else:
            result.jobs = list(self.jobs)
        return [result]
