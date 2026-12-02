"""Site web de la vidéothèque (tiers présentation).

Ce serveur ne touche jamais à la base : chaque page appelle l'API REST
et échange avec elle exclusivement en JSON.
"""
import logging
import os
import secrets
from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from . import admin, catalogue, compte, prets, securite, tp
from .icones import icone
from .api import ErreurApi

LONGUEUR_MIN_CLE = 32
SUPPORTS = {"physique": "Physique", "numerique": "Numérique"}
TRIS = {"titre": "Titre", "annee": "Année", "note": "Note moyenne", "date_ajout": "Date d'ajout"}
ACTIONS_JOURNAL = {
    "inscription": "Inscription", "connexion": "Connexion", "connexion_echec": "Échec de connexion",
    "deconnexion": "Déconnexion", "mot_de_passe_modifie": "Mot de passe modifié",
    "utilisateur_modifie": "Compte modifié", "utilisateur_supprime": "Compte supprimé",
    "film_cree": "Film ajouté", "film_modifie": "Film modifié", "film_supprime": "Film supprimé",
    "avis_supprime": "Avis supprimé (modération)",
    "pret_cree": "Prêt", "pret_retour": "Retour de prêt", "pret_supprime": "Prêt supprimé",
    "genre_cree": "Genre créé", "genre_supprime": "Genre supprimé",
    "export": "Export", "import": "Import",
}
MESSAGES_HTTP = {
    400: "Requête invalide.", 403: "Accès refusé.", 404: "Page introuvable.",
    405: "Cette action n'est pas possible de cette façon.",
    413: "Fichier ou formulaire trop volumineux.", 500: "Une erreur est survenue.",
}


def _verifier_configuration(app):
    """Refuse de démarrer sans clé de session solide (sauf en développement)."""
    if len(app.config["SECRET_KEY"] or "") < LONGUEUR_MIN_CLE:
        if not (app.debug or app.testing):
            raise RuntimeError(
                f"SECRET_KEY doit contenir au moins {LONGUEUR_MIN_CLE} caractères aléatoires : "
                "sans elle, n'importe qui pourrait fabriquer un cookie de session.")
        app.config["SECRET_KEY"] = secrets.token_hex(32)
        app.logger.warning("SECRET_KEY absente : clé temporaire générée (mode développement).")


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", ""),
        API_URL=os.environ.get("API_URL", "http://localhost:5001/api/v1").rstrip("/"),
        # Cookie de session : inaccessible au JavaScript, jamais envoyé depuis
        # un autre site, et en HTTPS uniquement quand COOKIES_SECURISES=1.
        SESSION_COOKIE_NAME="videotheque_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIES_SECURISES") == "1",
        MAX_CONTENT_LENGTH=1024 * 1024,
        # Essais d'authentification permis par adresse IP sur la fenêtre.
        ESSAIS_AUTH_MAX=int(os.environ.get("ESSAIS_AUTH_MAX", 20)),
        ESSAIS_AUTH_FENETRE_S=int(os.environ.get("ESSAIS_AUTH_FENETRE_S", 5 * 60)),
        FUSEAU_HORAIRE=os.environ.get("FUSEAU_HORAIRE", "Europe/Paris"),
        PAGES_TP=os.environ.get("PAGES_TP") == "1",
    )
    if config:
        app.config.update(config)
    app.logger.setLevel(logging.INFO)
    _verifier_configuration(app)

    # Derrière un proxy inverse (HTTPS), l'adresse du client et le protocole
    # sont lus dans les en-têtes X-Forwarded-* du nombre de proxys déclaré.
    if (proxys := int(os.environ.get("NB_PROXYS", 0))) > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxys, x_proto=proxys, x_host=proxys)

    app.extensions["limiteur"] = securite.Limiteur(
        app.config["ESSAIS_AUTH_MAX"], app.config["ESSAIS_AUTH_FENETRE_S"])
    app.before_request(securite.verifier_csrf)
    app.after_request(securite.entetes_de_securite)

    for module in (catalogue, prets, compte, admin):
        app.register_blueprint(module.bp)
    if app.config["PAGES_TP"]:
        app.register_blueprint(tp.bp)

    @app.get("/sante")
    def sante():
        """Contrôle de santé du conteneur : le site répond (sans appeler l'API)."""
        return {"statut": "ok"}

    fuseau = ZoneInfo(app.config["FUSEAU_HORAIRE"])

    @app.context_processor
    def contexte():
        utilisateur = session.get("utilisateur")
        return {
            "jeton_csrf": securite.jeton_csrf, "utilisateur": utilisateur,
            "est_admin": bool(utilisateur) and utilisateur.get("role") == "admin",
            "SUPPORTS": SUPPORTS, "TRIS": TRIS, "ACTIONS_JOURNAL": ACTIONS_JOURNAL,
            "pages_tp": app.config["PAGES_TP"], "icone": icone,
        }

    # --- filtres d'affichage -------------------------------------------
    def _instant(iso):
        return datetime.fromisoformat(iso).astimezone(fuseau)

    @app.template_filter("duree")
    def duree(minutes):
        if not minutes:
            return "—"
        heures, reste = divmod(minutes, 60)
        return f"{heures} h {reste:02d}" if heures else f"{reste} min"

    @app.template_filter("datefr")
    def datefr(iso):
        """'2026-11-10' ou '2026-11-10T16:35:00+00:00' -> '10/11/2026'."""
        if not iso:
            return "—"
        if "T" in iso:
            return _instant(iso).strftime("%d/%m/%Y")
        annee, mois, jour = iso.split("-")
        return f"{jour}/{mois}/{annee}"

    @app.template_filter("dateheure")
    def dateheure(iso):
        return _instant(iso).strftime("%d/%m/%Y à %H:%M") if iso else "—"

    @app.template_test("lien_sur")
    def lien_sur(url):
        """Lien externe affichable : adresse https uniquement (jamais javascript:, data:...).
        L'API le garantit déjà ; le site le vérifie aussi avant d'écrire un href."""
        return isinstance(url, str) and url.startswith("https://")

    @app.template_filter("domaine")
    def domaine(url):
        """'https://www.youtube.com/watch?v=…' -> 'youtube.com'."""
        hote = urlsplit(url).hostname or ""
        return hote.removeprefix("www.")

    @app.template_filter("note")
    def note(valeur):
        """8.5 -> '8,5' ; 9.0 -> '9'."""
        if valeur is None:
            return "—"
        return f"{valeur:.1f}".rstrip("0").rstrip(".").replace(".", ",")

    # --- erreurs -------------------------------------------------------
    @app.errorhandler(ErreurApi)
    def erreur_api(e):
        if e.code == 401:  # jeton absent, expiré ou révoqué
            session.pop("jeton", None)
            session.pop("utilisateur", None)
            flash("Votre session a expiré : reconnectez-vous.", "info")
            suite = request.full_path.rstrip("?") if request.method == "GET" else None
            return redirect(url_for("compte.connexion", suite=suite))
        return render_template("erreur.html", code=e.code, message=e.message), e.code

    @app.errorhandler(HTTPException)
    def erreur_http(e):
        # Un message passé à abort() est en français ; sinon on traduit celui du code.
        personnalise = e.description != type(e).description
        message = e.description if personnalise else MESSAGES_HTTP.get(e.code, "Erreur.")
        return render_template("erreur.html", code=e.code, message=message), e.code

    return app
