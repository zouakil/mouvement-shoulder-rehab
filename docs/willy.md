# Willy, le guide

Willy est la mascotte qui accompagne le patient. Il est **toujours visible** à
droite de l’écran, à côté du compteur de répétitions : avant la séance, pendant
la calibration, en pause, au bilan, et dans la page Streamlit (barre latérale +
tableau de bord). En **plein écran**, il passe en bas à gauche, tourné vers l'image
du patient, avec sa bulle au-dessus de la consigne.

## Ce qu’il fait

| Moment | Willy |
| --- | --- |
| Avant de commencer | Salue de la main en arrivant |
| Rien ne se passe | Cligne des yeux toutes les 3 à 6 s ; après 13 à 28 s de calme, jette un coup d’œil vers l’image du patient, puis s’étire ou salue (l’un des deux toutes les 30 à 60 s), jamais deux fois la même chose de suite |
| Visite de l’écran | Montre la zone éclairée avec le bras de son côté, d’autant plus haut qu’elle est haute, et tourne la tête vers elle |
| Exercice à deux bras | Suit les deux bras du patient (chacun de son côté de l’écran) et montre l’exercice avec ses deux bras |
| Bras devant (caméra à côté) | Se met **de profil**, tourné vers la gauche de l’écran : il lève le bras devant lui à l’angle mesuré, et le montre ainsi pendant la démonstration ; il se retourne de face pour saluer, fêter une répétition ou s’étirer |
| Calibration, cadrage, suivi perdu | Reste calme, bras baissés |
| Mouvement | Lève le **même bras que le patient, du même côté de l’écran** (miroir), à l’angle d’abduction déjà mesuré |
| Maintien atteint | Yeux souriants |
| Avertissement de posture | Penche la tête |
| Répétition conforme | Lève les deux bras et sautille |
| Répétition à ajuster | Hoche la tête pour encourager, jamais de visage triste |
| Bilan | Fête la fin de séance |
| Voix en cours | Bouche qui suit le volume de la voix, mesuré toutes les 40 ms : fermée dans les pauses, entrouverte (talk1) ou ouverte (talk2) ; d'après le texte (5 syllabes/s) pour une voix Windows sans audio |

Willy ne fait que **refléter** l’analyse : rien de ce qu’il affiche n’entre dans
le comptage ou l’évaluation.

## Accueil, visite guidée et répliques

| Fichier | Rôle |
| --- | --- |
| `assets/willy/lines.yaml` | Toutes les répliques, anglais et français, par ID (S1.01 à S8.14, E1 à E7) |
| `assets/willy/lines.yaml` (`both:`) | Pour l’exercice à deux bras, 27 répliques ont une variante qui parle « des bras » ; l’app la choisit (`shared_script().variant = "both"`) |
| `assets/willy/lines.yaml` (`forward:`) | Pour le bras devant, 19 répliques ont une variante « devant vous » / « de profil » (`variant = "forward"`), dont S4.04 à S4.07 pour se placer dans la silhouette de profil (13 décembre : « de la caméra », « un pas en avant / en arrière ») ; E3.11 à E3.14 et S4.12 sont propres à la caméra à côté |
| `assets/willy/pronounce.yaml` | Réécritures pour la voix seule (« Willy » à la française, unités, symboles) ; l’écran garde la réplique |
| `src/willy_lines.py` | Lit les répliques, remplit `{n}`, `{name}`, `{tip}`, `{droit / gauche}`, singulier |
| `src/willy_tour.py` | Le « metteur en scène » : visite guidée (scénarios 1 à 7), répliques uniques du scénario 8, lignes du quotidien |
| `src/home_screen.py` | Écran d’accueil : Willy en grand, sa bulle, les boutons de l’étape |
| `src/willy_overlay.py` | Bulle, zone éclairée (le reste s’assombrit), boutons Suivant / Passer / Revoir |
| `src/i18n.py` | Textes de l’écran en anglais |
| `src/user_profile.py` | Profil local : langue, visite faite, prénom, choix, jours de séance |

Chaque scénario est un générateur Python qui attend un bouton, la fin d’une phrase,
une action dans l’application ou l’image suivante : le code suit l’ordre du
document de scénarios. Gestes de Willy pour ses répliques : `wave`, `point` (il
lève le bras vers ce dont il parle), `nod`, `cheer`, `calm`, `idle`, `demo` (le
mouvement à 2 s de montée, maintien, 2 s de descente) et `mirror` (il suit le bras
du patient). Pendant une séance, Willy reste en miroir.

Voix : une par langue, chargée à la première phrase dans cette langue
(`audio.voice`, `audio.voice_en`), toutes deux avec l’effet de Willy.

## Voix de Willy

C’est la voix choisie à l’essai : **« Cartoon buddy »**. Même recette, en français :

1. une voix masculine de base : Piper **`fr_FR-tom-medium`** (l’essai utilisait
   Ryan, sa voix équivalente en anglais) ;
2. hauteur **et** timbre montés de **1,45×**, comme une bande accélérée ;
3. un léger **vibrato** à 6 Hz (profondeur 0,08, comme `vibrato=f=6:d=0.08`).

Le texte est synthétisé 1,45× plus lentement avant la transformation : le débit
reste celui de `length_scale` (lent et clair pour les patients).

```yaml
audio:
  voice: fr_FR-tom-medium
  willy_pitch: 1.45   # 1.0 = voix naturelle, jusqu’à 1.6
```

Télécharger la voix (avec les modèles MediaPipe) puis écouter un extrait sans caméra :

```powershell
python models/download_models.py
python -m src.audio_feedback --preview output/voix_willy.wav
```

Si la voix Tom manque, l’application prend une autre voix Piper française déjà
installée, puis la voix Windows française (de préférence masculine, « Paul ») :
dans tous les cas, la transformation de Willy est appliquée.

## Rendu

Willy n’utilise pas le moteur 3D : `src/willy.py` assemble 99 calques PNG
pré-rendus (`assets/willy/`, ~2 Mo) avec NumPy/OpenCV (quelques ms par image).
Tête (de face, ou tournée de 20° vers la gauche ou la droite de l’écran :
`head_…_lookL` / `_lookR`), bras gauche/droit (0–160° par pas de 10°, plus 5 images
de salut) et corps sont superposés ; la tête s’incline autour du cou.

De profil (exercice « bras devant ») : `side_body` (le corps, avec le bras du fond
baissé), `side_head_<yeux>_<bouche>` (9 têtes) et `side_armR_000` à `side_armR_160`
(le bras proche levé devant lui) ; `WillyPose.side` choisit ces calques. Les points
que la visite entoure (épaule, bras, tronc) ont leurs positions de profil
(`SIDE_ANCHORS`). Pour les refaire : `render_sprites.py --only side_`.

Pour montrer une zone, l’écran appelle `guide.point_at(centre de la zone, cadre de
Willy)` à chaque image : le bras du côté de la zone prend l’angle de la direction
épaule → zone (0° vers le bas, 90° à l’horizontale, au plus 160°, au moins 30° pour
une zone sous lui), et la tête se tourne si la zone est à plus d’une demi-tête de
côté. Sans zone, « montrer » lève le bras vers l’écran le temps de la réplique.

Pour modifier le modèle (`tools/willy_sprites/willy_model.js`) puis régénérer
les calques :

```powershell
python -m pip install playwright
python -m playwright install chromium
python tools/willy_sprites/render_sprites.py
```

`--only head_open_smile_look armL_0` ne refait que les calques dont le nom commence
ainsi et les ajoute à `willy.json` sans toucher aux autres (`--out` pour écrire
ailleurs, `--three-dir` pour un three.js 0.147.0 local).
