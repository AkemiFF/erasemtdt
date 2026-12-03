#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Supprime les métadonnées des images d'un dossier (EXIF, GPS, XMP, ICC,
commentaires, miniatures...) et enregistre les copies nettoyées dans un
dossier de sortie.

Exemple :
    python supprimer_metadonnees.py "C:\\Users\\WINDOWS 10\\Pictures\\Profiles"

Par défaut, le dossier de sortie est "<dossier source>\\output".
Les fichiers d'origine ne sont jamais modifiés.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from PIL import Image, ImageOps, UnidentifiedImageError
except ImportError:
    sys.exit("Pillow est requis. Installez-le avec : pip install Pillow")

# Formats pris en charge -> nom de format utilisé par Pillow
EXTENSIONS = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".jpe": "JPEG",
    ".jfif": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
    ".tif": "TIFF",
    ".tiff": "TIFF",
    ".bmp": "BMP",
    ".gif": "GIF",
}

# Support facultatif des photos HEIC/HEIF (iPhone, appareils récents)
try:
    import pillow_heif

    pillow_heif.register_heif_opener()
    EXTENSIONS.update({".heic": "HEIF", ".heif": "HEIF"})
except ImportError:
    pass

# Formats image connus mais non pris en charge sans bibliothèque supplémentaire
UNSUPPORTED_IMAGE_EXTENSIONS = {
    ".heic", ".heif", ".avif", ".jxl", ".raw", ".cr2", ".cr3", ".nef",
    ".arw", ".dng", ".orf", ".rw2", ".pef", ".srw",
}

# Clés de `info` qui ne sont pas des métadonnées personnelles et qui sont
# nécessaires au rendu (transparence, animation).
INFO_A_CONSERVER = {"transparency", "background", "disposal", "duration", "loop"}

DEFAULT_SOURCE = r"C:\Users\WINDOWS 10\Pictures\Profiles"


def collecter_images(source: Path, sortie: Path, recursif: bool) -> list[Path]:
    """Liste les images à traiter, en excluant le dossier de sortie."""
    motif = source.rglob("*") if recursif else source.glob("*")
    images: list[Path] = []
    for chemin in sorted(motif):
        if not chemin.is_file():
            continue
        if chemin.suffix.lower() not in EXTENSIONS:
            continue
        # Ne jamais retraiter les fichiers déjà présents dans le dossier de sortie
        try:
            chemin.resolve().relative_to(sortie.resolve())
            continue
        except ValueError:
            pass
        images.append(chemin)
    return images


def preparer_mode(image: Image.Image, fmt: str, transparence) -> Image.Image:
    """Adapte le mode couleur au format de sortie (sans perdre la transparence)."""
    a_transparence = image.mode in ("RGBA", "LA") or transparence is not None

    if fmt in ("JPEG", "BMP"):
        # JPEG/BMP ne gèrent pas la transparence : aplatir sur fond blanc
        if a_transparence:
            rgba = image.convert("RGBA")
            fond = Image.new("RGB", rgba.size, (255, 255, 255))
            fond.paste(rgba, mask=rgba.getchannel("A"))
            return fond
        if image.mode not in ("RGB", "L", "CMYK", "P"):
            return image.convert("RGB")
        if fmt == "JPEG" and image.mode == "P":
            return image.convert("RGB")
        return image

    if fmt in ("PNG", "WEBP"):
        if image.mode == "CMYK":
            return image.convert("RGB")
        return image

    if fmt == "GIF":
        if image.mode not in ("P", "L", "RGB"):
            return image.convert("RGB")
        return image

    if fmt == "HEIF":
        if image.mode not in ("RGB", "RGBA", "L", "LA"):
            return image.convert("RGB")
        return image

    return image


def traiter_image(source: Path, destination: Path, qualite: int) -> None:
    """Copie une image en supprimant toutes ses métadonnées."""
    fmt = EXTENSIONS[source.suffix.lower()]
    destination.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(source) as image:
        nb_images = getattr(image, "n_frames", 1)
        frames: list[Image.Image] = []
        durees: list[int] = []
        transparence = None
        boucle = 0

        for i in range(nb_images):
            image.seek(i)
            if i == 0:
                transparence = image.info.get("transparency")
                boucle = int(image.info.get("loop", 0) or 0)
            durees.append(int(image.info.get("duration", 100) or 100))

            frame = image.copy()
            frame.load()

            # Corrige l'orientation physiquement avant de supprimer l'EXIF,
            # sinon la photo peut apparaître tournée après nettoyage.
            if nb_images == 1:
                frame = ImageOps.exif_transpose(frame)

            frame = preparer_mode(frame, fmt, transparence)

            # Suppression des métadonnées : on ne garde que le strict
            # nécessaire au rendu (transparence, animation).
            frame.info = {
                cle: valeur
                for cle, valeur in frame.info.items()
                if cle in INFO_A_CONSERVER
            }

            # Les TIFF multipages conservent leurs tags (description,
            # logiciel...) séparément de info : on les efface aussi.
            if fmt == "TIFF" and hasattr(frame, "tag_v2"):
                frame.tag_v2.clear()

            frames.append(frame)

        premiere = frames[0]
        options: dict = {}
        if fmt == "JPEG":
            options.update(quality=qualite, optimize=True)
        elif fmt == "PNG":
            options.update(optimize=True)
        elif fmt == "WEBP":
            options.update(quality=qualite, method=6)
        elif fmt == "TIFF":
            options.update(compression="tiff_deflate")
        elif fmt == "GIF":
            options.update(optimize=False)
        elif fmt == "HEIF":
            options.update(quality=qualite)

        if (
            transparence is not None
            and fmt in ("PNG", "GIF")
            and premiere.mode in ("P", "L", "RGB")
        ):
            options["transparency"] = transparence

        if nb_images > 1:
            options["save_all"] = True
            options["append_images"] = frames[1:]
            if fmt in ("PNG", "GIF", "WEBP"):
                options.update(duration=durees, loop=boucle)

        premiere.save(destination, format=fmt, **options)


def metadonnees_restantes(chemin: Path) -> list[str]:
    """Vérifie qu'aucune métadonnée évidente ne subsiste dans le fichier produit."""
    restantes: list[str] = []
    try:
        with Image.open(chemin) as image:
            if image.info.get("exif"):
                restantes.append("EXIF")
            if image.info.get("icc_profile"):
                restantes.append("profil ICC")
            if image.info.get("xmp") or image.info.get("XML:com.adobe.xmp"):
                restantes.append("XMP")
            if image.info.get("comment"):
                restantes.append("commentaire")
            if image.info.get("photoshop"):
                restantes.append("bloc Photoshop")
    except Exception:
        return ["vérification impossible"]
    return restantes


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Supprime les métadonnées des images d'un dossier.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Exemples :\n"
            '  python supprimer_metadonnees.py "C:\\Users\\WINDOWS 10\\Pictures\\Profiles"\n'
            '  python supprimer_metadonnees.py "C:\\Photos" -o "C:\\Photos\\sans_metadonnees" -r\n'
        ),
    )
    parser.add_argument(
        "source",
        nargs="?",
        default=DEFAULT_SOURCE,
        help=f"dossier contenant les images (défaut : {DEFAULT_SOURCE})",
    )
    parser.add_argument(
        "-o", "--output",
        help="dossier de sortie (défaut : <source>/output)",
    )
    parser.add_argument(
        "-r", "--recursive",
        action="store_true",
        help="inclure aussi les sous-dossiers",
    )
    parser.add_argument(
        "-q", "--quality",
        type=int,
        default=95,
        help="qualité JPEG/WebP/HEIF de 1 à 100 (défaut : 95)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="afficher les fichiers qui seraient traités, sans rien écrire",
    )
    args = parser.parse_args()

    if not 1 <= args.quality <= 100:
        parser.error("--quality doit être compris entre 1 et 100")

    source = Path(args.source).expanduser().resolve()
    if not source.is_dir():
        print(f"Erreur : le dossier source n'existe pas : {source}", file=sys.stderr)
        return 1

    sortie = Path(args.output).expanduser().resolve() if args.output else source / "output"

    if sortie == source:
        print(
            "Erreur : le dossier de sortie doit être différent du dossier source "
            "pour ne pas écraser les originaux.",
            file=sys.stderr,
        )
        return 1

    images = collecter_images(source, sortie, args.recursive)

    # Signale les formats image non pris en charge (ex. HEIC sans pillow-heif)
    non_supportees = []
    for chemin in (source.rglob("*") if args.recursive else source.glob("*")):
        if chemin.is_file() and chemin.suffix.lower() in UNSUPPORTED_IMAGE_EXTENSIONS:
            if chemin.suffix.lower() not in EXTENSIONS:
                non_supportees.append(chemin)

    print(f"Dossier source  : {source}")
    print(f"Dossier de sortie : {sortie}")
    print(f"Images trouvées : {len(images)}")
    if non_supportees:
        print(
            f"Formats non pris en charge (ignorés) : {len(non_supportees)} "
            "(installez pillow-heif pour les HEIC/HEIF)"
        )
    print()

    if args.dry_run:
        for chemin in images:
            print(f"  [simulation] {chemin.relative_to(source)}")
        print("\nAucun fichier n'a été écrit (--dry-run).")
        return 0

    if not images:
        print("Aucune image à traiter.")
        return 0

    traitees = 0
    erreurs = 0

    for chemin in images:
        relative = chemin.relative_to(source)
        destination = sortie / relative
        try:
            traiter_image(chemin, destination, args.quality)
        except (UnidentifiedImageError, OSError, ValueError) as erreur:
            erreurs += 1
            print(f"  [ERREUR] {relative} : {erreur}")
            continue

        traitees += 1
        restantes = metadonnees_restantes(destination)
        if restantes:
            print(
                f"  [OK] {relative} -> {destination.relative_to(sortie)} "
                f"(ATTENTION : métadonnées restantes : {', '.join(restantes)})"
            )
        else:
            print(f"  [OK] {relative} -> {destination.relative_to(sortie)}")

    print()
    print(f"Terminé : {traitees} image(s) nettoyée(s), {erreurs} erreur(s).")
    if traitees:
        print(f"Résultats dans : {sortie}")
    return 1 if erreurs else 0


if __name__ == "__main__":
    raise SystemExit(main())
