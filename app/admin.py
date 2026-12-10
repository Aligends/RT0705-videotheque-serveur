"""Administration : comptes, journal d'audit, import du catalogue.

Ces pages sont masquées aux autres utilisateurs, mais c'est l'API qui refuse
réellement (403) toute opération d'administration à un simple membre.
"""
import json

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .api import ErreurApi, appeler_api
from .securite import admin_requis

bp = Blueprint("admin", __name__, url_prefix="/admin")

CHANGEMENTS = {
    "activer": {"actif": True}, "desactiver": {"actif": False},
    "promouvoir": {"role": "admin"}, "retrograder": {"role": "membre"},
}
TAILLE_MAX_IMPORT = 512 * 1024


@bp.get("/utilisateurs")
@admin_requis
def utilisateurs():
    resultat = appeler_api("GET", "/utilisateurs", params={
        "page": request.args.get("page", 1), "par_page": 50})
    return render_template("admin_utilisateurs.html", comptes=resultat["utilisateurs"],
                           pagination=resultat["pagination"])


@bp.post("/utilisateurs/<int:utilisateur_id>")
@admin_requis
def utilisateur_modifier(utilisateur_id):
    changement = CHANGEMENTS.get(request.form.get("action"))
    if changement is None:
        abort(400)
    try:
        compte = appeler_api("PATCH", f"/utilisateurs/{utilisateur_id}",
                             json=changement)["utilisateur"]
    except ErreurApi as e:
        if e.code not in (400, 404, 409):
            raise
        flash(e.message, "erreur")
    else:
        flash(f"Le compte de {compte['nom']} a été mis à jour.", "succes")
    return redirect(url_for(".utilisateurs"))


@bp.post("/utilisateurs/<int:utilisateur_id>/supprimer")
@admin_requis
def utilisateur_supprimer(utilisateur_id):
    try:
        appeler_api("DELETE", f"/utilisateurs/{utilisateur_id}")
    except ErreurApi as e:
        if e.code not in (404, 409):
            raise
        flash(e.message, "erreur")
    else:
        flash("Le compte a été supprimé.", "succes")
    return redirect(url_for(".utilisateurs"))


@bp.get("/journal")
@admin_requis
def journal():
    action = request.args.get("action", "").strip()
    params = {"page": request.args.get("page", 1), "par_page": 50}
    if action:
        params["action"] = action
    resultat = appeler_api("GET", "/journal", params=params)
    return render_template("admin_journal.html", entrees=resultat["journal"],
                           actions=resultat["actions"], pagination=resultat["pagination"],
                           action=action)


def _lire_fichier_importe():
    """Renvoie (liste des films, None) ou (None, message d'erreur)."""
    fichier = request.files.get("fichier")
    if fichier is None or not fichier.filename:
        return None, "Choisissez un fichier à importer."
    contenu = fichier.read(TAILLE_MAX_IMPORT + 1)       # lu en mémoire, jamais écrit sur disque
    if len(contenu) > TAILLE_MAX_IMPORT:
        return None, "Fichier trop volumineux (512 Ko au plus)."
    try:
        donnees = json.loads(contenu.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        return None, "Ce fichier n'est pas un fichier JSON valide."
    if not isinstance(donnees, dict) or not isinstance(donnees.get("films"), list):
        return None, "Le fichier doit contenir un objet avec une liste « films »."
    return donnees["films"], None


@bp.route("/import", methods=["GET", "POST"])
@admin_requis
def importer():
    resultat, erreurs = None, {}
    if request.method == "POST":
        films, message = _lire_fichier_importe()
        if message:
            erreurs = {"fichier": message}
        else:
            try:
                resultat = appeler_api("POST", "/import", json={"films": films})
            except ErreurApi as e:
                if e.code not in (400, 413):
                    raise
                erreurs = e.details or {"fichier": e.message}
    return render_template("admin_import.html", resultat=resultat,
                           erreurs=erreurs), 400 if erreurs else 200
