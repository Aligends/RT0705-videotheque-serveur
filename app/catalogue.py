"""Catalogue : accueil, films, avis, genres, export."""
import json
import random
from datetime import date

from flask import (Blueprint, Response, flash, redirect, render_template, request, session,
                   url_for)

from .api import ErreurApi, appeler_api
from .securite import admin_requis, connexion_requise

bp = Blueprint("catalogue", __name__)

CHAMPS_TEXTE = ("titre", "titre_original", "realisateur", "synopsis", "format",
                "emplacement", "affiche_url", "bande_annonce_url", "wikipedia_url")
FILTRES = ("q", "genre", "support", "vu", "mes_ajouts", "tri", "ordre")


def entier_du_formulaire(nom):
    brut = request.form.get(nom, "").strip()
    try:
        return int(brut) if brut else None
    except ValueError:
        return brut  # l'API signalera l'erreur de saisie


def _film_du_formulaire():
    """Construit l'objet JSON « film » à partir du formulaire HTML."""
    nouveaux = [g.strip() for g in request.form.get("nouveaux_genres", "").split(",")]
    film = {champ: request.form.get(champ, "").strip() or None for champ in CHAMPS_TEXTE}
    film.update(
        annee=entier_du_formulaire("annee"), duree_min=entier_du_formulaire("duree_min"),
        support=request.form.get("support"),
        genres=[g for g in [*request.form.getlist("genres"), *nouveaux] if g],
    )
    return film


# --- accueil ------------------------------------------------------------

def _film_numero(rang):
    """Film de rang donné (à partir de 0) dans le catalogue trié par titre, ou None."""
    films = appeler_api("GET", "/films", params={"tri": "titre", "par_page": 1,
                                                 "page": rang + 1})["films"]
    return films[0] if films else None


@bp.get("/")
def accueil():
    stats = appeler_api("GET", "/statistiques")["statistiques"]
    # Film du jour : il change chaque jour et parcourt tout le catalogue.
    du_jour = (_film_numero(date.today().toordinal() % stats["nb_films"])
               if stats["nb_films"] else None)
    recents = appeler_api("GET", "/films", params={
        "tri": "date_ajout", "ordre": "desc", "par_page": 8})["films"]
    return render_template("accueil.html", stats=stats, du_jour=du_jour, recents=recents)


# --- films --------------------------------------------------------------

@bp.get("/films")
def films():
    filtres = {cle: request.args.get(cle, "").strip() for cle in FILTRES}
    if "jeton" not in session:      # filtres personnels : réservés aux connectés
        filtres["vu"] = filtres["mes_ajouts"] = ""
    params = {cle: valeur for cle, valeur in filtres.items() if valeur}
    resultat = appeler_api("GET", "/films", params={
        **params, "page": request.args.get("page", 1), "par_page": 12})
    genres = appeler_api("GET", "/genres")["genres"]
    return render_template("films.html", films=resultat["films"],
                           pagination=resultat["pagination"], filtres=filtres,
                           genres=genres, args=params)


@bp.get("/films/hasard")
def hasard():
    """« Au hasard » : ouvre la fiche d'un film tiré au sort."""
    total = appeler_api("GET", "/films", params={"par_page": 1})["pagination"]["total"]
    film = _film_numero(random.randrange(total)) if total else None
    if film is None:
        flash("La vidéothèque est vide : ajoutez un premier film.", "info")
        return redirect(url_for(".films"))
    return redirect(url_for(".film", film_id=film["id"]))


@bp.get("/films/<int:film_id>")
def film(film_id):
    film = appeler_api("GET", f"/films/{film_id}")["film"]
    avis = appeler_api("GET", f"/films/{film_id}/avis")["avis"]
    # L'historique des prêts (noms des emprunteurs) n'est demandé que pour un membre.
    prets = (appeler_api("GET", f"/films/{film_id}/prets")["prets"]
             if "jeton" in session else [])
    return render_template("film.html", film=film, avis=avis, prets=prets)


def _formulaire_film(film, erreurs=None, code=200):
    genres = appeler_api("GET", "/genres")["genres"]
    return render_template("film_form.html", film=film, genres=genres,
                           erreurs=erreurs or {}), code


@bp.route("/films/nouveau", methods=["GET", "POST"])
@connexion_requise
def film_nouveau():
    if request.method == "GET":
        return _formulaire_film({"support": "physique", "genres": []})
    film = _film_du_formulaire()
    try:
        cree = appeler_api("POST", "/films", json=film)["film"]
    except ErreurApi as e:
        if e.code != 400:
            raise
        return _formulaire_film(film, e.details, 400)
    flash(f"« {cree['titre']} » a été ajouté à la vidéothèque.", "succes")
    return redirect(url_for(".film", film_id=cree["id"]))


@bp.route("/films/<int:film_id>/modifier", methods=["GET", "POST"])
@connexion_requise
def film_modifier(film_id):
    if request.method == "GET":
        return _formulaire_film(appeler_api("GET", f"/films/{film_id}")["film"])
    film = _film_du_formulaire()
    try:
        appeler_api("PUT", f"/films/{film_id}", json=film)
    except ErreurApi as e:
        if e.code != 400:
            raise
        return _formulaire_film({**film, "id": film_id}, e.details, 400)
    flash("Le film a été modifié.", "succes")
    return redirect(url_for(".film", film_id=film_id))


@bp.post("/films/<int:film_id>/supprimer")
@connexion_requise
def film_supprimer(film_id):
    appeler_api("DELETE", f"/films/{film_id}")
    flash("Le film a été supprimé.", "succes")
    return redirect(url_for(".films"))


# --- avis ---------------------------------------------------------------

@bp.post("/films/<int:film_id>/avis")
@connexion_requise
def avis_enregistrer(film_id):
    """« J'ai vu ce film », avec une note et un commentaire facultatifs."""
    avis = {"note": entier_du_formulaire("note"),
            "commentaire": request.form.get("commentaire", "").strip() or None}
    try:
        appeler_api("PUT", f"/films/{film_id}/avis", json=avis)
    except ErreurApi as e:
        if e.code != 400:
            raise
        flash(e.premier_detail(), "erreur")
    else:
        flash("Votre avis est enregistré.", "succes")
    return redirect(url_for(".film", film_id=film_id) + "#avis")


@bp.post("/films/<int:film_id>/avis/supprimer")
@connexion_requise
def avis_supprimer(film_id):
    try:
        appeler_api("DELETE", f"/films/{film_id}/avis")
    except ErreurApi as e:
        if e.code != 404:
            raise
    flash("Votre avis a été retiré : le film est de nouveau « à voir ».", "succes")
    return redirect(url_for(".film", film_id=film_id) + "#avis")


@bp.post("/films/<int:film_id>/avis/<int:utilisateur_id>/supprimer")
@admin_requis
def avis_moderer(film_id, utilisateur_id):
    appeler_api("DELETE", f"/films/{film_id}/avis/{utilisateur_id}")
    flash("L'avis a été supprimé.", "succes")
    return redirect(url_for(".film", film_id=film_id) + "#avis")


# --- genres -------------------------------------------------------------

@bp.get("/genres")
def genres():
    return render_template("genres.html", genres=appeler_api("GET", "/genres")["genres"])


@bp.post("/genres")
@connexion_requise
def genre_creer():
    try:
        genre = appeler_api("POST", "/genres", json={"nom": request.form.get("nom", "")})["genre"]
    except ErreurApi as e:
        if e.code not in (400, 409):
            raise
        flash(e.premier_detail(), "erreur")
    else:
        flash(f"Le genre « {genre['nom']} » a été créé.", "succes")
    return redirect(url_for(".genres"))


@bp.post("/genres/<int:genre_id>/supprimer")
@admin_requis
def genre_supprimer(genre_id):
    appeler_api("DELETE", f"/genres/{genre_id}")
    flash("Le genre a été supprimé.", "succes")
    return redirect(url_for(".genres"))


# --- export -------------------------------------------------------------

@bp.get("/export")
@connexion_requise
def export():
    """Télécharge le catalogue sous forme d'un fichier JSON."""
    donnees = appeler_api("GET", "/export")
    nom = f"videotheque-{date.today().isoformat()}.json"
    return Response(json.dumps(donnees, ensure_ascii=False, indent=2),
                    mimetype="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{nom}"'})
