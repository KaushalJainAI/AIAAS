/**
 * The `toast()` helper every feature calls: `toast.success(title, description?)`.
 *
 * Toasts render through `sonner`, mounted once in App.tsx (`<Toaster />`).
 * This file only gives sonner a typed, two-argument shape so callers never
 * touch its options. It used to push into a zustand store that nothing
 * rendered, so every toast in the app was silently dropped.
 */
import { toast as sonner } from 'sonner';

export const toast = {
  success: (title: string, description?: string) =>
    sonner.success(title, { description }),
  error: (title: string, description?: string) =>
    sonner.error(title, { description }),
  warning: (title: string, description?: string) =>
    sonner.warning(title, { description }),
  info: (title: string, description?: string) =>
    sonner.info(title, { description }),
};
