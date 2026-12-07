"""Validation P200 : lancement à froid sur Open WebUI + moteurs d'embedding.

Usage : .venv313/bin/python3 scripts/test_p200.py

Deux demandes utilisateur pour v0.0.83_beta :

1. une application fermée (balayée, tuée par le système) revient sur
   l'interface Open WebUI, jamais sur la dernière page /fm consultée ; seule
   la relance explicite « Redémarrer l'application » reprend la page courante
   (`resume_url`) — comportement P169 conservé pour ce seul cas ;
2. le mode d'embedding « Default (SentenceTransformers) » est retiré : aucune
   inférence locale n'existe dans l'APK (torch/sentence-transformers non
   embarqués, embeddings distants uniquement). Même traitement pour le rerank
   local, conformément à la décision P132 perdue à la reconstruction v2.
"""
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
print('=== P200 — lancement à froid + moteurs d\'embedding ===')

# 1. Retour à Open WebUI après fermeture de l'application.
java = (PROJ / 'app/src/main/java/org/openwebui/android/MainActivity.java').read_text(
    encoding='utf-8')
assert 'String retour = prefs.getString("resume_url", APP_URL);' in java, \
    'le lancement à froid ne repart pas sur Open WebUI'
assert 'prefs.edit().remove("resume_url").apply();' in java, \
    'la page de reprise n\'est pas consommée (elle vaudrait pour tous les lancements)'
assert 'putString("resume_url", courant)' in java, \
    'le redémarrage explicite ne mémorise pas la page courante'
assert 'putString("last_fm_url"' not in java and 'getString("last_fm_url"' not in java, \
    'la dernière page /fm est encore restaurée au lancement'
assert '.remove("last_fm_url")' in java, 'l\'ancienne clé /fm n\'est plus purgée'
print('OK  Java : fermeture -> Open WebUI ; relance explicite -> page courante')

# 2. Plus de mode d'embedding (ni de rerank) local par défaut.
docs = (PROJ / 'vendor/open-webui/src/lib/components/admin/Settings/Documents.svelte'
        ).read_text(encoding='utf-8')
assert 'Default (SentenceTransformers)' not in docs, \
    'le mode d\'embedding/rerank par défaut (local) est encore proposé'
assert 'sentence-transformers/all-MiniLM-L6-v2' not in docs, \
    'le mode par défaut réintroduit un modèle local à télécharger'
assert 'Aucune inférence d\'embedding locale' in docs, \
    'aucun avertissement quand aucun moteur d\'embedding n\'est choisi'
assert 'Le rerank local (sentence-transformers)' in docs, \
    'aucun avertissement pour le rerank local'
assert 'updateEmbeddingModel.label' not in docs, \
    'le bouton de téléchargement du modèle local (embedding) est encore présent'
print('OK  UI : plus de « Default (SentenceTransformers) » ni de téléchargement local')

patch = (PROJ / 'patches/frontend/08-Documents.svelte.patch').read_text(encoding='utf-8')
retraits = [l for l in patch.splitlines()
            if l.startswith('-') and 'Default (SentenceTransformers)' in l
            and not l.startswith('---')]
assert len(retraits) == 2, \
    f'attendu 2 retraits (embedding + rerank), trouvé {len(retraits)}'
assert patch.count('P200') >= 4, 'marqueurs P200 absents du patch livré'
print('OK  patch 08 : retrait versionné (embedding + rerank), marqueurs P200')

# Cohérence des versions : prerelease de la série.
gradle = (PROJ / 'app/build.gradle').read_text(encoding='utf-8')
assert 'file("${rootDir}/VERSION")' in gradle, 'versionName ne lit plus le fichier VERSION'
print('OK  version : lue dans le fichier VERSION (source unique)')

print('\nTous les cas P200 sont valides.')
