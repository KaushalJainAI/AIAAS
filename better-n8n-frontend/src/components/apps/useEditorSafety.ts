/**
 * What every file editor shares for the moments a person leaves or returns.
 *
 * - Leaving (tab hidden, page closing): flush the pending edit with a
 *   keepalive save, so the last keystrokes reach the server even though the
 *   page is going away. While an edit is pending, closing warns first.
 * - Returning (tab or window focused): if the file changed on the server
 *   while nothing was pending here (another tab, an agent), reload it. With
 *   edits pending the reload is not offered silently: the next save meets the
 *   server's 412 and the editor shows its "load newer / keep mine" banner.
 */
import { useEffect, useRef, type MutableRefObject } from 'react';

import { documentsService, type Document } from '../../api/documents';
import { toast } from '../../lib/toastStore';

/** Hide and pagehide arrive together on close; one flush covers both. */
const FLUSH_DEDUPE_MS = 1000;

/**
 * True when two `updated_at` stamps name the same instant. The API writes UTC
 * as `Z` in some views and `+00:00` in others, and fractional seconds may be
 * padded differently, so a plain string compare would call a fresh file stale.
 */
export function sameStamp(a: string | undefined, b: string | undefined): boolean {
  if (!a || !b) return a === b;
  const norm = (s: string) =>
    s
      .trim()
      .replace(/Z$/, '+00:00')
      .replace(/\.(\d+)/, (_m, frac: string) => `.${frac.padEnd(6, '0').slice(0, 6)}`);
  return norm(a) === norm(b);
}

export function useEditorSafety({
  docId,
  pending,
  flush,
  etag,
  onNewer,
}: {
  docId: number;
  /** Edits typed or a save in flight: closing warns, and a focus check waits. */
  pending: boolean;
  /** Send the pending edit now, keepalive. Called on hide and pagehide. */
  flush: () => void;
  /** The `updated_at` the editor last loaded or saved. */
  etag: MutableRefObject<string | undefined>;
  /** The file changed elsewhere and nothing here is pending: reload it. */
  onNewer: () => void;
}): void {
  const flushRef = useRef(flush);
  const newerRef = useRef(onNewer);
  const pendingRef = useRef(pending);
  useEffect(() => {
    flushRef.current = flush;
    newerRef.current = onNewer;
    pendingRef.current = pending;
  });

  useEffect(() => {
    let lastFlush = 0;
    let checking = false;

    const flushOnce = () => {
      const now = Date.now();
      if (now - lastFlush < FLUSH_DEDUPE_MS) return;
      lastFlush = now;
      flushRef.current();
    };

    const checkNewer = () => {
      if (pendingRef.current || checking || !etag.current) return;
      checking = true;
      documentsService
        .get(docId)
        .then((d) => {
          if (!pendingRef.current && !sameStamp(d.updated_at, etag.current)) newerRef.current();
        })
        .catch(() => {
          // A failed check is not a reason to disturb the editor; the next save decides.
        })
        .finally(() => {
          checking = false;
        });
    };

    const onVisibility = () => {
      if (document.visibilityState === 'hidden') flushOnce();
      else checkNewer();
    };
    const onPageHide = () => flushOnce();
    const onFocus = () => checkNewer();

    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('pagehide', onPageHide);
    window.addEventListener('focus', onFocus);
    return () => {
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('pagehide', onPageHide);
      window.removeEventListener('focus', onFocus);
    };
  }, [docId, etag]);

  useEffect(() => {
    if (!pending) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [pending]);
}

/**
 * "Keep mine as a copy": the person's version goes into a new file made from
 * the current one, and the original is left for the newer version to show.
 * `write` saves the editor's content into that copy.
 */
export async function saveAsCopy(doc: Document, write: (copyId: number) => Promise<unknown>): Promise<void> {
  const copy = await documentsService.copy(doc.id, doc.folder_id ?? null);
  await write(copy.id);
  toast.success('Saved your version as a copy', `It is ${copy.filename}. This file now shows the newer version.`);
}
