"""Veille des programmes présidentiels : relevé hebdomadaire des textes suivis.

Pour chaque adresse de `programmes/<élection>/suivis.toml` : téléchargement, empreinte
SHA-256, copie gardée sur le disque du serveur (jamais dans le dépôt public), une ligne dans
`ingest.programme_releve`. Une empreinte différente du relevé précédent de la même adresse
veut dire que le texte a changé : la commande le signale pour qu'une fiche soit mise à jour
par PR. La veille n'écrit jamais dans une fiche et n'efface rien.

Un programme publié en pages web (et non en PDF) est suivi page par page : plusieurs
adresses pour une même version, toutes sous l'adresse de la version. L'empreinte d'une page
web porte sur son texte lisible (contenu de `<main>` s'il existe, sans scripts ni styles,
espaces normalisés), car le code de la page change à chaque visite.
"""

import hashlib
import re
import shutil
import tomllib
import urllib.error
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Annotated

import psycopg
from pydantic import BaseModel, ConfigDict, StringConstraints

from demographie.imports import telechargement

Identifiant = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
Lien = Annotated[str, StringConstraints(pattern=r"^https://\S+$")]


class Suivi(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    candidat: Identifiant
    version: Identifiant
    url: Lien


class _Suivis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    suivis: list[Suivi] = []


@dataclass(frozen=True)
class Releve:
    suivi: Suivi
    sha256: str | None
    change: bool
    message: str | None

    @property
    def en_erreur(self) -> bool:
        return self.sha256 is None

    def ligne(self) -> str:
        nom = f"{self.suivi.candidat} {self.suivi.version}"
        if self.en_erreur:
            return f"ERREUR   {nom} : {self.message} ({self.suivi.url})"
        if self.change:
            return f"MODIFIÉ  {nom} : nouvelle empreinte {self.sha256[:12]} ({self.suivi.url})"
        return f"inchangé {nom} ({self.sha256[:12]})"


class _TexteLisible(HTMLParser):
    """Texte d'une page web : contenu de `<main>` s'il existe, sinon toute la page, sans
    scripts, styles ni balises."""

    IGNORES = {"script", "style", "noscript", "template", "svg"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tout: list[str] = []
        self.principal: list[str] = []
        self.ignore = 0
        self.dans_main = 0
        self.main_vu = False

    def handle_starttag(self, tag, attrs) -> None:
        if tag in self.IGNORES:
            self.ignore += 1
        elif tag == "main":
            self.dans_main += 1
            self.main_vu = True

    def handle_endtag(self, tag) -> None:
        if tag in self.IGNORES and self.ignore:
            self.ignore -= 1
        elif tag == "main" and self.dans_main:
            self.dans_main -= 1

    def handle_data(self, data) -> None:
        if self.ignore:
            return
        self.tout.append(data)
        if self.dans_main:
            self.principal.append(data)

    def texte(self) -> str:
        morceaux = self.principal if self.main_vu else self.tout
        return re.sub(r"\s+", " ", " ".join(morceaux)).strip()


def _est_html(chemin: Path) -> bool:
    with chemin.open("rb") as fichier:
        debut = fichier.read(2048).lstrip().lower()
    return debut.startswith((b"<!doctype html", b"<html")) or b"<html" in debut


def texte_lisible(html: str) -> str:
    lecteur = _TexteLisible()
    lecteur.feed(html)
    lecteur.close()
    return lecteur.texte()


def empreinte(chemin: Path) -> str:
    """SHA-256 du fichier ; pour une page web, SHA-256 de son texte lisible."""
    if not _est_html(chemin):
        return telechargement.empreinte(chemin)
    texte = texte_lisible(chemin.read_bytes().decode("utf-8", errors="replace"))
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def lire_suivis(dossier_election: Path) -> list[Suivi]:
    chemin = dossier_election / "suivis.toml"
    with chemin.open("rb") as fichier:
        return _Suivis.model_validate(tomllib.load(fichier)).suivis


def _empreinte_precedente(conn: psycopg.Connection, url: str) -> str | None:
    ligne = conn.execute(
        "SELECT sha256 FROM ingest.programme_releve"
        " WHERE url = %s AND sha256 IS NOT NULL ORDER BY releve_le DESC, releve_id DESC LIMIT 1",
        (url,),
    ).fetchone()
    return None if ligne is None else ligne["sha256"]


def _ranger(fichier: Path, copies: Path, election: str, suivi: Suivi, sha: str) -> None:
    """Garde la copie sous son empreinte ; une copie déjà connue n'est pas dupliquée."""
    extension = Path(suivi.url.split("?")[0]).suffix.lower()
    if not extension or len(extension) > 6:
        extension = ".html"
    cible = copies / election / suivi.candidat / f"{suivi.version}-{sha}{extension}"
    cible.parent.mkdir(parents=True, exist_ok=True)
    if cible.exists():
        fichier.unlink()
    else:
        shutil.move(fichier, cible)


def veiller(
    conn: psycopg.Connection,
    dossier_election: Path,
    copies: Path,
    telecharger: Callable[[str, Path], Path] | None = None,
) -> list[Releve]:
    """Relève chaque adresse suivie et renvoie un relevé par adresse."""
    telecharger = telecharger or telechargement.telecharger
    election = dossier_election.name
    releves = []
    for suivi in lire_suivis(dossier_election):
        precedente = _empreinte_precedente(conn, suivi.url)
        statut, taille, sha, message = None, None, None, None
        try:
            fichier = telecharger(suivi.url, copies / ".en-cours")
            taille = fichier.stat().st_size
            sha = empreinte(fichier)
            statut = 200
            _ranger(fichier, copies, election, suivi, sha)
        except urllib.error.HTTPError as erreur:
            statut, message = erreur.code, f"erreur HTTP {erreur.code}"
        except (OSError, telechargement.TelechargementRefuse) as erreur:
            message = f"téléchargement impossible : {erreur}"
        change = sha is not None and precedente is not None and sha != precedente
        conn.execute(
            "INSERT INTO ingest.programme_releve"
            " (election, candidat, version, url, statut_http, taille_octets, sha256, change,"
            "  message)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                election,
                suivi.candidat,
                suivi.version,
                suivi.url,
                statut,
                taille,
                sha,
                change,
                message,
            ),
        )
        releves.append(Releve(suivi=suivi, sha256=sha, change=change, message=message))
    return releves
