"""Fonctions de sécurité prises isolément."""
import pytest

from app import create_app, securite
from app.securite import Limiteur, suite_sure


def test_demarrage_refuse_sans_cle_solide(monkeypatch):
    monkeypatch.delenv("FLASK_DEBUG", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    for cle in ("", "trop-courte"):
        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            create_app({"SECRET_KEY": cle})
    # en test ou en développement seulement, une clé jetable est générée
    assert len(create_app({"SECRET_KEY": "", "TESTING": True}).config["SECRET_KEY"]) >= 32


@pytest.mark.parametrize("cible", ["/", "/films", "/films?q=a&page=2", "/films/3#avis"])
def test_suite_interne(cible):
    assert suite_sure(cible) == cible


@pytest.mark.parametrize("cible", [
    None, "", "films", "https://exemple.org", "http://exemple.org/films", "//exemple.org",
    "///exemple.org", "/\\exemple.org", "\\/exemple.org", "/\texemple.org", "/a\r\nb",
    "javascript:alert(1)", "/" + "a" * 500,
])
def test_suite_externe_refusee(cible):
    assert suite_sure(cible) is None


def test_limiteur(monkeypatch):
    horloge = [1000.0]
    monkeypatch.setattr(securite.time, "monotonic", lambda: horloge[0])
    limiteur = Limiteur(maximum=3, fenetre_s=60)
    assert [limiteur.attente("a") for _ in range(3)] == [0, 0, 0]
    assert limiteur.attente("a") == 61          # il faut attendre que le premier essai sorte de la fenêtre
    assert limiteur.attente("b") == 0           # chaque clé a son propre compteur
    horloge[0] += 30
    assert limiteur.attente("a") == 31
    horloge[0] += 31                            # fenêtre glissante : les 3 premiers essais sont oubliés
    assert [limiteur.attente("a") for _ in range(4)] == [0, 0, 0, 61]


def test_limiteur_memoire_bornee(monkeypatch):
    monkeypatch.setattr(Limiteur, "CLES_MAX", 100)
    limiteur = Limiteur(maximum=3, fenetre_s=60)
    for numero in range(1000):
        limiteur.attente(f"adresse-{numero}")
    assert len(limiteur._essais) <= 100
