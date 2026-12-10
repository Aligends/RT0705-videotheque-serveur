"""Tests du site web, sans API réelle : les appels HTTP vers l'API sont
interceptés par une fausse API qui répond selon une table et note ce qu'elle reçoit."""
import re

import pytest

import app.api
from app import create_app

API_URL = "http://api.test/api/v1"
FILM = {
    "id": 1, "titre": "Alien", "titre_original": None, "annee": 1979,
    "realisateur": "Ridley Scott", "duree_min": 117, "synopsis": "Dans l'espace…",
    "support": "physique", "format": "DVD", "emplacement": None, "affiche_url": None,
    "bande_annonce_url": None, "wikipedia_url": None,
    "ajoute_par": 2, "ajoute_par_nom": "Alice", "date_ajout": "2026-11-10T16:40:12+00:00",
    "genres": ["Science-fiction"], "disponible": True, "note_moyenne": 8.5, "nb_notes": 2,
    "mon_avis": None, "modifiable": False,
}
STATISTIQUES = {
    "nb_films": 1, "nb_physiques": 1, "nb_numeriques": 0, "duree_totale_min": 117,
    "note_moyenne": 8.5, "nb_notes": 2, "nb_prets_en_cours": 0,
    "films_par_genre": [{"genre": "Science-fiction", "nb_films": 1}],
    "films_par_decennie": [{"decennie": 1970, "nb_films": 1}],
    "mieux_notes": [{"id": 1, "titre": "Alien", "note_moyenne": 8.5, "nb_notes": 2}],
}
PAGINATION = {"page": 1, "par_page": 12, "total": 1, "pages": 1}


class FausseReponse:
    def __init__(self, code, corps):
        self.status_code = code
        self.ok = code < 400
        self._corps = corps

    def json(self):
        if self._corps is None:
            raise ValueError("pas de JSON")
        return self._corps


class FausseApi:
    """Remplace requests.request : table (méthode, chemin) -> (code, corps JSON)."""

    def __init__(self):
        self.appels = []
        self.reponses = {
            ("GET", "/statistiques"): (200, {"statistiques": STATISTIQUES}),
            ("GET", "/films"): (200, {"films": [FILM], "pagination": PAGINATION}),
            ("GET", "/films/1"): (200, {"film": FILM}),
            ("GET", "/films/1/avis"): (200, {"avis": []}),
            ("GET", "/films/1/prets"): (200, {"prets": []}),
            ("GET", "/genres"): (200, {"genres": [{"id": 1, "nom": "Science-fiction", "nb_films": 1}]}),
        }

    def repondre(self, methode, chemin, code=200, corps=None):
        self.reponses[(methode, chemin)] = (code, corps)

    def __call__(self, methode, url, params=None, json=None, headers=None, **_):
        assert url.startswith(API_URL), url       # le site n'appelle jamais un autre hôte
        chemin = url[len(API_URL):]
        self.appels.append({"methode": methode, "chemin": chemin, "params": params,
                            "json": json, "entetes": headers or {}})
        code, corps = self.reponses.get(
            (methode, chemin), (404, {"erreur": {"code": 404, "message": "Ressource introuvable."}}))
        return FausseReponse(code, corps)

    def appels_vers(self, methode, chemin):
        return [a for a in self.appels if (a["methode"], a["chemin"]) == (methode, chemin)]


@pytest.fixture
def api(monkeypatch):
    fausse = FausseApi()
    monkeypatch.setattr(app.api.requests, "request", fausse)
    return fausse


def nouveau_site(**config):
    return create_app({"TESTING": True, "SECRET_KEY": "s" * 32, "API_URL": API_URL, **config})


@pytest.fixture
def client(api):
    return nouveau_site().test_client()


def jeton_csrf(client):
    """Lit le jeton CSRF dans le formulaire de connexion."""
    page = client.get("/connexion").get_data(as_text=True)
    return re.search(r'name="csrf" value="([^"]+)"', page).group(1)


def envoyer(client, url, donnees=None, **kwargs):
    """Envoie un formulaire avec le jeton CSRF de la session."""
    return client.post(url, data={"csrf": jeton_csrf(client), **(donnees or {})}, **kwargs)


def connecter(client, api, role="membre", identifiant=2):
    api.repondre("POST", "/auth/connexion", 200, {
        "jeton": f"jeton-{role}", "expire_dans_s": 14400,
        "utilisateur": {"id": identifiant, "nom": "Alice", "role": role}})
    reponse = envoyer(client, "/connexion",
                      {"email": "alice@exemple.fr", "mot_de_passe": "phrase-de-passe"})
    assert reponse.status_code == 302, reponse.get_data(as_text=True)
    return reponse
