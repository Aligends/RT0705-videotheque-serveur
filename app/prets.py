"""Prêts des films physiques (pages réservées aux utilisateurs connectés)."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from .api import ErreurApi, appeler_api
from .securite import admin_requis, connexion_requise, suite_sure

bp = Blueprint("prets", __name__)

CHAMPS = ("emprunteur", "date_pret", "date_retour_prevue", "commentaire")


@bp.get("/prets")
@connexion_requise
def liste():
    en_cours = request.args.get("tous") != "1"
    params = {"page": request.args.get("page", 1), "par_page": 50}
    if en_cours:
        params["en_cours"] = "true"
    resultat = appeler_api("GET", "/prets", params=params)
    return render_template("prets.html", prets=resultat["prets"],
                           pagination=resultat["pagination"], en_cours=en_cours)


@bp.route("/films/<int:film_id>/preter", methods=["GET", "POST"])
@connexion_requise
def preter(film_id):
    film = appeler_api("GET", f"/films/{film_id}")["film"]
    if request.method == "GET":
        return render_template("pret_form.html", film=film, pret={}, erreurs={})
    pret = {champ: request.form.get(champ, "").strip() or None for champ in CHAMPS}
    try:
        appeler_api("POST", f"/films/{film_id}/prets", json=pret)
    except ErreurApi as e:
        if e.code not in (400, 409):
            raise
        if e.code == 409:
            flash(e.message, "erreur")
        return render_template("pret_form.html", film=film, pret=pret,
                               erreurs=e.details), e.code
    flash(f"« {film['titre']} » est prêté à {pret['emprunteur']}.", "succes")
    return redirect(url_for("catalogue.film", film_id=film_id))


@bp.post("/prets/<int:pret_id>/retour")
@connexion_requise
def retour(pret_id):
    try:
        pret = appeler_api("POST", f"/prets/{pret_id}/retour", json={})["pret"]
    except ErreurApi as e:
        if e.code != 409:
            raise
        flash(e.message, "erreur")
    else:
        flash(f"Retour de « {pret['film_titre']} » enregistré.", "succes")
    return redirect(suite_sure(request.form.get("suite")) or url_for(".liste"))


@bp.post("/prets/<int:pret_id>/supprimer")
@admin_requis
def supprimer(pret_id):
    appeler_api("DELETE", f"/prets/{pret_id}")
    flash("Le prêt a été retiré de l'historique.", "succes")
    return redirect(suite_sure(request.form.get("suite")) or url_for(".liste", tous=1))
