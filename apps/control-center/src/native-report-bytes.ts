export function nativeCanonicalJson(value: unknown): string {
  const invalid = (): never => { throw new Error('Die gespeicherten Berichtsbytes sind nicht eindeutig gebunden.'); };
  const compare = (left: string, right: string) => {
    const a = Array.from(left), b = Array.from(right);
    for (let i = 0; i < Math.min(a.length, b.length); i++) {
      const difference = a[i].codePointAt(0)! - b[i].codePointAt(0)!;
      if (difference) return difference;
    }
    return a.length - b.length;
  };
  const ordered = (entry: unknown, depth = 0): unknown => {
    if (depth > 64) return invalid();
    if (entry === null || typeof entry === 'string' || typeof entry === 'boolean') return entry;
    if (typeof entry === 'number') return Number.isSafeInteger(entry) ? entry : invalid();
    if (Array.isArray(entry)) return entry.map(item => ordered(item, depth + 1));
    if (entry && typeof entry === 'object') return Object.fromEntries(Object.keys(entry).sort(compare)
      .map(key => [key, ordered((entry as Record<string, unknown>)[key], depth + 1)]));
    return invalid();
  };
  const raw = JSON.stringify(ordered(value));
  if (new TextEncoder().encode(raw).byteLength > 2 * 1024 * 1024) return invalid();
  return raw;
}

export async function nativeSha512(raw: Uint8Array<ArrayBuffer>): Promise<string> {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-512', raw));
  return [...bytes].map(value => value.toString(16).padStart(2, '0')).join('');
}
