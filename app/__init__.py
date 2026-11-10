"""Site web de la vidéothèque (tiers présentation).

Ce serveur ne touche jamais à la base : chaque page appelle l'API REST
et échange avec elle exclusivement en JSON.
"""
import os
import secrets
from functools import wraps

from flask import (Flask, abort, flash, redirect, render_template, request,
                   session, url_for)

from .api import ErreurApi, appeler_api

SUPPORTS = {"physique": "Physique", "numerique": "Numérique"}
TRIS = {"titre": "Titre", "annee": "Année", "note": "Note", "date_ajout": "Date d'ajout"}


def connexion_requise(vue):
    @wraps(vue)
    def enveloppe(*args, **kwargs):
        if "jeton" not in session:
            flash("Connectez-vous pour effectuer cette action.", "info")
            return redirect(url_for("connexion", suite=request.full_path.rstrip("?")))
        return vue(*args, **kwargs)
    return enveloppe


def _entier(nom):
    brut = request.form.get(nom, "").strip()
    try:
        return int(brut) if brut else None
    except ValueError:
        return brut  # l'API signalera l'erreur de saisie


def _film_du_formulaire():
    """Construit l'objet JSON « film » à partir du formulaire HTML."""
    nouveaux = [g.strip() for g in request.form.get("nouveaux_genres", "").split(",")]
    film = {champ: request.form.get(champ, "").strip() or None
            for champ in ("titre", "titre_original", "realisateur", "synopsis",
                          "format", "emplacement", "affiche_url")}
    film.update(
        annee=_entier("annee"), duree_min=_entier("duree_min"), note=_entier("note"),
        support=request.form.get("support"), vu="vu" in request.form,
        genres=[g for g in [*request.form.getlist("genres"), *nouveaux] if g],
    )
    return film


def _suite_sure(cible):
    """N'accepte qu'une redirection interne au site."""
    return cible if cible and cible.startswith("/") and not cible.startswith("//") else None


def create_app():
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "cle-de-developpement-a-changer"),
        API_URL=os.environ.get("API_URL", "http://localhost:5001/api/v1").rstrip("/"),
        SESSION_COOKIE_SAMESITE="Lax",
    )

    # --- protection CSRF des formulaires -------------------------------
    def jeton_csrf():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        return session["csrf"]

    @app.before_request
    def verifier_csrf():
        if request.method == "POST":
            attendu = session.get("csrf")
            if not attendu or not secrets.compare_digest(attendu, request.form.get("csrf", "")):
                abort(400, "Formulaire expiré, veuillez réessayer.")

    @app.context_processor
    def contexte():
        return {"jeton_csrf": jeton_csrf, "utilisateur": session.get("utilisateur"),
                "SUPPORTS": SUPPORTS, "TRIS": TRIS}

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
        annee, mois, jour = iso[:10].split("-")
        return f"{jour}/{mois}/{annee}"

    # --- erreurs -------------------------------------------------------
    @app.errorhandler(ErreurApi)
    def erreur_api(e):
        if e.code == 401:  # jeton absent ou expiré
            session.pop("jeton", None)
            session.pop("utilisateur", None)
            flash("Votre session a expiré, reconnectez-vous.", "info")
            return redirect(url_for("connexion"))
        return render_template("erreur.html", code=e.code, message=e.message), e.code

    @app.errorhandler(400)
    @app.errorhandler(404)
    def erreur_http(e):
        message = "Page introuvable." if e.code == 404 else e.description
        return render_template("erreur.html", code=e.code, message=message), e.code

    # --- accueil -------------------------------------------------------
    @app.get("/")
    def accueil():
        stats = appeler_api("GET", "/statistiques")["statistiques"]
        recents = appeler_api("GET", "/films",
                              params={"tri": "date_ajout", "ordre": "desc", "par_page": 4})["films"]
        return render_template("accueil.html", stats=stats, recents=recents)

    # --- films ---------------------------------------------------------
    @app.get("/films")
    def films():
        filtres = {cle: request.args.get(cle, "").strip()
                   for cle in ("q", "genre", "support", "vu", "tri", "ordre")}
        params = {cle: valeur for cle, valeur in filtres.items() if valeur}
        params.update(page=request.args.get("page", 1), par_page=12)
        resultat = appeler_api("GET", "/films", params=params)
        genres = appeler_api("GET", "/genres")["genres"]
        return render_template("films.html", films=resultat["films"],
                               pagination=resultat["pagination"], filtres=filtres, genres=genres,
                               args={c: v for c, v in filtres.items() if v})

    @app.get("/films/<int:film_id>")
    def film(film_id):
        film = appeler_api("GET", f"/films/{film_id}")["film"]
        prets = appeler_api("GET", f"/films/{film_id}/prets")["prets"]
        return render_template("film.html", film=film, prets=prets)

    def _formulaire_film(film, erreurs=None, code=200):
        genres = appeler_api("GET", "/genres")["genres"]
        return render_template("film_form.html", film=film, genres=genres,
                               erreurs=erreurs or {}), code

    @app.route("/films/nouveau", methods=["GET", "POST"])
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
        return redirect(url_for("film", film_id=cree["id"]))

    @app.route("/films/<int:film_id>/modifier", methods=["GET", "POST"])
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
        return redirect(url_for("film", film_id=film_id))

    @app.post("/films/<int:film_id>/vu")
    @connexion_requise
    def film_vu(film_id):
        appeler_api("PATCH", f"/films/{film_id}", json={"vu": request.form.get("vu") == "1"})
        return redirect(url_for("film", film_id=film_id))

    @app.post("/films/<int:film_id>/supprimer")
    @connexion_requise
    def film_supprimer(film_id):
        appeler_api("DELETE", f"/films/{film_id}")
        flash("Le film a été supprimé.", "succes")
        return redirect(url_for("films"))

    # --- prêts ---------------------------------------------------------
    @app.get("/prets")
    def prets():
        en_cours = request.args.get("tous") != "1"
        liste = appeler_api("GET", "/prets", params={"en_cours": "true"} if en_cours else None)
        return render_template("prets.html", prets=liste["prets"], en_cours=en_cours)

    @app.route("/films/<int:film_id>/preter", methods=["GET", "POST"])
    @connexion_requise
    def film_preter(film_id):
        film = appeler_api("GET", f"/films/{film_id}")["film"]
        if request.method == "GET":
            return render_template("pret_form.html", film=film, pret={}, erreurs={})
        pret = {champ: request.form.get(champ, "").strip() or None
                for champ in ("emprunteur", "date_pret", "date_retour_prevue", "commentaire")}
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
        return redirect(url_for("film", film_id=film_id))

    @app.post("/prets/<int:pret_id>/retour")
    @connexion_requise
    def pret_retour(pret_id):
        pret = appeler_api("POST", f"/prets/{pret_id}/retour", json={})["pret"]
        flash(f"Retour de « {pret['film_titre']} » enregistré.", "succes")
        return redirect(_suite_sure(request.form.get("suite")) or url_for("prets"))

    # --- genres --------------------------------------------------------
    @app.route("/genres", methods=["GET", "POST"])
    def genres():
        if request.method == "POST":
            if "jeton" not in session:
                return redirect(url_for("connexion", suite=url_for("genres")))
            try:
                if "supprimer" in request.form:
                    appeler_api("DELETE", f"/genres/{int(request.form['supprimer'])}")
                    flash("Le genre a été supprimé.", "succes")
                else:
                    genre = appeler_api("POST", "/genres",
                                        json={"nom": request.form.get("nom", "")})["genre"]
                    flash(f"Le genre « {genre['nom']} » a été créé.", "succes")
            except ErreurApi as e:
                if e.code not in (400, 404, 409):
                    raise
                flash(e.details.get("nom", e.message) if e.code == 400 else e.message, "erreur")
            return redirect(url_for("genres"))
        return render_template("genres.html", genres=appeler_api("GET", "/genres")["genres"])

    # --- compte --------------------------------------------------------
    def _ouvrir_session(reponse):
        session["jeton"] = reponse["jeton"]
        session["utilisateur"] = reponse["utilisateur"]["nom"]

    @app.route("/connexion", methods=["GET", "POST"])
    def connexion():
        suite = _suite_sure(request.values.get("suite"))
        if request.method == "POST":
            try:
                _ouvrir_session(appeler_api("POST", "/auth/connexion", json={
                    "email": request.form.get("email", ""),
                    "mot_de_passe": request.form.get("mot_de_passe", "")}))
            except ErreurApi as e:
                if e.code not in (400, 401):
                    raise
                flash(e.message, "erreur")
                return render_template("connexion.html", suite=suite,
                                       email=request.form.get("email", "")), 401
            flash(f"Bienvenue, {session['utilisateur']} !", "succes")
            return redirect(suite or url_for("accueil"))
        return render_template("connexion.html", suite=suite, email="")

    @app.route("/inscription", methods=["GET", "POST"])
    def inscription():
        saisie = {"nom": request.form.get("nom", ""), "email": request.form.get("email", "")}
        if request.method == "POST":
            try:
                _ouvrir_session(appeler_api("POST", "/auth/inscription", json={
                    **saisie, "mot_de_passe": request.form.get("mot_de_passe", "")}))
            except ErreurApi as e:
                if e.code not in (400, 409):
                    raise
                if e.code == 409:
                    flash(e.message, "erreur")
                return render_template("inscription.html", saisie=saisie,
                                       erreurs=e.details), e.code
            flash("Votre compte a été créé.", "succes")
            return redirect(url_for("accueil"))
        return render_template("inscription.html", saisie=saisie, erreurs={})

    @app.post("/deconnexion")
    def deconnexion():
        session.clear()
        flash("Vous êtes déconnecté.", "info")
        return redirect(url_for("accueil"))

    return app
