"""searx.version_frozen — complément v2 déposé par scripts/apply_patches.sh (build sans git : Android).

searx/version.py exécute `git show` au démarrage ; sans binaire git, l'import
échoue (FileNotFoundError) et le thread SearXNG meurt. Ce module figé est le
mécanisme amont qui court-circuite les appels git.
"""
VERSION_STRING = "1.0.0+4101794"
VERSION_TAG = "1.0.0+4101794"
DOCKER_TAG = "1.0.0-4101794"
GIT_URL = "https://github.com/searxng/searxng"
GIT_BRANCH = "41017942909eb759cf3f0ed820d7b8001582ef0a"
