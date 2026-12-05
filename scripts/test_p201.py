"""Validation P201 : la console JS respecte l'arrêt de la journalisation.

Usage : .venv313/bin/python3 scripts/test_p201.py

Symptôme remonté : après avoir désactivé la journalisation, des lignes
apparaissaient encore parfois dans /fm → Journaux. Cause : la capture de la
console WebView (P135/P143) écrivait dans data/logs/exec.log directement
depuis Java, sans consulter le réglage OWUI_LOGS que le côté Python respecte.
Correctif : un helper Java relit OWUI_LOGS dans data/openwebui.env (défaut
« off », mêmes valeurs que android_logs._ecrire) et journalConsole s'arrête
immédiatement quand la journalisation est coupée.
"""
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P201 — journaux désactivés : plus aucune écriture console ===')

java = (PROJ / 'app/src/main/java/org/openwebui/android/MainActivity.java').read_text(
    encoding='utf-8')

# Le helper consulte bien le fichier de configuration persistant.
assert 'private boolean journauxFichierActifs()' in java, \
    'aucun helper de lecture du réglage OWUI_LOGS'
assert '"data/openwebui.env"' in java, \
    'le helper ne lit pas le fichier où /fm mémorise OWUI_LOGS'
assert 'envLogsActifs = false; // défaut « off », comme android_logs' in java, \
    'le défaut n’est pas « désactivé » (la journalisation serait active sans réglage)'
for valeur in ('"off"', '"non"', '"0"', '"false"', '"desactive"', '"aucun"'):
    assert valeur in java, f'valeur d’arrêt non reconnue : {valeur}'

# Le cache par date de modification évite de relire le fichier à chaque ligne
# tout en prenant en compte un basculement immédiat.
assert 'envLogsMtime' in java and 'env.lastModified()' in java, \
    'aucune invalidation du cache : un basculement ne serait pas immédiat'

# journalConsole doit s'arrêter AVANT d'ouvrir exec.log.
debut = java.index('private void journalConsole(String ligne) {')
corps = java[debut:debut + 600]
assert 'if (!journauxFichierActifs())' in corps, \
    'journalConsole n’appelle pas le contrôle du réglage'
assert corps.index('if (!journauxFichierActifs())') < corps.index('FileOutputStream'), \
    'le contrôle est fait après l’ouverture du fichier'

# Le côté Python continue de respecter le même réglage (aucune régression).
logs = (PROJ / 'src/open_webui/android_logs.py').read_text(encoding='utf-8')
assert "os.environ.get('OWUI_LOGS', 'off')" in logs, \
    'android_logs n’a plus « off » par défaut'
assert "'desactive', 'aucun'" in logs.replace('"', "'"), \
    'android_logs ne reconnaît plus les valeurs d’arrêt'

# Le message d’aide de l’onglet Journaux annonce toujours l’effet immédiat.
fm = (PROJ / 'src/open_webui/android_fm.py').read_text(encoding='utf-8')
assert "Effet IMMÉDIAT + mémorisé" in fm, \
    'le réglage n’est plus présenté comme immédiat et mémorisé'

print('OK  Java : console WebView bloquée quand OWUI_LOGS=off (défaut off)')
print('OK  Python : même réglage, mêmes valeurs d’arrêt')
print('\nTous les cas P201 sont valides.')
