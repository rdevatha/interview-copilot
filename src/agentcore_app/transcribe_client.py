"""Amazon Transcribe Streaming bidirectional WebSocket client.

Maintains a persistent WebSocket connection to Amazon Transcribe Streaming.
Forwards PCM audio chunks from the browser and receives real-time transcript
events. This runs server-side inside the AgentCore Runtime container.
"""

from __future__ import annotations

import base64
import json
import logging
import struct
import zlib
from typing import Any, Callable
from urllib.parse import quote, urlencode

import aiohttp
import boto3
from botocore.auth import SigV4QueryAuth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials

from app.config import Settings

logger = logging.getLogger(__name__)

TRANSCRIBE_SERVICE = "transcribe"
TRANSCRIBE_WS_PATH = "/stream-transcription-websocket"
SIGNED_URL_EXPIRES_SECONDS = 300
EVENTSTREAM_HEADER_TYPE_STRING = 7


class TranscribeStreamingClient:
    """Bidirectional WebSocket client for Amazon Transcribe Streaming."""

    def __init__(
        self,
        settings: Settings,
        on_transcript: Callable[[str, str, str, str], None],
        speaker_hint: str | None = None,
    ):
        self.settings = settings
        self.on_transcript = on_transcript
        self.speaker_hint = speaker_hint
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._session: aiohttp.ClientSession | None = None
        self._running = False

    def _build_signed_ws_url(self) -> str:
        """Build a SigV4-signed Transcribe Streaming WebSocket URL."""
        region = self.settings.aws_region
        host = f"transcribestreaming.{region}.amazonaws.com:8443"
        base_url = f"https://{host}{TRANSCRIBE_WS_PATH}"

        params: dict[str, str] = {
            "language-code": self.settings.transcribe_language_code,
            "media-encoding": self.settings.transcribe_media_encoding,
            "sample-rate": str(self.settings.transcribe_sample_rate),
        }
        if self.settings.transcribe_enable_speaker_diarization:
            params["show-speaker-label"] = "true"

        unsigned_query = urlencode(params, quote_via=quote, safe="-_.~")
        request = AWSRequest(
            method="GET",
            url=f"{base_url}?{unsigned_query}",
            headers={"host": host},
        )

        creds = boto3.session.Session().get_credentials()
        if creds is None:
            raise RuntimeError("AWS credentials are unavailable for Transcribe signing")
        frozen = creds.get_frozen_credentials()
        signer_creds = Credentials(
            access_key=frozen.access_key,
            secret_key=frozen.secret_key,
            token=frozen.token,
        )
        SigV4QueryAuth(
            signer_creds,
            TRANSCRIBE_SERVICE,
            region,
            expires=SIGNED_URL_EXPIRES_SECONDS,
        ).add_auth(request)

        signed_url = request.url
        if signed_url.startswith("https://"):
            signed_url = "wss://" + signed_url[len("https://"):]
        return signed_url

    async def start(self) -> None:
        """Open the WebSocket connection and process transcript events."""
        self._running = True
        try:
            url = self._build_signed_ws_url()
            self._session = aiohttp.ClientSession()
            self._ws = await self._session.ws_connect(
                url,
                timeout=aiohttp.ClientWSTimeout(ws_close=10),
            )
            logger.info(
                "Connected to Transcribe Streaming (lang=%s, sample_rate=%s, diarization=%s)",
                self.settings.transcribe_language_code,
                self.settings.transcribe_sample_rate,
                self.settings.transcribe_enable_speaker_diarization,
            )

            async for msg in self._ws:
                if not self._running:
                    break
                if msg.type == aiohttp.WSMsgType.BINARY:
                    self._process_binary_event(msg.data)
                elif msg.type == aiohttp.WSMsgType.TEXT:
                    self._process_text_event(msg.data)
                elif msg.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSED):
                    logger.warning("Transcribe WS closed: %s", msg.type)
                    break

        except Exception:
            logger.exception("Transcribe Streaming connection error")
        finally:
            await self.close()

    async def send_audio(self, base64_audio: str, channel: str = "interviewer") -> None:
        """Send a PCM audio chunk to Transcribe Streaming."""
        del channel  # channel is routed at websocket_handler level.
        if not self._ws or self._ws.closed:
            logger.debug("Transcribe WS not connected, dropping audio chunk")
            return

        try:
            audio_bytes = base64.b64decode(base64_audio)
            if not audio_bytes:
                return
            frame = self._encode_event_frame(
                headers={
                    ":content-type": "application/octet-stream",
                    ":event-type": "AudioEvent",
                    ":message-type": "event",
                },
                payload=audio_bytes,
            )
            await self._ws.send_bytes(frame)
        except Exception:
            logger.exception("Failed to send audio to Transcribe")

    async def close(self) -> None:
        """Close the Transcribe Streaming connection."""
        self._running = False
        try:
            if self._ws and not self._ws.closed:
                # Send terminal empty AudioEvent before closing stream.
                end_frame = self._encode_event_frame(
                    headers={
                        ":content-type": "application/octet-stream",
                        ":event-type": "AudioEvent",
                        ":message-type": "event",
                    },
                    payload=b"",
                )
                await self._ws.send_bytes(end_frame)
        except Exception:
            logger.debug("Failed to send terminal audio frame", exc_info=True)

        if self._ws and not self._ws.closed:
            await self._ws.close()
        if self._session and not self._session.closed:
            await self._session.close()
        self._ws = None
        self._session = None

    def _process_text_event(self, raw: str) -> None:
        """Process plain JSON text events (rare in Transcribe WS mode)."""
        try:
            event = json.loads(raw)
            self._extract_transcript(event)
        except Exception:
            logger.debug("Non-JSON Transcribe text event: %s", raw[:200])

    def _process_binary_event(self, data: bytes) -> None:
        """Decode and process AWS event-stream binary frames."""
        for headers, payload in self._decode_event_frames(data):
            msg_type = headers.get(":message-type", "")
            event_type = headers.get(":event-type", "")
            if msg_type == "event" and event_type == "TranscriptEvent":
                try:
                    event = json.loads(payload.decode("utf-8"))
                    self._extract_transcript(event)
                except Exception:
                    logger.debug("Unable to parse TranscriptEvent payload", exc_info=True)
            elif msg_type == "exception":
                detail = payload.decode("utf-8", errors="ignore")
                logger.error("Transcribe exception event: %s", detail[:500])

    def _extract_transcript(self, event: dict[str, Any]) -> None:
        """Extract finalized transcript segments from a Transcribe event."""
        transcript = event.get("Transcript", {})
        results = transcript.get("Results", [])

        for result in results:
            if result.get("IsPartial", True):
                continue

            alternatives = result.get("Alternatives", [])
            if not alternatives:
                continue

            alt = alternatives[0]
            text = alt.get("Transcript", "").strip()
            if not text:
                continue

            speaker = self.speaker_hint or "unknown"
            if not self.speaker_hint:
                for item in alt.get("Items", []):
                    if item.get("Speaker"):
                        speaker = f"speaker_{item['Speaker']}"
                        break

            start_time = str(result.get("StartTime", 0))
            end_time = str(result.get("EndTime", 0))

            try:
                self.on_transcript(speaker, text, start_time, end_time)
            except Exception:
                logger.exception("Error in transcript callback")

    def _encode_event_frame(self, headers: dict[str, str], payload: bytes) -> bytes:
        headers_bytes = self._encode_headers(headers)
        total_len = 16 + len(headers_bytes) + len(payload)
        prelude = struct.pack(">II", total_len, len(headers_bytes))
        prelude_crc = struct.pack(">I", zlib.crc32(prelude) & 0xFFFFFFFF)
        message_wo_crc = prelude + prelude_crc + headers_bytes + payload
        message_crc = struct.pack(">I", zlib.crc32(message_wo_crc) & 0xFFFFFFFF)
        return message_wo_crc + message_crc

    def _encode_headers(self, headers: dict[str, str]) -> bytes:
        encoded = bytearray()
        for key, value in headers.items():
            name = key.encode("utf-8")
            value_bytes = str(value).encode("utf-8")
            encoded.extend(struct.pack("B", len(name)))
            encoded.extend(name)
            encoded.extend(struct.pack("B", EVENTSTREAM_HEADER_TYPE_STRING))
            encoded.extend(struct.pack(">H", len(value_bytes)))
            encoded.extend(value_bytes)
        return bytes(encoded)

    def _decode_event_frames(self, data: bytes) -> list[tuple[dict[str, str], bytes]]:
        events: list[tuple[dict[str, str], bytes]] = []
        offset = 0

        while offset + 16 <= len(data):
            total_len = int.from_bytes(data[offset: offset + 4], "big")
            headers_len = int.from_bytes(data[offset + 4: offset + 8], "big")
            if total_len < 16 or offset + total_len > len(data):
                break

            prelude = data[offset: offset + 8]
            expected_prelude_crc = int.from_bytes(data[offset + 8: offset + 12], "big")
            actual_prelude_crc = zlib.crc32(prelude) & 0xFFFFFFFF
            if expected_prelude_crc != actual_prelude_crc:
                logger.debug("Invalid prelude CRC in Transcribe event frame")
                offset += total_len
                continue

            message_end = offset + total_len
            message_without_crc = data[offset: message_end - 4]
            expected_msg_crc = int.from_bytes(data[message_end - 4: message_end], "big")
            actual_msg_crc = zlib.crc32(message_without_crc) & 0xFFFFFFFF
            if expected_msg_crc != actual_msg_crc:
                logger.debug("Invalid message CRC in Transcribe event frame")
                offset += total_len
                continue

            headers_start = offset + 12
            headers_end = headers_start + headers_len
            payload = data[headers_end: message_end - 4]
            headers = self._decode_headers(data[headers_start:headers_end])
            events.append((headers, payload))
            offset = message_end

        return events

    def _decode_headers(self, data: bytes) -> dict[str, str]:
        headers: dict[str, str] = {}
        i = 0
        size = len(data)
        while i < size:
            if i + 2 > size:
                break
            name_len = data[i]
            i += 1
            if i + name_len + 1 > size:
                break
            name = data[i: i + name_len].decode("utf-8", errors="ignore")
            i += name_len

            value_type = data[i]
            i += 1

            if value_type == EVENTSTREAM_HEADER_TYPE_STRING:
                if i + 2 > size:
                    break
                value_len = int.from_bytes(data[i: i + 2], "big")
                i += 2
                if i + value_len > size:
                    break
                value = data[i: i + value_len].decode("utf-8", errors="ignore")
                i += value_len
                headers[name] = value
            else:
                # Unknown header type; stop parsing this frame safely.
                break
        return headers
