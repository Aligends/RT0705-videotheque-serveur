// Seul script du site. Il est servi comme fichier statique : la politique de
// sécurité du contenu (CSP) interdit tout script écrit dans les pages.
// Le site fonctionne entièrement sans lui : il n'ajoute que du confort.

// Demande une confirmation avant d'envoyer un formulaire marqué data-confirmer.
document.addEventListener("submit", function (evenement) {
  var message = evenement.target.getAttribute("data-confirmer");
  if (message && !window.confirm(message)) {
    evenement.preventDefault();
  }
});

// Touche « / » : place le curseur dans la recherche de la page, ou ouvre celle
// du catalogue (lien loupe de l'en-tête). Sans effet pendant une saisie.
document.addEventListener("keydown", function (evenement) {
  var cible = evenement.target;
  if (evenement.key !== "/" || evenement.ctrlKey || evenement.metaKey || evenement.altKey ||
      cible.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(cible.tagName)) {
    return;
  }
  var champ = document.querySelector("main input[type=search]");
  var lien = document.querySelector(".entete-recherche");
  if (champ) {
    evenement.preventDefault();
    champ.focus();
    champ.select();
  } else if (lien) {
    evenement.preventDefault();
    window.location.href = lien.href;
  }
});

// Arrivée par le lien loupe (#recherche) : curseur directement dans le champ.
if (window.location.hash === "#recherche") {
  var recherche = document.getElementById("recherche");
  if (recherche) {
    recherche.focus();
  }
}

// Affiches : la trame apparaît en fondu une fois son image chargée. Une image qui
// ne se charge pas est retirée : la vignette garde l'initiale du titre, jamais un
// cadre noir ni l'icône d'une image cassée.
document.querySelectorAll(".trame img").forEach(function (img) {
  var trame = img.closest(".trame");
  if (img.complete) {
    if (!img.naturalWidth) {
      trame.classList.add("en-erreur");
    }
    return;
  }
  trame.classList.add("en-attente");
  img.addEventListener("load", function () {
    trame.classList.remove("en-attente");
  });
  img.addEventListener("error", function () {
    trame.classList.add("en-erreur");
  });
});
document.querySelectorAll(".affiche-couleur, .affiche-image, .vedette-affiche img").forEach(function (img) {
  function retirer() {
    (img.closest(".vedette-affiche") || img).classList.add("en-erreur");
  }
  if (img.complete && !img.naturalWidth) {
    retirer();
  } else {
    img.addEventListener("error", retirer);
  }
});
