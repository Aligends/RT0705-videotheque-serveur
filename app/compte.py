"""Compte de l'utilisateur : inscription, connexion, déconnexion, profil."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from .api import ErreurApi, appeler_api
from .securite import connexion_requise, limiter_les_essais, suite_sure

bp = Blueprint("compte", __name__)


def _memoriser(utilisateur):
    """Garde en session de quoi afficher le menu (l'API reste seule juge des droits)."""
    session["utilisateur"] = {cle: utilisateur[cle] for cle in ("id", "nom", "role")}


def _ouvrir_session(reponse):
    session.clear()             # nouvelle session : nouveau jeton CSRF
    session["jeton"] = reponse["jeton"]
    _memoriser(reponse["utilisateur"])


@bp.route("/connexion", methods=["GET", "POST"])
@limiter_les_essais
def connexion():
    suite = suite_sure(request.values.get("suite"))
    if request.method == "GET":
        return render_template("connexion.html", suite=suite, email="")
    email = request.form.get("email", "")
    try:
        reponse = appeler_api("POST", "/auth/connexion", anonyme=True, json={
            "email": email, "mot_de_passe": request.form.get("mot_de_passe", "")})
    except ErreurApi as e:
        if e.code not in (400, 401, 403, 429):
            raise
        flash(e.message, "erreur")
        return render_template("connexion.html", suite=suite, email=email), e.code
    _ouvrir_session(reponse)
    flash(f"Bienvenue, {session['utilisateur']['nom']} !", "succes")
    return redirect(suite or url_for("catalogue.accueil"))


@bp.route("/inscription", methods=["GET", "POST"])
@limiter_les_essais
def inscription():
    saisie = {"nom": request.form.get("nom", ""), "email": request.form.get("email", "")}
    if request.method == "GET":
        return render_template("inscription.html", saisie=saisie, erreurs={})
    mot_de_passe = request.form.get("mot_de_passe", "")
    if mot_de_passe != request.form.get("confirmation", ""):
        return render_template("inscription.html", saisie=saisie, erreurs={
            "confirmation": "Les deux mots de passe ne sont pas identiques."}), 400
    try:
        reponse = appeler_api("POST", "/auth/inscription", anonyme=True,
                              json={**saisie, "mot_de_passe": mot_de_passe})
    except ErreurApi as e:
        if e.code not in (400, 403, 409):
            raise
        if e.code != 400:
            flash(e.message, "erreur")
        return render_template("inscription.html", saisie=saisie, erreurs=e.details), e.code
    if reponse["en_attente"]:
        flash("Votre compte est créé. Un administrateur doit l'activer avant votre "
              "première connexion.", "info")
        return redirect(url_for(".connexion"))
    _ouvrir_session(reponse)
    flash("Votre compte a été créé.", "succes")
    return redirect(url_for("catalogue.accueil"))


@bp.post("/deconnexion")
def deconnexion():
    if "jeton" in session:
        try:
            appeler_api("POST", "/auth/deconnexion")    # révoque le jeton côté API
        except ErreurApi:
            pass    # jeton déjà expiré ou API injoignable : la session locale est fermée quand même
    session.clear()
    flash("Vous êtes déconnecté.", "info")
    return redirect(url_for("catalogue.accueil"))


@bp.get("/compte")
@connexion_requise
def mon_compte():
    return _page_compte()


def _page_compte(erreurs=None, code=200):
    profil = appeler_api("GET", "/auth/moi")["utilisateur"]
    _memoriser(profil)
    return render_template("compte.html", profil=profil, erreurs=erreurs or {}), code


@bp.post("/compte/nom")
@connexion_requise
def changer_nom():
    try:
        appeler_api("PATCH", "/auth/moi", json={"nom": request.form.get("nom", "")})
    except ErreurApi as e:
        if e.code != 400:
            raise
        return _page_compte(e.details, 400)
    flash("Votre nom a été modifié.", "succes")
    return redirect(url_for(".mon_compte"))


@bp.post("/compte/mot-de-passe")
@connexion_requise
@limiter_les_essais
def changer_mot_de_passe():
    nouveau = request.form.get("nouveau", "")
    if nouveau != request.form.get("confirmation", ""):
        return _page_compte({"confirmation": "Les deux mots de passe ne sont pas identiques."}, 400)
    try:
        reponse = appeler_api("POST", "/auth/mot-de-passe", json={
            "ancien": request.form.get("ancien", ""), "nouveau": nouveau})
    except ErreurApi as e:
        if e.code != 400:
            raise
        return _page_compte(e.details, 400)
    # L'API a révoqué tous les anciens jetons et en fournit un nouveau.
    session["jeton"] = reponse["jeton"]
    flash("Votre mot de passe a été modifié. Vos autres sessions ont été fermées.", "succes")
    return redirect(url_for(".mon_compte"))
