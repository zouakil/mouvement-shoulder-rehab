"""English versions of the patient screen's French text.

The interface is written in French; when the patient picks English, every string drawn on
screen goes through `tr()`. Willy's own lines come from assets/willy/lines.yaml instead.
"""
import re

EN = {
    # Physio settings and PIN pad
    "Réglages kiné": "Physio settings",
    "Code kiné": "Physio PIN",
    "Nouveau code (4 chiffres)": "New PIN (4 digits)",
    "Confirmez le nouveau code": "Confirm the new PIN",
    "Effacer": "Delete",
    "Annuler": "Cancel",
    "Code incorrect.": "Wrong PIN.",
    "Trop d'essais. Réessayez dans une minute.": "Too many tries. Try again in a minute.",
    "Les deux codes sont différents. Recommencez.": "The two PINs differ. Start again.",
    "Le plan du patient. Chaque valeur reste dans des limites sûres.": "The patient's plan. Every value stays within safe limits.",
    "Bras": "Arm",
    "Cible minimale": "Target minimum",
    "Cible maximale": "Target maximum",
    "Repos maximal": "Rest maximum",
    "Maintien": "Hold",
    "Répétitions par série": "Repetitions per set",
    "Séries": "Sets",
    "Repos entre les séries": "Rest between sets",
    "Séances par semaine": "Sessions per week",
    "Durée maximale d'une séance": "Longest session",
    "Douleur : séance normale jusqu'à": "Pain: normal session up to",
    "Douleur : séance douce jusqu'à": "Pain: gentle session up to",
    "Exercice assis": "Seated exercise",
    "Au choix du patient": "Patient's choice",
    "Droit": "Right",
    "Gauche": "Left",
    "Oui": "Yes",
    "Non": "No",
    "Changer le code": "Change the PIN",
    "Enregistrer": "Save",
    "Code modifié.": "PIN changed.",
    "Pause entre les séries": "Rest between sets",
    # Results and history
    "MOUVEMENTS": "MOVEMENTS", "MEILLEUR ANGLE": "BEST ANGLE", "ANGLE MOYEN": "AVERAGE ANGLE", "DURÉE": "DURATION",
    "Aucun mouvement compté.": "No movement counted.",
    "Correct": "Correct", "À corriger": "To improve", "Non mesuré": "Not measured", "Zone cible": "Target zone",
    "Retour": "Back", "Historique": "History", "Les 30 derniers jours": "The last 30 days",
    "Pas de série en cours": "No streak right now",
    "MEILLEUR ANGLE PAR JOUR": "BEST ANGLE PER DAY",
    "Pas encore de séance enregistrée.": "No session saved yet.",
    "MOUVEMENTS PAR JOUR": "MOVEMENTS PER DAY",
    "DOULEUR AVANT LA SÉANCE (0-10)": "PAIN BEFORE THE SESSION (0-10)",
    "7 jours": "7 days", "30 jours": "30 days", "Tout": "All", "Exporter": "Export",
    "Mes résultats": "My results",
    "Ouvrir le dossier": "Open the folder",
    # Pain check and safety
    "J'ai mal": "It hurts", "Aucune douleur": "No pain", "Douleur maximale": "Worst pain",
    "Repos 1 minute, puis en douceur": "Rest 1 minute, then gently", "Terminer la séance": "End the session",
    "Arrêtez l'exercice si la douleur augmente.": "Stop the exercise if the pain gets worse.",
    "Pause après la douleur": "Break after the pain", "Quand vous voulez": "Whenever you like",
    "Appuyez sur Reprendre pour continuer en douceur.": "Press Resume to carry on gently.",
    "PAUSE": "BREAK",
    "Caméra (numéro)": "Camera (number)",
    "Modèle de suivi": "Tracking model", "Automatique": "Automatic", "Précis": "Accurate", "Rapide": "Fast",
    "Auto (rapide)": "Auto (fast)",
    # the error screen (Phase 8.3)
    "Un problème est survenu.": "Something went wrong.",
    "Vos résultats sont enregistrés. Fermez l'application puis relancez-la. Si cela recommence, montrez le "
    "journal à votre kiné.": "Your results are saved. Close the app and start it again. If it happens again, "
                             "show the log to your physio.",
    "Vos résultats n'ont pas pu être enregistrés. Fermez l'application puis relancez-la. Si cela recommence, "
    "montrez le journal à votre kiné.": "Your results could not be saved. Close the app and start it again. If "
                                        "it happens again, show the log to your physio.",
    "Ouvrir le dossier du journal": "Open the log folder",
    "Willy parle": "Willy talks", "Beaucoup": "A lot", "Normalement": "Normally", "Peu": "A little",
    "Exercice": "Exercise", "Les deux": "Both",
    "Cette semaine": "This week",
    "Première séance": "First session", "3 jours de suite": "3 days in a row",
    "Semaine complète": "Full week", "100 mouvements": "100 movements",
    "Plan du patient": "Patient's plan", "Écran et voix": "Screen and voice",
    "Grand texte": "Large text", "Contraste élevé": "High contrast", "Voix plus lente": "Slower voice",
    "Sous-titres toujours": "Subtitles always",
    # Body of the guide silhouette (Phase 11, src.physio_settings.SILHOUETTE_LABELS)
    "Corps de la silhouette": "Silhouette body", "Actuelle": "Current",
    "Nouvelle, femme": "New, woman", "Nouvelle, homme": "New, man",
    "Femme (Rose)": "Woman (Pink)", "Homme (Bleu)": "Man (Blue)",
    "Silhouette : Femme": "Silhouette: Woman", "Silhouette : Homme": "Silhouette: Man",
    # Guidance for the both-arm exercise (src.dashboard.BOTH_ARMS_TEXT)
    "Gardez les deux épaules et les deux coudes visibles, puis commencez.":
        "Keep both shoulders and both elbows in view, then start.",
    "Gardez les bras baissés": "Keep your arms down",
    "Replacez les deux épaules et les deux coudes dans l’image.": "Bring both shoulders and both elbows back into the picture.",
    "Montrez les coudes": "Show your elbows",
    "Vos épaules sont repérées. Vos deux coudes doivent aussi rester visibles.":
        "Your shoulders are found. Both elbows must stay in view too.",
    "Baissez les bras": "Lower your arms",
    "Levez les deux bras": "Raise both arms",
    "Montez doucement sur les côtés, en même temps, vers votre zone de mouvement.":
        "Raise them gently out to the sides, together, toward your movement zone.",
    "Ramenez doucement les bras au repos.": "Gently bring your arms back to rest.",
    "Levez doucement les deux bras sur les côtés pour commencer le mouvement.":
        "Gently raise both arms out to the sides to start the movement.",
    "Levez, maintenez, puis ramenez les bras au repos.": "Raise, hold, then bring your arms back to rest.",
    # Guidance for the arm raised forward, camera beside the patient (src.dashboard.FORWARD_TEXT)
    "Mettez-vous de profil, le bras travaillé vers la caméra. Un léger biais vers l'écran fonctionne.":
        "Turn side-on, working shoulder toward the camera. Angling slightly toward the screen works.",
    "Replacez votre épaule, votre coude et votre tête côté caméra dans l’image.":
        "Bring your shoulder, elbow and head on the camera's side back into view.",
    "Mettez-vous de profil, le bras travaillé du côté de la caméra. Choisissez votre bras, puis commencez.":
        "Stand side-on, your working arm nearest the camera. Choose your arm, then start.",
    "Replacez l’épaule, le coude et la hanche du côté de la caméra dans l’image.":
        "Bring the shoulder, elbow and hip on the camera's side back into the picture.",
    "Votre épaule est repérée. Le coude doit aussi rester visible.":
        "Your shoulder is found. Your elbow must stay in view too.",
    "Montez doucement devant vous, vers votre zone de mouvement.":
        "Raise it gently in front of you, toward your movement zone.",
    "Levez doucement le bras devant vous pour commencer le mouvement.":
        "Gently raise your arm in front of you to start the movement.",
    "Deux bras": "Both arms",
    "Montez les deux bras à la même hauteur": "Raise both arms to the same height",
    "Modèle rapide utilisé (ce PC est lent pour le modèle précis)":
        "Fast model in use (this PC is slow for the accurate model)",
    "Je me prépare…": "Getting ready…",
    "Démarrage de la caméra…": "Starting the camera…", "Chargement du suivi du mouvement…": "Loading movement tracking…",
    "Préparation de ma voix…": "Preparing my voice…",
    "Caméra déconnectée, reconnexion…": "Camera disconnected, reconnecting…",
    "L'export n'a pas pu être enregistré.": "The export could not be saved.",
    "REPOS": "REST",
    "PRÊT À REPRENDRE": "READY TO RESUME",
    "Appuyez sur Reprendre quand vous le souhaitez.": "Press Resume whenever you like.",
    "Le repos mesuré est proche de la cible : le plan garde ses valeurs. Baissez la cible minimale ou relevez le repos maximal.":
        "The measured rest is close to the target, so the plan keeps its values. Lower the target minimum or raise the rest maximum.",
    # Header and panels
    "Épaule / séance guidée": "Shoulder / guided session",
    "CAMÉRA": "CAMERA",
    "RÉPÉTITIONS": "REPETITIONS",
    "Comptées au retour au repos": "Counted back at rest",
    "Son indisponible. Suivez le texte.": "Sound unavailable. Follow the text.",
    "Repos": "Rest", "Lever": "Raise", "Maintenir": "Hold", "Redescendre": "Lower",
    "Certaines mesures de posture ne sont pas disponibles.": "Some posture measurements are not available.",
    "Mesures dans la zone prévue.": "Measurements within the planned zone.",
    "Suivez l’ajustement pour le prochain mouvement.": "Follow the adjustment for the next movement.",
    "Levez, maintenez, puis ramenez le bras au repos.": "Raise, hold, then bring your arm back to rest.",
    "Utilisez les commandes de la page pour mettre en pause ou terminer.": "Use the page controls to pause or finish.",
    "Prototype éducatif · Mesures estimées. Arrêtez en cas de douleur.":
        "Educational prototype · Estimated measurements. Stop if you feel pain.",
    # Guidance (title, body, status) from patient_guidance()
    "Installez-vous": "Get set up",
    "Gardez les deux épaules et le coude visibles. Choisissez votre bras, puis commencez.":
        "Keep both shoulders and your elbow in view. Choose your arm, then start.",
    "AVANT DE COMMENCER": "BEFORE YOU START",
    "En pause": "Paused",
    "Le comptage est arrêté. Reprenez quand vous voulez.": "Counting has stopped. Resume whenever you like.",
    "SÉANCE EN PAUSE": "SESSION PAUSED",
    "Séance terminée": "Session finished",
    "Consultez les mesures ou commencez une nouvelle séance.": "Check the measurements or start a new session.",
    "BILAN": "RESULTS",
    "Gardez le bras baissé": "Keep your arm down",
    "Restez au repos quelques instants pendant le réglage.": "Stay at rest for a few moments while I get set up.",
    "PRÉPARATION": "GETTING READY",
    "Ajustez le cadrage": "Adjust the framing",
    "Replacez les deux épaules et le coude du bras suivi dans l’image.":
        "Bring both shoulders and the tracked elbow back into the picture.",
    "SUIVI INTERROMPU": "TRACKING PAUSED",
    "Montrez le coude": "Show your elbow",
    "Vos épaules sont repérées. Le coude du bras suivi doit aussi rester visible.":
        "Your shoulders are found. The tracked elbow must stay visible too.",
    "CADRAGE": "FRAMING",
    "Baissez le bras": "Lower your arm",
    "Repartez de la position de repos.": "Start again from the resting position.",
    "POSITION DE DÉPART": "STARTING POSITION",
    "Ajustez doucement la position, sans forcer.": "Adjust your position gently, without forcing.",
    "AJUSTEMENT": "ADJUSTMENT",
    "Levez le bras": "Raise your arm",
    "Montez doucement sur le côté, vers votre zone de mouvement.": "Go up gently to the side, toward your movement zone.",
    "EN COURS": "IN PROGRESS",
    "Redescendez": "Lower your arm",
    "Ramenez doucement le bras au repos.": "Gently bring your arm back to rest.",
    "Maintenez": "Hold",
    "Gardez la position un instant, puis redescendez.": "Keep the position for a moment, then lower.",
    "Le mouvement sera compté au retour au repos.": "The movement counts when your arm is back at rest.",
    "À votre rythme": "At your own pace",
    "Levez doucement le bras sur le côté pour commencer le mouvement.": "Gently raise your arm to the side to start.",
    "Montez dans la zone": "Lift into target zone",
    "Montez doucement jusqu'à la zone verte sur la silhouette.": "Raise gently into the green slice on the silhouette.",
    "Levez doucement jusqu'à la zone verte sur la silhouette.": "Raise gently into the green slice on the silhouette.",
    "Zone atteinte ! Tenez": "Target reached! Hold",
    "Gardez le bras dans la zone colorée un court instant.": "Keep your arm inside the colored slice for a moment.",
    "Tenu ! Redescendez": "Hold done! Lower arm",
    "Ramenez le bras tout en bas pour compter le mouvement.": "Bring your arm all the way down to count the rep.",
    "Redescendez tout en bas": "Lower all the way down",
    "Revenez doucement au repos pour valider la répétition.": "Return smoothly to rest so the repetition counts.",
    "Montrez vos hanches pour valider chaque mouvement.": "Show your hips so every movement can be counted.",
    "CADRAGE SERRÉ": "TIGHT FRAMING",
    "Calibrage en cours": "Calibrating...",
    "Calibrage en cours, restez immobile : l'exercice démarre tout seul.": "Calibrating now, stay still: the exercise starts automatically.",
    "Restez immobile, bras baissé : l'exercice démarre tout seul.": "Stay still, arm down: exercise starts automatically.",
    "CALIBRAGE": "CALIBRATING",
    "CALIBRAGE · RESTEZ IMMOBILE": "CALIBRATING · STAY STILL",
    "Calibrage de votre posture…": "Calibrating your posture…",
    "Baissez le bras et restez immobile un instant.": "Lower your arm and stay still for a moment.",
    "Montrez vos deux épaules face à la caméra.": "Show both shoulders facing the camera.",
    "Restez de profil, bras baissé le long du corps.": "Stay side-on with your arm relaxed by your side.",
    "Bras baissé et détendu : l'exercice démarre tout seul.": "Arm relaxed down: exercise starts automatically.",
    "Montrez le haut du corps": "Show upper body",
    "Gardez la tête, les épaules et le coude visibles à l'écran.": "Keep your head, shoulders and elbow visible on screen.",
    "Gardez la tête, les épaules et le coude visibles pour valider.": "Keep your head, shoulders and elbow visible to validate.",
    "Visez la zone colorée": "Aim for colored slice",
    "Levez le bras jusque dans la zone cible, tenez, puis redescendez.": "Raise your arm into the target slice, hold briefly, then lower down.",
    "Reculez un peu : montrez épaules, hanches et coude pour valider la mesure.":
        "Step back slightly: show shoulders, hips and elbow to validate the measurement.",
    # Help panel
    "Comment faire": "How it works",
    "Willy, votre guide, reste à droite de l’écran et bouge avec vous.":
        "Willy, your guide, stays on the right of the screen and moves with you.",
    "Choisissez le bras suivi en haut de l’écran.": "Choose the tracked arm at the top of the screen.",
    "Vue caméra : « Silhouette » (touche G) montre où vous placer et le geste à suivre.":
        "Camera view: “Silhouette” (G key) shows where to stand and the movement to follow.",
    "Montrez les deux épaules et le coude du bras suivi.": "Show both shoulders and the elbow of the tracked arm.",
    "Commencez, puis gardez le bras baissé quelques instants.": "Start, then keep your arm down for a few moments.",
    "Suivez Willy et le texte : lever, maintenir, redescendre.": "Follow Willy and the text: raise, hold, lower.",
    "Faites une pause quand vous en avez besoin. Arrêtez en cas de douleur.":
        "Take a break whenever you need one. Stop if you feel pain.",
    "« Plein écran » (touche F) agrandit la caméra ; Échap pour revenir.":
        "“Full screen” (F key) enlarges the camera; Esc to come back.",
    # Buttons
    "Bras droit": "Right arm", "Bras gauche": "Left arm",
    "Son activé": "Sound on", "Son coupé": "Sound off", "Commencer": "Start", "Faire une pause": "Pause",
    "Reprendre": "Resume", "Nouvelle séance": "New session", "Terminer": "Finish", "Mon bilan": "My results",
    "Masquer les mesures": "Hide measurements",
    "Plein écran": "Full screen", "Écran normal": "Exit full screen",
    "Mesures": "Measurements", "Fermer l’aide": "Close help", "Aide": "Help", "Fermer": "Close",
    "Masquer la silhouette": "Hide silhouette", "Revoir la visite": "Replay the tour",
    # Silhouette
    "Placez-vous dans la silhouette": "Stand inside the silhouette",
    "Approchez-vous un peu": "Come a little closer",
    "Reculez un peu": "Step back a little",
    "Décalez-vous vers la droite": "Move to the right",
    "Décalez-vous vers la gauche": "Move to the left",
    "Baissez un peu la caméra": "Lower the camera a little",
    "Montez un peu la caméra": "Raise the camera a little",
    "Bonne position": "Good position",
    # Side silhouette (arm forward, camera beside the patient: src.silhouette.side_alignment)
    "Tournez-vous de côté": "Turn sideways", "Faites demi-tour": "Turn around",
    "Montrez l'épaule, le coude et la hanche": "Show your shoulder, elbow and hip",
    "Approchez-vous de la caméra": "Come closer to the camera",
    "Éloignez-vous de la caméra": "Move away from the camera",
    "Avancez d'un pas": "Take a step forward", "Reculez d'un pas": "Take a step back",
    "Levez": "Raise",
    # Guided 3D Program & Preview
    "Programme guidé (2 ex.)": "Guided program (2 ex.)",
    "Programme 3D (2 ex.)": "3D Program (2 ex.)",
    "Vue de face · Assis ou debout": "Front view · Sitting or standing",
    "Vue de face · Les deux bras": "Front view · Both arms",
    "Profil · Épaule DROITE vers la caméra": "Side view · RIGHT shoulder toward camera",
    "Profil · Épaule GAUCHE vers la caméra": "Side view · LEFT shoulder toward camera",
    "Épaule DROITE face caméra (regardez à gauche), assis ou debout.":
        "Point your RIGHT shoulder at the camera (look left), seated or standing.",
    "Épaule GAUCHE face caméra (regardez à droite), assis ou debout.":
        "Point your LEFT shoulder at the camera (look right), seated or standing.",
    "Gardez épaule, coude et tête visibles ; levez devant dans la zone verte.":
        "Keep shoulder, elbow and head visible; raise forward into the green slice.",
    "Vue de profil · Côté travaillé face caméra": "Side view · Working arm toward camera",
    "Levez le bras sur le côté jusque dans la zone verte, maintenez, puis redescendez.":
        "Raise your arm sideways into the green slice, hold briefly, then lower down.",
    "Placez vos deux épaules et vos deux coudes dans l'image.":
        "Keep both shoulders and both elbows visible in the picture.",
    "Montez les deux bras ensemble à la même hauteur jusque dans les zones vertes.":
        "Raise both arms together to the same height into the green slices.",
    "Tournez-vous de côté avec l'épaule, le coude et la hanche du bras travaillé visibles.":
        "Turn side-on with your working shoulder, elbow and hip visible.",
    "Levez le bras droit devant vous jusqu'à la zone verte, maintenez, puis redescendez.":
        "Raise your arm straight forward into the green slice, hold briefly, then lower down.",
    "01 Repos": "01 Rest",
    "02 Lever": "02 Raise",
    "03 Maintenir": "03 Hold",
    "04 Redescendre": "04 Lower",
    "Répétitions à faire": "Repetitions to do",
    "Bras : Droit": "Arm: Right",
    "Bras : Gauche": "Arm: Left",
    "✓ Inclure « Les deux bras »": "✓ Include “Both arms”",
    "+ Ajouter « Les deux bras »": "+ Add “Both arms”",
    "Regardez le modèle 3D, choisissez vos répétitions puis cliquez sur « J'ai compris »." :
        "Watch the 3D model, choose your repetitions, then click “I understand”.",
    "Première séance · Maintenez 1 s à votre maximum pour l'enregistrer":
        "First session · Hold 1 s at your max to record it",
    "Record précédent": "Previous best",
    "Levez à votre rythme": "Raise at your own pace",
    "Montez sans douleur puis maintenez un instant à votre maximum.":
        "Raise comfortably and hold briefly at your maximum.",
    "Enregistré ! Redescendez": "Recorded! Lower down",
    "Maximum enregistré : redescendez doucement jusqu’au repos.":
        "Maximum recorded: lower smoothly back to rest.",
    "Maintenez un instant": "Hold steady",
    "Gardez le bras immobile pour enregistrer votre maximum.":
        "Hold still briefly to record your maximum.",
    "Votre maximum du jour": "Today's maximum",
    "Levez sans douleur jusqu'à votre maximum, tenez 1 s, puis redescendez.":
        "Raise to your pain-free max, hold 1 s to record, then lower down.",
    "J'ai compris — Commencer": "I understand — Start",
    "Prêt — Exercice suivant": "Ready — Next exercise",
    "Passer cet exercice": "Skip this exercise",
    "Prototype éducatif · Arrêtez l'exercice en cas de douleur.":
        "Educational prototype · Stop exercising if you feel pain.",
}

_PATTERNS = [
    (re.compile(r"^Répétition (\d+) comptée\.$"), r"Repetition \1 counted."),
    (re.compile(r"^(\d+) répétitions comptées\. (\d+) avec des mesures complètes\.$"),
     r"\1 repetitions counted. \2 with complete measurements."),
    (re.compile(r"^Bras : (.*?)   ·   Tronc : (.*?)   ·   Épaule : (.*?)   ·   Coude : (.*)$"),
     r"Arm: \1   ·   Trunk: \2   ·   Shoulder: \3   ·   Elbow: \4"),
    (re.compile(r"^Estimation depuis les épaules · Caméra (.*?) · Modèle (.*?) · (\d+) images/s$"),
     r"Estimated from the shoulders · Camera \1 · Model \2 · \3 fps"),
    (re.compile(r"^Angle depuis le tronc · Caméra (.*?) · Modèle (.*?) · (\d+) images/s$"),
     r"Angle from the trunk · Camera \1 · Model \2 · \3 fps"),
    (re.compile(r"^Angle depuis la verticale · Caméra (.*?) · Modèle (.*?) · (\d+) images/s$"),
     r"Angle from vertical · Camera \1 · Model \2 · \3 fps"),
    (re.compile(r"^Reprise possible dans (\d+) s\. Relâchez l'épaule et respirez\.$"),
     r"You can resume in \1 s. Relax your shoulder and breathe."),
    (re.compile(r"^Série (\d+)/(\d+)$"), r"Set \1/\2"),
    (re.compile(r"^Caméra n° (\d+) introuvable\.$"), r"Camera number \1 not found."),
    (re.compile(r"^Conseil : (.*)$"), r"Tip: \1"),
    (re.compile(r"^Douleur : (.*)$"), r"Pain: \1"),
    (re.compile(r"^(\d+) jour\(s\) d'affilée$"), r"\1 day(s) in a row"),
    (re.compile(r"^Fichiers enregistrés dans (.*)$"), r"Files saved in \1"),
    (re.compile(r"^SÉRIE (\d+)/(\d+)$"), r"SET \1/\2"),
    (re.compile(r"^Trop d'essais\. Réessayez dans (\d+) s\.$"), r"Too many tries. Try again in \1 s."),
    (re.compile(r"^Angle de repos mesuré : (.*)$"), r"Measured resting angle: \1"),
    (re.compile(r"^Cible (\d+°–\d+°)$"), r"Target \1"),
    (re.compile(r"^Cible (\d+°–\d+°) · (\d+°)$"), r"Target \1 · \2"),
    (re.compile(r"^Mesuré le (.*)$"), r"Measured on \1"),
    (re.compile(r"^Modèle « (.*) » non installé\.$"), r"Model “\1” is not installed."),
    (re.compile(r"^(\d+(?:[.,]\d+)?) (s|min)$"), r"\1 \2"),
    (re.compile(r"^(\d+(?:[.,]\d+)?)/10$"), r"\1/10"),
    (re.compile(r"^Bras (droit|gauche) · Son (activé|coupé)$"),
     lambda m: f"{'Right' if m.group(1) == 'droit' else 'Left'} arm · Sound {'on' if m.group(2) == 'activé' else 'off'}"),
    (re.compile(r"^Deux bras · Son (activé|coupé)$"),
     lambda m: f"Both arms · Sound {'on' if m.group(1) == 'activé' else 'off'}"),
    (re.compile(r"^Démonstration 3D · (.*)$"),
     lambda m: f"3D Demonstration · {tr(m.group(1), 'en')}"),
    (re.compile(r"^Bravo pour l'exercice (\d+) ! Prêt pour celui-ci \?$"),
     r"Great job on exercise \1! Ready for this one?"),
    (re.compile(r"^Record précédent : (\d+°) · Objectif : aller un peu plus haut$"),
     r"Previous best: \1 · Goal: go a little higher"),
    (re.compile(r"^Nouveau record : \+(\d+°) \(vs (\d+°)\)$"),
     r"New best: +\1 (vs \2)"),
    (re.compile(r"^Séance précédente : (\d+°)$"),
     r"Previous session: \1"),
    (re.compile(r"^Préc\. (\d+°)$"), r"Prev \1"),
    (re.compile(r"^Préc\. (\d+°) · (\d+°) \(\+(\d+°)\)$"), r"Prev \1 · \2 (+\3)"),
    (re.compile(r"^Préc\. (\d+°) · (\d+°)$"), r"Prev \1 · \2"),
    (re.compile(r"^Max (\d+°) · (\d+°)$"), r"Best \1 · \2"),
    (re.compile(r"^Max séance (\d+°)$"), r"Session best \1"),
]


def tr(text, language="fr"):
    """The text in the patient's language (French text is returned unchanged)."""
    if language != "en" or not text:
        return text
    text = str(text)
    if text in EN:
        return EN[text]
    for pattern, replacement in _PATTERNS:
        if pattern.match(text):
            return pattern.sub(replacement, text)
    return text


# Words for the buttons and screens added with Willy's tour, by language.
UI = {
    "next": ("Next", "Suivant"),
    "skip": ("Skip", "Passer"),
    "start_tour": ("Full tour", "Visite complète"),
    "express_tour": ("Express tour", "Visite express"),
    "back": ("Back", "Retour"),
    "understand": ("I understand", "J'ai compris"),
    "watch_again": ("Watch again", "Revoir"),
    "start": ("Start", "Commencer"),
    "replay_tour": ("Replay the tour", "Revoir la visite"),
    "pause_sample": ("Pause", "Faire une pause"),
    "name_hint": ("Type your first name, then press Enter", "Tapez votre prénom, puis Entrée"),
    "ok": ("OK", "OK"),
    "sex_male": ("Man (Blue)", "Homme (Bleu)"),
    "sex_female": ("Woman (Pink)", "Femme (Rose)"),
    "tagline": ("Your shoulder exercise, guided by Willy", "Votre exercice d'épaule, guidé par Willy"),
}


def ui(key, language="fr"):
    english, french = UI[key]
    return english if language == "en" else french
