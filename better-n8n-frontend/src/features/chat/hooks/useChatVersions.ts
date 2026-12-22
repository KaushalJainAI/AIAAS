/**
 * Manages switching between saved conversation versions and reloading on
 * `409 path_changed` (when another tab modified the path).
 */
import { useState } from 'react';
import { chatService, type ChatMessage } from '@/api/chat';
import { toast } from '@/lib/toastStore';

interface UseChatVersionsOptions {
  sessionId: string | undefined;
  pathVersion: number;
  onPathUpdated: (pathVersion: number, messages: ChatMessage[]) => void;
  onReloadSession: () => Promise<void>;
}

export function useChatVersions({
  sessionId,
  pathVersion,
  onPathUpdated,
  onReloadSession,
}: UseChatVersionsOptions) {
  const [switching, setSwitching] = useState(false);

  const switchVersion = async (toMessageId: number) => {
    if (!sessionId || switching) return;
    setSwitching(true);
    try {
      const result = await chatService.switchPath(sessionId, toMessageId, pathVersion);
      onPathUpdated(result.path_version, result.messages);
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number; data?: { code?: string } } })?.response?.status;
      const code = (err as { response?: { data?: { code?: string } } })?.response?.data?.code;
      if (status === 409 && code === 'path_changed') {
        toast.info('This chat changed in another tab — reloaded latest version.');
        await onReloadSession();
      } else if (status === 409 && code === 'turn_in_progress') {
        toast.warning('Wait for the current answer to finish before switching versions.');
      } else {
        toast.error('Could not switch version.');
      }
    } finally {
      setSwitching(false);
    }
  };

  return { switching, switchVersion };
}
