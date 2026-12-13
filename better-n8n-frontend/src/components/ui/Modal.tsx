import { useEffect, useRef } from 'react';
import type { ReactNode } from 'react';
import { cn } from '../../lib/utils';
import { usePresence } from '../../hooks/usePresence';

/**
 * Open modals, bottom to top. Escape and Tab belong to the top one only, so a
 * confirm opened over a form closes itself and leaves the form (and its edits)
 * alone, and Tab cannot wander into the page under the top dialog.
 */
const openModals: symbol[] = [];

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), ' +
  'select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** The focusable controls inside `root` that are not inside an inert subtree. */
function focusables(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
    (el) => !el.closest('[inert]'),
  );
}

/** Keeps Tab and Shift+Tab inside `dialog`, wrapping at either end. */
function trapTab(event: KeyboardEvent, dialog: HTMLElement) {
  const items = focusables(dialog);
  if (items.length === 0) {
    event.preventDefault();
    dialog.focus();
    return;
  }
  const first = items[0];
  const last = items[items.length - 1];
  const active = document.activeElement;
  const outside = !dialog.contains(active);
  if (event.shiftKey) {
    if (active === first || outside) {
      event.preventDefault();
      last.focus();
    }
  } else if (active === last || outside) {
    event.preventDefault();
    first.focus();
  }
}

interface ModalProps {
  onClose: () => void;
  children: ReactNode;
  size?: 'sm' | 'md' | 'lg' | 'xl' | 'full';
  label?: string;
  /**
   * Optional. Omitted, the modal is open for as long as it is rendered, which is
   * how every existing caller uses it (`{x && <Modal …/>}`). Pass `open` to get
   * the exit animation: the modal stays up for ~100ms after it turns false.
   */
  open?: boolean;
}

const SIZES = {
  sm: 'max-w-sm',
  md: 'max-w-lg',
  lg: 'max-w-2xl',
  xl: 'max-w-4xl',
  full: 'max-w-6xl',
} as const;

/** The exit is the accelerate fade/scale, ~30% shorter than the 220ms enter. */
const EXIT_MS = 100;

/**
 * One overlay + box for the whole app.
 *
 * Replaces 16 copies with 4 scrims (`bg-black/50`, `bg-background/80+blur`,
 * `bg-slate-900/60+blur`, solid) and 4 z-values. Scrim is always
 * `bg-black/50`, always `z-50` (toasts own `z-[200]`). Backdrop fades in and
 * out; the panel scales in and out. Escape closes; body scroll locks.
 *
 * The box is a capped flex column (`max-h`, `dvh` so a phone URL bar cannot
 * push the footer off screen) and `ModalBody` is the scroll region — header
 * and footer stay pinned while long forms scroll between them. Without this
 * a tall dialog grows past the viewport and its actions are unreachable
 * (body scroll is locked while open).
 */
export function Modal({ onClose, children, size = 'md', label, open = true }: ModalProps) {
  const { present, state } = usePresence(open, EXIT_MS);
  const exiting = state === 'exit';

  const dialogRef = useRef<HTMLDivElement>(null);
  // Read through a ref so a parent that passes a new onClose on every render
  // does not re-run the effect below, which would reorder the stack.
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });

  // Only while open: a caller that keeps the Modal mounted with `open={false}`
  // (to get the exit animation) must not keep the page scroll-locked, take
  // Escape or hold focus.
  useEffect(() => {
    if (!open) return;
    const id = Symbol('modal');
    openModals.push(id);

    // Where focus was before the dialog took it, to hand it back on close.
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;

    const onKey = (e: KeyboardEvent) => {
      if (openModals[openModals.length - 1] !== id) return;
      if (e.key === 'Escape') {
        onCloseRef.current();
      } else if (e.key === 'Tab' && dialogRef.current) {
        trapTab(e, dialogRef.current);
      }
    };
    window.addEventListener('keydown', onKey);

    const dialog = dialogRef.current;
    if (dialog && !dialog.contains(document.activeElement)) {
      (focusables(dialog)[0] ?? dialog).focus();
    }

    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      window.removeEventListener('keydown', onKey);
      const at = openModals.indexOf(id);
      if (at >= 0) openModals.splice(at, 1);
      document.body.style.overflow = prev;
      if (opener && opener.isConnected && !dialog?.contains(opener)) opener.focus();
    };
  }, [open]);

  if (!present) return null;

  return (
    <div
      className={cn(
        'overlay z-50 flex items-end justify-center p-0 md:items-center md:p-4',
        exiting ? 'animate-fade-out' : 'entrance-overlay',
      )}
      onClick={onClose}
      role="presentation"
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-label={label}
        // Focusable itself, so focus has somewhere to land when the dialog has
        // no controls of its own.
        tabIndex={-1}
        // A closing dialog must not take clicks or focus while it fades.
        inert={exiting}
        onClick={(e) => e.stopPropagation()}
        className={cn(
          'modal w-full flex flex-col max-h-[90vh] max-h-[90dvh]',
          // Phones (below md): a bottom sheet. `.modal` carries a fixed 6px
          // radius, so the sheet's top corners are set with !important.
          'max-md:max-h-[92dvh] max-md:!rounded-t-xl max-md:!rounded-b-none max-md:pb-[env(safe-area-inset-bottom)]',
          SIZES[size],
          exiting ? 'animate-scale-out' : 'max-md:animate-slide-in-bottom md:entrance-modal',
        )}
      >
        <div aria-hidden className="mx-auto mt-2 h-1 w-10 shrink-0 rounded-full bg-border md:hidden" />
        {children}
      </div>
    </div>
  );
}

export function ModalBody({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn('px-5 py-4 flex-1 min-h-0 overflow-y-auto', className)}>
      {children}
    </div>
  );
}

export function ModalFooter({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        // Phones: buttons stack full width, 44px tall, and the last one in the
        // markup (the primary action) sits on top.
        'flex flex-col-reverse items-stretch gap-2 px-5 py-4 border-t border-border shrink-0',
        'max-md:[&>*]:min-h-11 [&>*]:w-full md:flex-row md:items-center md:justify-end md:[&>*]:w-auto',
        className,
      )}
    >
      {children}
    </div>
  );
}
