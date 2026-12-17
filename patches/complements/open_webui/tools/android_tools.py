"""OpenWebUI Android — outils et helpers AJOUTÉS (hors amont).

Audit de divergence 2026-11-09 : pour rester au plus proche de l'origine
Open WebUI, tout le code AJOUTÉ par le portage vit dans ce module —
tools/builtin.py se contente de l'importer. Les corrections de COMPORTEMENT
des outils amont, elles, restent greffées dans builtin.py et sont justifiées
une à une dans journal.md.

Contenu : delete_note/delete_skill/delete_tool (P29),
delete_file/list_tools (P58/P59), _probe_fetch_url (P33), _pyodide_packages
(P46), _uploads_pour_sable (P51), SANDBOX_NET_BOOTSTRAP (P52).
"""
from __future__ import annotations

import asyncio
import logging

from fastapi import Request

from open_webui.utils.json_codec import JSONCodec

log = logging.getLogger(__name__)


async def delete_note(
    note_id: str,
    __request__: Request = None,
    __user__: dict = None,
) -> str:
    """
    Delete a note permanently (irreversible).

    :param note_id: id of the note to delete
    :return: JSON confirmation of the deletion
    """
    try:
        from open_webui.models.notes import Notes

        note = await Notes.get_note_by_id(note_id)
        if note is None:
            return JSONCodec.dumps({'error': f'Note introuvable : {note_id}'})
        user = __user__ or {}
        if user.get('role') != 'admin' and getattr(note, 'user_id', None) not in (None, user.get('id')):
            return JSONCodec.dumps({'error': 'Accès refusé'})
        ok = await Notes.delete_note_by_id(note_id)
        return JSONCodec.dumps(
            {'status': 'supprimée' if ok else 'erreur', 'id': note_id}, ensure_ascii=False)
    except Exception as e:
        log.exception(f'delete_note error: {e}')
        return JSONCodec.dumps({'error': str(e)})


async def delete_skill(
    skill_id: str,
    __request__: Request = None,
    __user__: dict = None,
) -> str:
    """
    Delete a private skill permanently (irreversible).

    :param skill_id: id of the skill to delete
    :return: JSON confirmation of the deletion
    """
    try:
        from open_webui.models.skills import Skills

        skill = await Skills.get_skill_by_id(skill_id)
        if skill is None:
            return JSONCodec.dumps({'error': f'Skill introuvable : {skill_id}'})
        user = __user__ or {}
        if user.get('role') != 'admin' and getattr(skill, 'user_id', None) not in (None, user.get('id')):
            return JSONCodec.dumps({'error': 'Accès refusé'})
        ok = await Skills.delete_skill_by_id(skill_id)
        return JSONCodec.dumps(
            {'status': 'supprimé' if ok else 'erreur', 'id': skill_id}, ensure_ascii=False)
    except Exception as e:
        log.exception(f'delete_skill error: {e}')
        return JSONCodec.dumps({'error': str(e)})


async def delete_tool(
    tool_id: str,
    __request__: Request = None,
    __user__: dict = None,
) -> str:
    """
    Delete a custom tool permanently, freeing its id (irreversible).

    :param tool_id: id of the tool to delete
    :return: JSON confirmation of the deletion
    """
    try:
        from open_webui.models.tools import Tools

        tool = await Tools.get_tool_by_id(tool_id)
        if tool is None:
            return JSONCodec.dumps({'error': f'Outil introuvable : {tool_id}'})
        user = __user__ or {}
        if user.get('role') != 'admin' and getattr(tool, 'user_id', None) not in (None, user.get('id')):
            return JSONCodec.dumps({'error': 'Accès refusé'})
        await Tools.delete_tool_by_id(tool_id)
        return JSONCodec.dumps(
            {'status': 'supprimé', 'id': tool_id}, ensure_ascii=False)
    except Exception as e:
        log.exception(f'delete_tool error: {e}')
        return JSONCodec.dumps({'error': str(e)})

async def list_files(
    query: Optional[str] = None,
    __request__: Request = None,
    __user__: dict = None,
) -> str:
    """
    List the user's stored files (uploads, chat files, knowledge files) with their file_id —
    the missing companion of delete_file: without it, residual files cannot be found.

    :param query: Optional substring filter on file names (case-insensitive)
    :return: JSON list of files with id, filename, size, updated_at
    """
    try:
        from open_webui.models.files import Files

        user = __user__ or {}
        uid = user.get('id') or ''
        if not uid:
            return JSONCodec.dumps([])
        # P126 : la reference est le filesystem de l'utilisateur COURANT —
        # pas de privilege admin (les autres comptes restent invisibles) et
        # plus de plafond de 200 : on pagine jusqu'a epuisement (garde-fou
        # 10 000 fichiers). C'est cet outil qui fait foi pour l'explorateur.
        out = []
        q = (query or '').strip().lower()
        taille_page = 200
        for _page in range(50):
            lot = await Files.get_file_list(user_id=uid, skip=_page * taille_page, limit=taille_page)
            rang = list(lot.items) if lot else []
            for f in rang:
                if q and q not in (f.filename or '').lower():
                    continue
                meta = getattr(f, 'meta', None)
                _cle = meta.get if isinstance(meta, dict) else lambda k, d=None: getattr(meta, k, d)
                out.append({
                    'id': f.id,
                    'filename': f.filename,
                    'name': str(_cle('name') or '') or None,
                    'size': _cle('size'),
                    'updated_at': f.updated_at,
                })
            if len(rang) < taille_page:
                break
        return JSONCodec.dumps(out, ensure_ascii=False)
    except Exception as e:
        log.exception(f'list_files error: {e}')
        return JSONCodec.dumps({'error': str(e)})


async def delete_file(
    file_id: str,
    __request__: Request = None,
    __user__: dict = None,
) -> str:
    """
    Delete a file permanently by file_id (uploads, chat files, knowledge files) — irreversible.

    :param file_id: id of the file to delete
    :return: JSON confirmation of the deletion
    """
    try:
        from open_webui.models.files import Files

        # P123 : accepter aussi /mnt/uploads/<nom> — un chemin du bac a sable
        # n'est pas un identifiant, mais il resout vers le file_id ACL-verifie.
        if file_id.startswith('/mnt/uploads/'):
            import os as _os
            _nom = _os.path.basename(file_id)
            uid = (__user__ or {}).get('id')
            _propres = await Files.get_files_by_user_id(uid) if uid else []
            if (__user__ or {}).get('role') == 'admin':
                _propres = await Files.get_files()
            _trouve = next((x for x in _propres if x.filename == _nom or
                            str((x.meta or {}).get('name') or '') == _nom), None)
            if _trouve is None:
                return JSONCodec.dumps(
                    {'error': 'Fichier introuvable ou non autorisé', 'exists': False},
                    ensure_ascii=False)
            file_id = _trouve.id

        f = await Files.get_file_by_id(file_id)
        if f is None:
            return JSONCodec.dumps({'error': f'Fichier introuvable : {file_id}'})
        user = __user__ or {}
        if user.get('role') != 'admin' and getattr(f, 'user_id', None) not in (None, user.get('id')):
            return JSONCodec.dumps({'error': 'Accès refusé'})
        try:
            from open_webui.storage.provider import Storage
            await asyncio.to_thread(Storage.delete_file, f.path)
        except Exception:
            pass
        try:
            from open_webui.retrieval.vector.async_client import ASYNC_VECTOR_DB_CLIENT
            await ASYNC_VECTOR_DB_CLIENT.delete(collection_name=f'file-{f.id}')
        except Exception:
            pass
        await Files.delete_file_by_id(f.id)
        return JSONCodec.dumps({'status': 'supprimé', 'id': f.id}, ensure_ascii=False)
    except Exception as e:
        log.exception(f'delete_file error: {e}')
        return JSONCodec.dumps({'error': str(e)})


async def list_tools(
    __request__: Request = None,
    __user__: dict = None,
) -> str:
    """
    List workspace tools and the functions they expose — to verify a creation or a deletion.

    :return: JSON list of tools with id, name, and exposed public function names (private names starting with _ are hidden)
    """
    try:
        import re as _re
        from open_webui.models.tools import Tools

        out = []
        for t in await Tools.get_tools():
            contenu = getattr(t, 'content', '') or ''
            fns = sorted(set(n for n in _re.findall(r'^\s*(?:async )?def ([A-Za-z_]\w*)\s*\(', contenu, _re.M) if not n.startswith('_')))
            out.append({'id': t.id, 'name': t.name, 'functions': fns})
        return JSONCodec.dumps(out, ensure_ascii=False)
    except Exception as e:
        log.exception(f'list_tools error: {e}')
        return JSONCodec.dumps({'error': str(e)})

def _probe_fetch_url(url: str, verify_ssl: bool = True, max_hops: int = 5):
    """P33 — sonde HTTP légère qui renvoie (statut final, URL finale, chaîne de
    redirections). Les redirections sont suivies saut par saut avec ré-validation
    SSRF (validate_url) — jamais de contournement de la garde anti-SSRF."""
    from urllib.parse import urljoin
    from open_webui.retrieval.web.utils import (
        WEB_LOADER_HEADERS, validate_url, get_ssrf_safe_requests_session,
    )

    chaine = [url]
    courante = url
    statut = 0
    for _ in range(max_hops):
        try:
            validate_url(courante)
            session = get_ssrf_safe_requests_session()
            session.headers = WEB_LOADER_HEADERS
            session.verify = True if verify_ssl is None else verify_ssl
            r = session.get(courante, stream=True, timeout=30, allow_redirects=False)
        except Exception as exc:
            return 0, courante, chaine + [f'ERREUR: {exc}']
        statut = r.status_code
        loc = r.headers.get('Location')
        r.close()
        if statut in (301, 302, 303, 307, 308) and loc:
            courante = urljoin(courante, loc)
            chaine.append(courante)
            continue
        return statut, courante, chaine
    return statut, courante, chaine + ['ERREUR: trop de redirections']

def _pyodide_packages(code: str) -> list:
    """P46a — paquets Pyodide à installer avant exécution. Détection par
    simple PRÉSENCE du nom du module dans le code (import littéral, boucle,
    importlib, littéral de chaîne — peu importe le style), pour être
    insensible à la façon d'importer. P122 : table dressée depuis les
    `imports` du pyodide-lock livré — les 56 wheels et leurs alias
    (httpx, sniffio, anyio, distro, openai, pydantic, black…) sont couverts.
    Aucune installation hors ligne non présente dans l'APK."""
    noms = {
        'PIL': 'pillow', 'annotated_types': 'annotated-types',
        'annotated-types': 'annotated-types', 'anyio': 'anyio',
        'black': 'black', 'bs4': 'beautifulsoup4', 'certifi': 'certifi',
        'charset_normalizer': 'charset-normalizer', 'click': 'click',
        'contourpy': 'contourpy', 'cycler': 'cycler', 'dateutil': 'python-dateutil',
        'distro': 'distro', 'docx': 'python-docx', 'et_xmlfile': 'et-xmlfile',
        'fitz': 'pymupdf', 'fontTools': 'fonttools', 'httpx': 'httpx',
        'idna': 'idna', 'isympy': 'sympy', 'jiter': 'jiter', 'joblib': 'joblib',
        'kiwisolver': 'kiwisolver', 'lxml': 'lxml', 'matplotlib': 'matplotlib',
        'micropip': 'micropip', 'mpl_toolkits': 'matplotlib', 'mpmath': 'mpmath',
        'mypy_extensions': 'mypy-extensions', 'mypy-extensions': 'mypy-extensions',
        'numpy': 'numpy', 'openai': 'openai', 'openpyxl': 'openpyxl',
        'packaging': 'packaging', 'pandas': 'pandas', 'pathspec': 'pathspec',
        'patsy': 'patsy', 'platformdirs': 'platformdirs', 'pptx': 'python-pptx',
        'pydantic': 'pydantic', 'pydantic_core': 'pydantic-core',
        'pydantic-core': 'pydantic-core', 'pylab': 'matplotlib',
        'pymupdf': 'pymupdf', 'pyparsing': 'pyparsing',
        'pyyaml': 'pyyaml', 'yaml': 'pyyaml', '_yaml': 'pyyaml',
        'python_docx': 'python-docx', 'python_pptx': 'python-pptx',
        'pytokens': 'pytokens', 'pytz': 'pytz', 'regex': 'regex',
        'requests': 'requests', 'scipy': 'scipy', 'seaborn': 'seaborn',
        'six': 'six', 'sklearn': 'scikit-learn', 'sniffio': 'sniffio',
        'soupsieve': 'soupsieve', 'statsmodels': 'statsmodels', 'sympy': 'sympy',
        'threadpoolctl': 'threadpoolctl', 'tiktoken': 'tiktoken',
        'tiktoken_ext': 'tiktoken', 'typing_extensions': 'typing-extensions',
        'typing-inspection': 'typing-inspection',
        'typing_inspection': 'typing-inspection', 'urllib3': 'urllib3',
        'xlsxwriter': 'xlsxwriter',
    }
    texte = code or ''
    import re as _re
    trouves = set()
    for nom, paquet in noms.items():
        if _re.search(r'\b' + _re.escape(nom) + r'\b', texte):
            trouves.add(paquet)
    return sorted(trouves)

async def _uploads_pour_sable(code: str = '', user_id: str = None, max_par: int = 8 * 1024 * 1024, max_total: int = 256 * 1024) -> list:
    """P51/P77 — alignement des deux magasins : le dossier uploads de l'app est
    injecté dans le /mnt/uploads du bac à sable (les fichiers déjà injectés y
    PERSISTENT via IndexedDB).
    P77 : seuls les fichiers CITÉS dans le code partent systématiquement ; les
    petits fichiers (≤ 64 Ko, budget 256 Ko) suivent pour la découvrabilité —
    au-delà, rien ne part : l'expédition totale faisait de CHAQUE appel un
    transfert de mégaoctets (print('hello') mettait des secondes).
    P120 : filtrage par utilisateur — seuls ses propres fichiers (enregistrés
    en base avec son user_id) partent dans son bac à sable."""
    if not user_id:
        return []
    from open_webui.config import UPLOAD_DIR as _UD
    from open_webui.models.files import Files as _Files

    try:
        propres = await _Files.get_files_by_user_id(user_id)
    except Exception:
        return []
    permis = {f.filename for f in propres}

    texte = code or ''
    sortie = []
    total = 0
    try:
        for ent in (sorted(_UD.iterdir()) if _UD.is_dir() else []):
            if not ent.is_file() or ent.name not in permis:
                continue
            taille = ent.stat().st_size
            if taille > max_par:
                continue
            mentionne = ent.name in texte or ent.stem in texte
            if not mentionne and (taille > 64 * 1024 or total + taille > max_total):
                continue
            sortie.append({'name': ent.name, 'data': ent.read_bytes()})
            total += taille
    except Exception:
        pass
    return sortie

async def appel_avec_reprise(event_call, payload, tentatives: int = 16, pause: float = 10.0):
    """P95 — appel événementiel avec reprise après « Client session disconnected ».
    Cause prouvée : la WebView gelée en arrière-plan fige le heartbeat ; le
    réaper (120 s) ferme la session et l'appel échoue alors que le code n'avait
    même pas tourné. Au lieu d'échouer, on réessaie jusqu'au retour du client
    (le socket se reconnecte dès que l'application revient au premier plan) ;
    la fenêtre globale reste bornée par l'appelant (wait_for 320 s)."""
    out = None
    for i in range(max(1, tentatives)):
        journal_exec_ligne("P97 event_call essai %s/%s" % (i + 1, tentatives))
        out = await event_call(payload)
        journal_exec_ligne("P97 essai %s -> %s" % (i + 1, (out or {}).get('error', 'ok') if isinstance(out, dict) else '?'))
        err = out.get('error') if isinstance(out, dict) else None
        if err and 'Client session disconnected' in err and i < tentatives - 1:
            await asyncio.sleep(pause)
            continue
        break
    if isinstance(out, dict) and out.get('error') and 'Client session disconnected' in out['error']:
        out = {**out, 'error': (
            'Client session disconnected — application restée en arrière-plan '
            'trop longtemps : rouvrez l application puis relancez (le code '
            'n a pas été exécuté).')}
    return out

def journal_exec_ligne(msg) -> None:
    """P96 — trace d'exécution (entrée, timeout, erreur) dans exec.log.
    Ne lève JAMAIS : le journal ne doit pas casser l'outil."""
    try:
        from open_webui.android_logs import journal_exec
        journal_exec(str(msg))
    except Exception:
        pass


async def remonte_fichiers_sable(output, user_id=None) -> list:
    """P41/P108 — remontée des fichiers écrits dans /mnt/uploads : chaque
    fichier produit est STOCKÉ via le fournisseur de stockage et ENREGISTRÉ
    dans la base (visible au gestionnaire /fm, à display_file et à l'API
    fichiers) — P108 : l'écriture seule sur disque laissait le fichier
    invisible au gestionnaire. Retourne [{name, file_id}] pour chaque
    fichier produit ; le file_id est celui de la ligne appartenant à
    l'utilisateur courant (ACL Open WebUI). Ne lève pas sur un fichier
    invalide."""
    import asyncio as _aio
    import base64 as _b64
    import io as _io
    import uuid as _uuid
    from open_webui.config import UPLOAD_DIR as _UD
    from open_webui.models.files import FileForm, Files
    from open_webui.storage.provider import Storage

    produits = []
    if not isinstance(output, dict):
        return produits
    # P120 : pas de doublon en base — un fichier déjà enregistré pour cet
    # utilisateur avec le même nom et la même taille est réutilisé (son
    # file_id est renvoyé au modèle, qui peut l'utiliser avec display_file).
    deja = {}
    if user_id:
        try:
            for _connu in await Files.get_files_by_user_id(user_id):
                # P124 : indexer les DEUX noms (affiché et stocké) — un fichier
                # injecté dans le sable porte le nom stocké <uuid>_<nom>.
                for _cle in (_connu.filename,
                             str((_connu.meta or {}).get('name') or '')):
                    if _cle:
                        deja[_cle] = _connu
        except Exception:
            deja = {}
    journal_exec_ligne("P124 fichiers sortie recus=%s" % len(output.get('files') or []))
    for _f in (output.get('files') or []):
        try:
            import os as _os2
            _nom = _os2.path.basename(str(_f.get('name') or ''))
            _don = _f.get('data')
            if not _nom or not _don:
                continue
            _brut = _b64.b64decode(_don)
            _ancien = deja.get(_nom)
            if _ancien is not None:
                # P125 : comparer le CONTENU, pas la taille méta. Un fichier
                # écrasé à taille égale doit obtenir un nouveau file_id —
                # sinon le navigateur afficherait l'ancien contenu.
                _identique = False
                try:
                    with open(Storage.get_file(_ancien.path), 'rb') as _fh:
                        _identique = _fh.read() == _brut
                except Exception:
                    _identique = False
                if _identique:
                    produits.append({'name': _nom, 'file_id': _ancien.id})
                    continue
            # P124 : la BASE fait foi. L'ancien garde-fou « fichier déjà sur
            # disque » sautait un fichier réellement produit quand un ancien
            # fichier non enregistré portait le même nom — d'où l'absence de
            # list_files. Les fichiers d'entrée sont déjà exclus par la base.
            _id = str(_uuid.uuid4())
            _tronc, _point, _ext = _nom.rpartition('.')
            _base = ''.join(c if (c.isalnum() or c in '-_. ') else '_'
                           for c in (_tronc or _nom))[:80] or 'fichier'
            _stocke = f'{_id}_{_base}' + (f'.{_ext}' if _point else '')
            _type = ('image/png' if _ext.lower() == 'png' else
                     'image/jpeg' if _ext.lower() in ('jpg', 'jpeg') else
                     'text/csv' if _ext.lower() == 'csv' else
                     'application/pdf' if _ext.lower() == 'pdf' else
                     'application/octet-stream')
            _, _chemin = await _aio.to_thread(
                Storage.upload_file, _io.BytesIO(_brut), _stocke,
                {'OpenWebUI-File-Id': _id})
            await Files.insert_new_file(
                user_id or '',
                FileForm(id=_id, filename=_stocke, path=_chemin, data={},
                         meta={'name': _nom, 'content_type': _type,
                               'size': len(_brut)}),
            )
            produits.append({'name': _nom, 'file_id': _id})
        except Exception as _exc:
            # P126 : ne plus avaler l'echec. Sans cette trace, un fichier ecrit
            # dans le sable disparait de l'explorateur ET de /fm sans explication.
            journal_exec_ligne("P126 echec enregistrement %s: %s: %s" % (
                _nom, type(_exc).__name__, _exc))
    journal_exec_ligne("P124/P125 fichiers enregistres=%s" % len(produits))
    return produits


def journal_exec_appel(engine, response, delai_exec, stdout, stderr, fichiers_sortie, echec) -> None:
    """P94 — journalise une exécution execute_code (statut, tailles, extrait
    stderr sur échec) dans data/logs/exec.log (consultable/téléchargeable dans
    /fm → Journaux). Ne lève JAMAIS : le journal ne doit pas casser l'outil."""
    try:
        from open_webui.android_logs import journal_exec
        _r = "%s %s delai=%ss out=%sB err=%sB files=%s" % (
            engine, response.get("status"), delai_exec,
            len(stdout or ""), len(stderr or ""), len(fichiers_sortie or []))
        if echec:
            _r += " | " + (stderr or "").strip()[-1500:]
        journal_exec(_r)
    except Exception:
        pass


def journal_exec_exception(e) -> None:
    """P94 — journalise une exception execute_code (nom + message)."""
    try:
        from open_webui.android_logs import journal_exec
        journal_exec("EXCEPTION %s: %s" % (type(e).__name__, e))
    except Exception:
        pass

SANDBOX_NET_BOOTSTRAP = "\n# --- P52/P88 : réseau du bac à sable ---\ntry:\n    network_available\nexcept NameError:\n    network_available = None  # renseigné par une sonde JS bornée (AbortSignal)\ntry:\n    _sock_indispo\nexcept NameError:\n    import socket as _sock\n\n    def _sock_indispo(*a, **k):\n        raise OSError('pas de TCP dans le bac à sable (wasm) : utilisez urllib/requests en HTTP')\n    _sock.create_connection = _sock_indispo\n    _sock.socket = _sock_indispo\n# --- fin P52/P88 ---\n"


async def run_program_local(source: str, call_tool, timeout: float | None = None):
    """P216 — exécute un programme d'outils SANS le sandbox Monty (Android).

    Monty (runtime Rust) n'est pas embarqué dans l'APK. Ce repli compile le
    programme (préambule `tools = {...}` + code) dans une fonction async, avec
    des builtins restreints (pas d'`open`, imports limités à la liste du
    docstring), `print` redirigé vers la sortie, et un plafond de 1000 appels
    d'outils. L'await et le `return` de premier niveau sont supportés (corps de
    la fonction async). Retourne ``(output, result)``.
    """
    import builtins as _builtins
    import textwrap

    output = {'stdout': [], 'stderr': []}

    def _print(*args, sep=' ', end='\n', file=None, flush=False):
        text = sep.join(str(a) for a in args) + end
        if file is None or file is getattr(_builtins, 'stdout', None):
            output['stdout'].append(text)
        else:
            output['stderr'].append(text)

    allowed = {
        'asyncio', 'json', 're', 'math', 'collections', 'itertools', 'datetime',
    }
    _real_import = _builtins.__import__

    def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
        root = (name or '').split('.')[0]
        if root not in allowed:
            raise ImportError("Module %r is not available in a program" % name)
        return _real_import(name, globals, locals, fromlist, level)

    safe_names = (
        'abs', 'all', 'any', 'bool', 'bytes', 'chr', 'dict', 'divmod',
        'enumerate', 'filter', 'float', 'format', 'frozenset', 'hash', 'hex',
        'int', 'isinstance', 'issubclass', 'iter', 'len', 'list', 'map', 'max',
        'min', 'next', 'oct', 'ord', 'pow', 'range', 'repr', 'reversed',
        'round', 'set', 'slice', 'sorted', 'str', 'sum', 'tuple', 'type', 'zip',
        'Exception', 'ValueError', 'TypeError', 'KeyError', 'IndexError',
        'RuntimeError', 'StopIteration', 'ZeroDivisionError', 'AttributeError',
        'True', 'False', 'None',
    )
    safe_builtins = {
        n: getattr(_builtins, n) for n in safe_names if hasattr(_builtins, n)
    }
    safe_builtins['print'] = _print
    safe_builtins['__import__'] = _safe_import

    count = {'n': 0}

    async def _guarded_call_tool(name, arguments=None):
        count['n'] += 1
        if count['n'] > 1000:
            raise RuntimeError('At most 1000 tool calls per program.')
        return await call_tool(name, arguments)

    ns = {
        '__name__': '__run_program__',
        '__builtins__': safe_builtins,
        'call_tool': _guarded_call_tool,
    }

    try:
        wrapped = 'async def __program__():\n' + textwrap.indent(source, '    ')
        exec(compile(wrapped, '<program>', 'exec'), ns)
        coro = ns['__program__']()
    except SyntaxError as e:
        output['stderr'].append('SyntaxError: %s' % e)
        return output, None
    except Exception as e:
        output['stderr'].append(str(e))
        return output, None

    result = None
    try:
        if timeout and timeout > 0:
            result = await asyncio.wait_for(coro, timeout=float(timeout))
        else:
            result = await coro
    except asyncio.TimeoutError:
        output['stderr'].append('Program timed out after %ss' % timeout)
    except Exception as e:
        output['stderr'].append(str(e))
    return output, result
