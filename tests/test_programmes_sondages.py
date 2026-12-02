"""Intentions de vote : lecture contrôlée du relevé, remplacement en base, médianes,
réserve électorale, page /programmes/sondages et graphique sur les fiches."""

import csv
import io
import shutil
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from demographie import db
from demographie.app import app
from demographie.donnees import programmes, sondages
from demographie.imports import sondages as releve_sondages
from demographie.web import programmes as pages_programmes

RACINE = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures" / "programmes"
ENTETE = [
    "identifiant_enquete", "institut", "commanditaire", "terrain_debut", "terrain_fin",
    "echantillon", "base_intentions", "methode", "marge_erreur", "enquete_en_continu",
    "hypothese", "personne_testee", "identifiant_candidat", "intention_pct", "source_url",
]  # fmt: skip
FIN = date(2026, 11, 17)


def _csv(semaines: int = 40, decalage: float = 0) -> str:
    """Un sondage par semaine (deux hypothèses), trois personnes dont les deux fictives."""
    sortie = io.StringIO()
    ecrivain = csv.writer(sortie)
    ecrivain.writerow(ENTETE)
    for s in range(semaines):
        fin = FIN - timedelta(days=7 * s)
        for h in ("H1", "H2"):
            enquete = f"{fin:%Y%m%d}_ins_{h}"
            institut = "Institut A" if s % 2 else "Institut B"
            for personne, score in (
                ("Camille Alpha", 20 + s % 3 + decalage),
                ("Dominique Bravo", 12.5),
                ("Lou Charlie", 4 if h == "H1" else 5),
            ):
                ecrivain.writerow(
                    [enquete, institut, "Journal", fin - timedelta(2),
                     fin, 1000, 900, "en ligne", "", "non", h, personne, "", score,
                     f"https://exemple.invalid/notice-{fin:%Y%m%d}.pdf"]
                )  # fmt: skip
    return sortie.getvalue()


class FauxDataGouv:
    def __init__(self, contenu: str | None):
        self.contenu = contenu
        self.url = "https://static.exemple.invalid/1/" + releve_sondages.FICHIER

    def json(self, url: str) -> dict:
        assert url == releve_sondages.JEU
        return {"resources": [{"url": "https://static.exemple.invalid/lisezmoi.txt"},
                              {"url": self.url}]}  # fmt: skip

    def telecharger(self, url: str, dossier: Path) -> Path:
        if self.contenu is None:
            raise OSError("connexion coupée")
        dossier.mkdir(parents=True, exist_ok=True)
        chemin = dossier / "f.part"
        chemin.write_text(self.contenu, encoding="utf-8")
        return chemin


def _relever(site: FauxDataGouv, copies: Path):
    with db.connexion("import") as conn:
        return releve_sondages.relever(
            conn, "2027", copies, telecharger=site.telecharger, lire_json=site.json
        )


# --- Lecture du fichier -------------------------------------------------------------------


def test_lecture_et_controles():
    intentions = releve_sondages.lire(_csv())
    assert len(intentions) == 40 * 2 * 3
    premiere = intentions[0]
    assert premiere.personne == "Camille Alpha" and premiere.intention_pct == Decimal("20")
    assert premiere.marge_erreur is None and premiere.hypothese == "H1"
    with pytest.raises(releve_sondages.FichierRefuse, match="colonnes absentes"):
        releve_sondages.lire(_csv().replace("intention_pct", "score"))
    with pytest.raises(releve_sondages.FichierRefuse, match="hors de 0 à 100"):
        releve_sondages.lire(_csv().replace(",12.5,", ",120,", 1))
    with pytest.raises(releve_sondages.FichierRefuse, match="https"):
        releve_sondages.lire(_csv().replace("https://exemple", "http://exemple", 1))
    lignes = _csv().splitlines()
    with pytest.raises(releve_sondages.FichierRefuse, match="en double"):
        releve_sondages.lire("\n".join([*lignes, lignes[1]]))
    with pytest.raises(releve_sondages.FichierRefuse, match="au moins"):
        releve_sondages.lire(_csv(semaines=2))


# --- Médianes et réserve ------------------------------------------------------------------


def _lignes(contenu: str) -> list[dict]:
    return [
        {
            "institut": i.institut,
            "commanditaire": i.commanditaire,
            "terrain_debut": i.terrain_debut,
            "terrain_fin": i.terrain_fin,
            "echantillon": i.echantillon,
            "marge_erreur": i.marge_erreur,
            "hypothese": i.hypothese,
            "personne": i.personne,
            "intention_pct": i.intention_pct,
            "notice_url": i.notice_url,
        }
        for i in releve_sondages.lire(contenu)
    ]


def test_medianes_et_ordre():
    lignes = _lignes(_csv())
    # Une personne testée une seule fois, il y a longtemps : pas affichée.
    lignes.append({**lignes[0], "personne": "Ancien Testé", "terrain_fin": date(2025, 1, 9)})
    liste, mesures, fin = sondages.personnes(lignes)
    assert fin == FIN
    assert [p.nom for p in liste] == ["Camille Alpha", "Dominique Bravo", "Lou Charlie"]
    alpha = liste[0]
    # 45 derniers jours : 7 sondages (s = 0..6) × 2 hypothèses ; scores 20, 21, 22, 20…
    assert alpha.actuelle["mesures"] == 14 and alpha.actuelle["instituts"] == 2
    assert alpha.actuelle["mediane"] == Decimal("21")
    assert liste[2].actuelle["mediane"] == Decimal("4.5")
    # Une mesure par sondage et hypothèse, partagée par les personnes testées.
    assert len(mesures) == 80 and len(alpha.points) == 80
    assert mesures[alpha.points[-1][2]][3] == FIN.isoformat()
    assert alpha.mediane[-1] == [FIN.isoformat(), 21.0]
    # Au début, moins de 3 mesures dans la fenêtre : pas de médiane.
    assert alpha.mediane[0][1] is None
    assert sondages.echelle_max(liste) == 25


def test_ordre_alphabetique_des_noms():
    noms = ["Marine Tondelier", "Dominique de Villepin", "Marine Le Pen", "Éric Zemmour"]
    assert sorted(noms, key=sondages.cle_alphabetique) == [
        "Marine Le Pen",
        "Marine Tondelier",
        "Dominique de Villepin",
        "Éric Zemmour",
    ]


def test_reserve_electorale():
    premier = date(2027, 4, 18)
    assert sondages.tours(premier) == (premier, date(2027, 5, 2))
    assert not sondages.en_reserve(date(2027, 4, 15), premier)
    for jour in (
        date(2027, 4, 16),
        date(2027, 4, 17),
        premier,
        date(2027, 4, 30),
        date(2027, 5, 2),
    ):
        assert sondages.en_reserve(jour, premier), jour
    assert not sondages.en_reserve(date(2027, 4, 19), premier)


# --- Base, pages ----------------------------------------------------------------------------


@pytest.fixture
def client(urls_module, tmp_path, monkeypatch):
    election = tmp_path / "programmes" / "2027"
    election.mkdir(parents=True)
    shutil.copy(RACINE / "programmes" / "2027" / "sujets.toml", election)
    for fiche in FIXTURES.glob("*.toml"):
        shutil.copy(fiche, election)
    monkeypatch.setenv("DEMO_PROGRAMMES", str(election.parent))
    monkeypatch.setattr(pages_programmes, "_aujourdhui", lambda: date(2026, 12, 2))
    programmes.election.cache_clear()
    yield TestClient(app)
    programmes.election.cache_clear()


def test_releve_remplace_puis_echec_conserve(client, tmp_path):
    vide = client.get("/programmes/sondages").text
    assert "Aucun sondage n&#39;est encore relevé" in vide or "Aucun sondage n'est encore" in vide

    copies = tmp_path / "copies"
    premier = _relever(FauxDataGouv(_csv()), copies)
    assert not premier.en_erreur and premier.lignes == 240
    assert premier.url.endswith(releve_sondages.FICHIER)
    second = _relever(FauxDataGouv(_csv(decalage=1)), copies)
    assert second.lignes == 240 and second.sha256 != premier.sha256
    assert len(list((copies / "2027").glob("intentions-*.csv"))) == 2
    # Fichier refusé puis téléchargement impossible : les données restent.
    refuse = _relever(FauxDataGouv(_csv(semaines=2)), copies)
    assert refuse.en_erreur and "au moins" in refuse.message
    coupe = _relever(FauxDataGouv(None), copies)
    assert coupe.en_erreur and "connexion coupée" in coupe.message
    with db.connexion("lecture") as conn:
        lignes = sondages.lire(conn, "2027")
        etat = sondages.releve(conn, "2027")
    assert len(lignes) == 240
    assert {ligne["intention_pct"] for ligne in lignes if ligne["personne"] == "Camille Alpha"} == {
        Decimal("21"),
        Decimal("22"),
        Decimal("23"),
    }
    assert "connexion coupée" in etat["message"] and etat["dernier_succes"] is not None

    page = client.get("/programmes/sondages")
    assert page.status_code == 200
    texte = page.text
    assert texte.index('id="camille-alpha"') < texte.index('id="dominique-bravo"')
    assert '<a href="/programmes/alpha-camille">Camille Alpha</a>' in texte
    assert "<h2>Lou Charlie</h2>" in texte  # testée, sans fiche
    assert "Un sondage n&#39;est pas une prévision" in texte or "n'est pas une prévision" in texte
    assert "Médiane : <strong>22 %</strong>" in texte
    assert "Institut B pour Journal" in texte and "(2 hypothèses)" in texte
    assert "/static/sondages.js" in texte
    assert '<a href="/programmes/sondages" aria-current="page">Intentions de vote</a>' in texte

    fiche = client.get("/programmes/alpha-camille").text
    assert "Intentions de vote au premier tour" in fiche and "data-sondage=" in fiche
    assert 'href="/programmes/sondages#camille-alpha"' in fiche
    assert '<a href="/programmes" aria-current="page">Les candidats</a>' in fiche

    sources = client.get("/sources").text
    assert "Intentions de vote" in sources and "connexion coupée" in sources


def test_page_fermee_pendant_la_reserve(client, monkeypatch):
    _relever(FauxDataGouv(_csv()), Path("/tmp") / "inutile")  # noqa: S108
    monkeypatch.setattr(pages_programmes, "_aujourdhui", lambda: date(2027, 4, 17))
    texte = client.get("/programmes/sondages").text
    assert "loi du 19 juillet 1977" in texte
    assert "data-sondage" not in texte and "/static/sondages.js" not in texte
    fiche = client.get("/programmes/alpha-camille").text
    assert "Intentions de vote au premier tour" not in fiche
