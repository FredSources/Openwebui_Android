// P215 — sélecteur de dossier natif Android pour « Upload directory ».
//
// La WebView Android ne gère ni `window.showDirectoryPicker()` (File System
// Access API) ni `<input type="file" webkitdirectory>` (le sélecteur ouvert est
// celui des fichiers, sans arborescence). Le pont `AndroidSystem.pickDirectory`
// ouvre le sélecteur de dossier SAF (ACTION_OPEN_DOCUMENT_TREE), parcourt
// l'arbre et renvoie les fichiers (chemin relatif + contenu base64) via
// `window.__androidPickDirectory`.
//
// Retour : `undefined` hors Android (l'appelant garde son repli navigateur),
// `null` si l'utilisateur annule, sinon la liste des entrées.

export type AndroidDirectoryEntry = { path: string; filename: string; file: File };

type RawEntry = { path?: string; name?: string; mime?: string; data?: string };
type RawPayload = { cancelled?: boolean; error?: string; files?: RawEntry[] };

function base64ToBytes(b64: string): Uint8Array {
	const bin = atob(b64);
	const out = new Uint8Array(bin.length);
	for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
	return out;
}

export function androidPickDirectory(): Promise<AndroidDirectoryEntry[] | null | undefined> {
	return new Promise((resolve, reject) => {
		const bridge = (window as any).AndroidSystem;
		if (!bridge || typeof bridge.pickDirectory !== 'function') {
			resolve(undefined);
			return;
		}
		(window as any).__androidPickDirectory = (payload: RawPayload | null) => {
			try {
				delete (window as any).__androidPickDirectory;
			} catch {
				/* ignore */
			}
			if (!payload || payload.cancelled) {
				resolve(null);
				return;
			}
			if (payload.error) {
				reject(new Error(payload.error));
				return;
			}
			const entries: AndroidDirectoryEntry[] = (payload.files || []).map((f) => {
				const bytes = base64ToBytes(f.data || '');
				const name = f.name || 'file';
				const file = new File([bytes], name, {
					type: f.mime || 'application/octet-stream'
				});
				try {
					const rel = f.path ? `${f.path}/${name}` : name;
					Object.defineProperty(file, 'webkitRelativePath', { value: rel });
				} catch {
					/* webkitRelativePath en lecture seule sur certains moteurs */
				}
				return { path: f.path || '', filename: name, file };
			});
			resolve(entries);
		};
		try {
			bridge.pickDirectory();
		} catch (e) {
			try {
				delete (window as any).__androidPickDirectory;
			} catch {
				/* ignore */
			}
			reject(e);
		}
	});
}
