"""Protections du site : CSRF, en-têtes HTTP, limitation des essais, redirections."""
import secrets
import threading
import time
from collections import deque
from functools import wraps
from urllib.parse import urlsplit

from flask import (abort, current_app, flash, redirect, render_template, request,
                   session, url_for)

# Politique de sécurité du contenu : scripts, styles et formulaires viennent
# du site lui-même uniquement (aucun script en ligne) ; les images peuvent
# aussi venir d'une adresse https (affiches) ; la page ne peut pas être
# affichée dans un cadre d'un autre site.
CSP = "; ".join([
    "default-src 'self'",
    "img-src 'self' https:",
    "script-src 'self'",
    "style-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])
METHODES_PROTEGEES = ("POST", "PUT", "PATCH", "DELETE")


# --- CSRF ---------------------------------------------------------------

def jeton_csrf():
    """Jeton aléatoire lié à la session, placé dans chaque formulaire."""
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def verifier_csrf():
    """Refuse tout envoi de formulaire qui ne porte pas le jeton de la session."""
    if request.method in METHODES_PROTEGEES:
        attendu = session.get("csrf")
        recu = request.form.get("csrf", "")
        if not attendu or not secrets.compare_digest(attendu, recu):
            abort(400, "Formulaire expiré ou invalide : rechargez la page et réessayez.")


# --- en-têtes -----------------------------------------------------------

def entetes_de_securite(reponse):
    reponse.headers.setdefault("Content-Security-Policy", CSP)
    reponse.headers.setdefault("X-Content-Type-Options", "nosniff")
    reponse.headers.setdefault("X-Frame-Options", "DENY")
    reponse.headers.setdefault("Referrer-Policy", "same-origin")
    reponse.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    reponse.headers.setdefault("Permissions-Policy", "camera=(), geolocation=(), microphone=()")
    if request.endpoint != "static":
        # Les pages peuvent contenir des données personnelles : pas de copie en cache.
        reponse.headers.setdefault("Cache-Control", "no-store")
    return reponse


# --- redirections -------------------------------------------------------

def suite_sure(cible):
    """Renvoie ``cible`` si c'est un chemin interne au site, None sinon.

    Empêche qu'un lien du type /connexion?suite=https://site-pirate envoie
    l'utilisateur ailleurs après sa connexion. Les formes « //hôte » et
    « /\\hôte », que les navigateurs lisent comme une adresse externe, sont
    refusées elles aussi.
    """
    if not cible or len(cible) > 500 or not cible.startswith("/"):
        return None
    if cible.startswith("//") or "\\" in cible or any(ord(c) < 32 for c in cible):
        return None
    morceaux = urlsplit(cible)
    if morceaux.scheme or morceaux.netloc:
        return None
    return cible


# --- limitation des essais ----------------------------------------------

class Limiteur:
    """Limite le nombre d'essais par clé (adresse IP) sur une fenêtre glissante.

    Les compteurs sont en mémoire : le site tourne dans un seul processus
    (plusieurs fils d'exécution), ils sont donc communs à toutes les requêtes.
    """

    CLES_MAX = 10_000       # borne la mémoire utilisée

    def __init__(self, maximum, fenetre_s):
        self.maximum = maximum
        self.fenetre_s = fenetre_s
        self._essais = {}
        self._verrou = threading.Lock()

    def attente(self, cle):
        """Enregistre un essai. Renvoie 0 s'il est permis, sinon le délai d'attente (s)."""
        maintenant = time.monotonic()
        limite = maintenant - self.fenetre_s
        with self._verrou:
            if len(self._essais) >= self.CLES_MAX:
                self._essais = {c: f for c, f in self._essais.items() if f and f[-1] > limite}
                if len(self._essais) >= self.CLES_MAX:
                    self._essais.clear()
            file = self._essais.setdefault(cle, deque())
            while file and file[0] <= limite:
                file.popleft()
            if len(file) >= self.maximum:
                return int(file[0] - limite) + 1
            file.append(maintenant)
            return 0


def limiter_les_essais(vue):
    """Limite les envois de formulaire (POST) d'une même adresse IP sur cette page."""

    @wraps(vue)
    def enveloppe(*args, **kwargs):
        if request.method == "POST":
            attente = current_app.extensions["limiteur"].attente(request.remote_addr or "?")
            if attente:
                minutes = -(-attente // 60)
                reponse = current_app.make_response((render_template(
                    "erreur.html", code=429,
                    message=f"Trop de tentatives depuis votre adresse. "
                            f"Réessayez dans {minutes} min."), 429))
                reponse.headers["Retry-After"] = str(attente)
                return reponse
        return vue(*args, **kwargs)

    return enveloppe


# --- contrôle d'accès aux pages -----------------------------------------
# Ces contrôles ne servent qu'au confort (rediriger vers la connexion, masquer
# une page) : c'est l'API qui vérifie réellement les droits à chaque appel.

def connexion_requise(vue):
    @wraps(vue)
    def enveloppe(*args, **kwargs):
        if "jeton" not in session:
            flash("Connectez-vous pour accéder à cette page.", "info")
            suite = request.full_path.rstrip("?") if request.method == "GET" else None
            return redirect(url_for("compte.connexion", suite=suite))
        return vue(*args, **kwargs)

    return enveloppe


def admin_requis(vue):
    @wraps(vue)
    @connexion_requise
    def enveloppe(*args, **kwargs):
        if session.get("utilisateur", {}).get("role") != "admin":
            abort(403, "Cette page est réservée aux administrateurs.")
        return vue(*args, **kwargs)

    return enveloppe
