# Note sur l’édition

Alfred Fouillée, *Histoire de la philosophie*, 17ᵉ édition contenant la philosophie contemporaine, Paris, Librairie Delagrave, 1926.

Le [volume numérisé](https://dn760102.eu.archive.org/0/items/in.ernet.dli.2015.90081/2015.90081.Histoire-De-La--Philosophie_text.pdf) comporte 618 vues. L’édition de lecture en reprend 606. Les onze vues blanches et la fiche de numérisation restent consultables dans l’original.

| Vues du fichier source | Pagination de l’imprimé | Contenu |
| --- | --- | --- |
| 6, 8 et 9 | Sans numéro | Titre, faux-titre et œuvres de l’auteur |
| 11 à 27 | I à XVII | Introduction |
| 29 à 604 | 1 à 576 | Texte et conclusion |
| 605 à 614 | 577 à 586 | Table analytique et achevé d’imprimer |

## Transcription et relecture

Nous avons conservé le français et les graphies de l’imprimé. Nous avons harmonisé les espaces, les apostrophes et les guillemets. L’EPUB et le HTML réunissent les mots coupés entre deux pages. Le PDF garde les notes en bas de page et suit la pagination de l’original.

Mistral OCR 4.1 a transcrit les 607 vues non blanches. Des agents d’IA ont comparé la transcription aux images, avec une seconde lecture par Tesseract pour repérer les divergences. La supervision a porté sur les planches de contrôle des 618 vues et sur des agrandissements ciblés. Une seconde relecture intégrale mot à mot reste à faire.

La [transcription relue](pages.json) consigne 1 242 interventions, y compris les corrections de mise en forme. Pour chaque vue, le champ `changes` donne la lecture initiale, la correction et son motif. Le champ `flags` rassemble les observations de relecture.

## Points à vérifier

- Les pages 146 et 405 comportent des lacunes signalées par […]. La lecture du grec page 166 reste incertaine. Le [relevé des passages à vérifier](quality.json) indique aussi des difficultés aux pages 181, 182 et 586.
- Sur 595 notes numérotées, 592 ont un lien de retour à l’appel. Trois notes sans appel visible subsistent aux pages 59, 163 et 457. Les appels sans note des pages 281 et 478 restent dans le texte.
- Les anomalies de numérotation des pages 80, 325 et 456 sont conservées. Les 1 264 renvois de la table analytique suivent les numéros imprimés, qui peuvent eux-mêmes contenir des erreurs.

Pour signaler une correction, indiquer la page imprimée, la vue du fichier source, le passage et la lecture proposée.

## Réutilisation

Vous pouvez copier, modifier et redistribuer les contributions du projet, y compris à des fins commerciales, sans demander d’autorisation ni citer le projet.

- [CC0 1.0](../../LICENSE) s’applique aux droits que le projet détient sur la transcription, les corrections, les données structurées, la documentation et la mise en page des quatre formats.
- La [licence 0BSD](../../tools/LICENSE) couvre le [Dockerfile](../../Dockerfile), les [outils de fabrication](../../tools/) et le code intégré aux fichiers de lecture.

Le projet ne revendique aucun droit sur le texte d’Alfred Fouillée. En France, le [droit moral de l’auteur](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000006278891) demeure. Le fac-similé, les polices et les logiciels tiers conservent leurs propres conditions de réutilisation.

## Reconstruire les quatre formats

Depuis la racine du dépôt, avec Docker et BuildKit, exécuter la commande suivante.

```sh
docker build --target edition --output type=local,dest=edition .
```

Les [outils de composition](../../tools/) utilisent la transcription relue, la [page de titre](cover.png), la [structure du livre](structure.json) et les [contrôles éditoriaux](quality.json). Après le téléchargement des dépendances, la fabrication s’effectue hors ligne, sans clé d’API. Les quatre fichiers sont écrits dans [edition/](../../edition/).

Pour corriger le texte, repérer la vue par son numéro `pdf` dans `pages.json`. Modifier le corps du texte (`body`), la note (`notes`) ou sa suite (`carry`), puis documenter la correction dans `changes`. Reconstruire le livre et vérifier aussi les raccords avec les pages voisines.
