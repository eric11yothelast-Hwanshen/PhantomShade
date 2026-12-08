"""PhantomShade - shared protocol v1 (Python reference types)

Reference definition for the shared protocol; desktop-win does not import it yet.
If the desktop side needs strict typing later, copy this file into the phantomshade/ package.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

PROTOCOL_VERSION = 1

Src = Literal["desktop-win", "android-app", "agent-hook", "mcp"]
Dst = Literal["desktop-win", "android-app", "broadcast"]
MessageType = Literal[
    "hello", "hello.ack",
    "state.sync", "bubble.notify", "voice.command", "command.ack", "pet.state",
    "approval.request", "approval.response",
    "ping", "pong", "link.rtt", "error",
    "findmyphone.ring", "note.push", "clipboard.sync", "url.open", "macros.sync",
    "device.status", "device.status.request",
]
PetState = Literal["idle", "thinking", "coding", "building", "error", "done"]
ToolPhase = Literal["thinking", "start", "end", "finishing", "error"]
BubbleLevel = Literal["info", "success", "warn", "error"]
VoiceSource = Literal["kws", "asr", "manual"]
ApprovalDecision = Literal["allow", "deny", "ask"]


@dataclass
class StateSync:
    state: PetState
    sessionId: str = ""
    toolPhase: ToolPhase | None = None
    message: str = ""
    title: str = ""
    isBackground: bool = False


@dataclass
class BubbleNotify:
    text: str
    level: BubbleLevel = "info"
    ttlMs: int = 8000
    intent: str | None = None  # reserved: phantomcheck://notify


@dataclass
class VoiceCommand:
    text: str
    source: VoiceSource = "manual"
    confidence: float | None = None
    target: str | None = None  # reserved: phantomcontrol


@dataclass
class FindMyPhoneRing:
    durationSec: int = 30


@dataclass
class NotePush:
    text: str


@dataclass
class ClipboardSync:
    text: str


@dataclass
class UrlOpen:
    url: str


@dataclass
class MacroEntry:
    id: str
    trigger: str
    label: str = ""


@dataclass
class MacroSync:
    macros: list[MacroEntry] = field(default_factory=list)


@dataclass
class DeviceStatus:
    device: str = ""
    battery: int = -1
    charging: bool = False


@dataclass
class ApprovalRequest:
    requestId: str
    toolName: str
    summary: str


@dataclass
class ApprovalResponse:
    requestId: str
    decision: ApprovalDecision


@dataclass
class PetStateSwitch:
    state: str
    reason: str = ""
    origin: str = "desktop"


@dataclass
class CommandAck:
    ok: bool
    error: str = ""


@dataclass
class LinkRtt:
    clientTs: int
    serverTs: int = 0
    seq: int = 0


@dataclass
class ErrorPayload:
    code: str
    message: str = ""
    forType: str = ""


@dataclass
class Envelope:
    type: MessageType
    src: Src
    ts: int
    data: dict[str, Any] = field(default_factory=dict)
    v: int = PROTOCOL_VERSION
    id: str = ""
    replyTo: str = ""
    dst: Dst | None = None


# ── v2 Frozen Extension Contract (v0.8.0 C6) ─────────────────────────────────
# Preserves full v1 envelope backwards compatibility; JSON Schema validation
# is deferred to Wave 2 Shell 6.

V2MessageType = Literal[
    "notes.sync",
    "todo.sync",
    "macro.list",
    "skin.thumb.sync",
    "approval.push",
    "clipboard.history",
]

V2_EXTENSION_TYPES: tuple[str, ...] = (
    "notes.sync",
    "todo.sync",
    "macro.list",
    "skin.thumb.sync",
    "approval.push",
    "clipboard.history",
)


@dataclass
class NotesSync:
    notes: list[dict[str, Any]] = field(default_factory=list)
    revision: int = 0
    full: bool = False


@dataclass
class TodoSync:
    todos: list[dict[str, Any]] = field(default_factory=list)
    revision: int = 0
    full: bool = False


@dataclass
class MacroList:
    macros: list[MacroEntry] = field(default_factory=list)
    updatedAt: int = 0


@dataclass
class SkinThumbSync:
    skinId: str
    name: str
    mimeType: str = "image/png"
    thumbBase64: str = ""


@dataclass
class ApprovalPush:
    requestId: str
    toolName: str
    summary: str
    expiresInSec: int = 45
    source: str = "agent-hook"


@dataclass
class ClipboardHistory:
    items: list[dict[str, Any]] = field(default_factory=list)
    maxItems: int = 50

