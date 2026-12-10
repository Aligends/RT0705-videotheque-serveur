"""Client de l'API REST : toutes les communications se font en JSON."""
import requests
from flask import current_app, session


class ErreurApi(Exception):
    def __init__(self, code, message, details=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def premier_detail(self):
        """Message du premier champ en erreur, ou le message général."""
        return next(iter(self.details.values()), self.message)


def appeler_api(methode, chemin, params=None, json=None, anonyme=False):
    """Appelle l'API et renvoie le JSON décodé (None pour une réponse 204).

    Le jeton de l'utilisateur connecté, conservé dans la session du site,
    est transmis dans l'en-tête Authorization, sauf si ``anonyme`` est vrai.
    L'adresse de l'API vient de la configuration, jamais de la requête du
    navigateur : le site ne peut pas être détourné pour appeler un autre hôte.
    """
    entetes = {"Accept": "application/json"}
    if not anonyme and "jeton" in session:
        entetes["Authorization"] = "Bearer " + session["jeton"]
    try:
        reponse = requests.request(
            methode, current_app.config["API_URL"] + chemin,
            params=params, json=json, headers=entetes,
            timeout=(3, 10), allow_redirects=False,
        )
    except requests.RequestException as e:
        current_app.logger.error("API injoignable : %s", e)
        raise ErreurApi(503, "Le service de données est momentanément indisponible.") from e

    if reponse.status_code == 204:
        return None
    try:
        donnees = reponse.json()
    except ValueError:
        raise ErreurApi(502, "Réponse inattendue du service de données.") from None
    if not reponse.ok:
        erreur = donnees.get("erreur", {}) if isinstance(donnees, dict) else {}
        raise ErreurApi(reponse.status_code,
                        erreur.get("message", "Erreur du service de données."),
                        erreur.get("details"))
    return donnees
