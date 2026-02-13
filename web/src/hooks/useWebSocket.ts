import { useRef, useCallback, useEffect } from "react";
import { toast } from "sonner";
import { useSessionStore } from "@/stores/sessionStore";
import type {
  WsClientMessage,
  WsServerMessage,
  WsTranscriptEvent,
  WsAudioChunkEvent,
  WsActionType,
} from "@/types/websocket";

const MAX_RECONNECT_DELAY_MS = 30_000;
const BASE_RECONNECT_DELAY_MS = 1_000;
const MAX_RECONNECT_ATTEMPTS = 5;

/**
 * A function that returns a fresh WebSocket URL.
 * Used on reconnect so we get a new pre-signed URL (they expire after 5 min).
 */
export type WsUrlProvider = () => Promise<string | null>;

export function useWebSocket() {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reconnectAttemptRef = useRef(0);
  const shouldReconnectRef = useRef(false);
  const urlProviderRef = useRef<WsUrlProvider | null>(null);
  const tokenRef = useRef<string>("");

  // Access store actions via getState() to avoid re-renders from subscriptions.
  const dispatch = useCallback((msg: WsServerMessage) => {
    const store = useSessionStore.getState();
    switch (msg.type) {
      case "transcript":
        store.addTranscript({
          speaker: msg.speaker,
          text: msg.text,
          start_time: msg.start_time,
          end_time: msg.end_time,
          confidence: msg.confidence ?? 1,
          is_final: msg.is_final ?? true,
        });
        break;
      case "suggestion":
        store.addSuggestion(msg);
        break;
      case "progress":
        store.setProgress(msg);
        break;
      case "error":
        console.error(`[WS] Server error (${msg.code}): ${msg.message}`);
        toast.error("Copilot error", {
          description: `${msg.code}: ${msg.message}`,
        });
        break;
    }
  }, []);

  const scheduleReconnect = useCallback(() => {
    if (!shouldReconnectRef.current) return;
    if (reconnectAttemptRef.current >= MAX_RECONNECT_ATTEMPTS) {
      console.warn("[WS] Max reconnect attempts reached, giving up.");
      useSessionStore.getState().setWsStatus("disconnected");
      shouldReconnectRef.current = false;
      return;
    }
    const delay = Math.min(
      BASE_RECONNECT_DELAY_MS * 2 ** reconnectAttemptRef.current,
      MAX_RECONNECT_DELAY_MS,
    );
    reconnectAttemptRef.current += 1;
    useSessionStore.getState().setWsStatus("reconnecting");

    reconnectTimerRef.current = setTimeout(async () => {
      // Fetch a fresh pre-signed URL for reconnection (old one may be expired)
      const provider = urlProviderRef.current;
      if (provider) {
        try {
          const freshUrl = await provider();
          if (freshUrl) {
            connectInternal(freshUrl, tokenRef.current);
            return;
          }
        } catch (err) {
          console.warn("[WS] Failed to get fresh URL for reconnect", err);
        }
      }
      // If we can't get a fresh URL, give up
      useSessionStore.getState().setWsStatus("disconnected");
      shouldReconnectRef.current = false;
    }, delay);
  }, []);

  const sanitizeWsUrlForLogs = useCallback((wsUrl: string) => {
    try {
      const parsed = new URL(wsUrl);
      return `${parsed.protocol}//${parsed.host}${parsed.pathname}`;
    } catch {
      return "<invalid-ws-url>";
    }
  }, []);

  function connectInternal(wsUrl: string, token: string) {
    // Clean up any existing socket.
    if (wsRef.current) {
      wsRef.current.onopen = null;
      wsRef.current.onclose = null;
      wsRef.current.onmessage = null;
      wsRef.current.onerror = null;
      wsRef.current.close();
    }

    useSessionStore.getState().setWsStatus("connecting");
    // Pre-signed URLs already include SigV4 auth — don't append token
    const url = token
      ? `${wsUrl}${wsUrl.includes("?") ? "&" : "?"}token=${token}`
      : wsUrl;
    let socket: WebSocket;
    try {
      socket = new WebSocket(url);
    } catch (err) {
      console.error(
        `[WS] failed to construct socket url=${sanitizeWsUrlForLogs(url)} len=${url.length}`,
        err,
      );
      useSessionStore.getState().setWsStatus("disconnected");
      scheduleReconnect();
      return;
    }
    wsRef.current = socket;

    socket.onopen = () => {
      reconnectAttemptRef.current = 0;
      useSessionStore.getState().setWsStatus("connected");
    };

    socket.onclose = (event) => {
      console.warn(
        `[WS] closed code=${event.code} reason=${event.reason || "(none)"} clean=${event.wasClean} url=${sanitizeWsUrlForLogs(url)}`,
      );
      useSessionStore.getState().setWsStatus("disconnected");
      scheduleReconnect();
    };

    socket.onerror = () => {
      console.error(`[WS] error on ${sanitizeWsUrlForLogs(url)}`);
      // onclose will fire after onerror, triggering reconnect.
    };

    socket.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data as string) as WsServerMessage;

        // Also push transcript segments that arrive via WS into the store.
        if (
          msg.type === "transcript"
          || msg.type === "suggestion"
          || msg.type === "progress"
          || msg.type === "error"
        ) {
          dispatch(msg);
        }
      } catch {
        console.warn("[WS] Failed to parse message", event.data);
      }
    };
  }

  /**
   * Connect to a WebSocket.
   * @param wsUrl Initial URL to connect to
   * @param token JWT token (empty string for pre-signed URLs)
   * @param urlProvider Optional function to fetch a fresh URL on reconnect
   */
  const connect = useCallback(
    (wsUrl: string, token: string, urlProvider?: WsUrlProvider) => {
      urlProviderRef.current = urlProvider ?? null;
      tokenRef.current = token;
      shouldReconnectRef.current = true;
      reconnectAttemptRef.current = 0;
      connectInternal(wsUrl, token);
    },
    [],
  );

  const disconnect = useCallback(() => {
    shouldReconnectRef.current = false;
    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    useSessionStore.getState().setWsStatus("disconnected");
  }, []);

  const send = useCallback((msg: WsClientMessage) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(msg));
    }
  }, []);

  const sendTranscript = useCallback(
    (data: Omit<WsTranscriptEvent, "type">) => {
      send({ type: "transcript", ...data });
    },
    [send],
  );

  const sendAudio = useCallback(
    (data: Omit<WsAudioChunkEvent, "type">) => {
      send({ type: "audio", ...data });
    },
    [send],
  );

  const sendAction = useCallback(
    (action: WsActionType, payload: Record<string, unknown> = {}) => {
      send({ type: "action", action, payload });
    },
    [send],
  );

  // Cleanup on unmount.
  useEffect(() => {
    return () => {
      disconnect();
    };
  }, [disconnect]);

  return { connect, disconnect, sendTranscript, sendAudio, sendAction };
}
