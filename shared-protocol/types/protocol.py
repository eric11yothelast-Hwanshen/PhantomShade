"""幻影 PhantomShade — shared protocol v1 (Python 參考型別)

此檔為 shared-protocol 的參考定義，desktop-win 尚未直接 import；
未來若桌面端需要強型別處理，可將本檔複製進 phantomshade/ 套件。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

PROTOCOL_VERSION = 1

Src = Literal["desktop-win", "android-app", "agent-hook", "mcp"]
Dst = Literal["desktop-win", "android-app", "broadcast"]
MessageType = Literal[
    "hello", "hello.ack",
    "state.sync", "bubble.notify", "voice.command", "pet.state",
    "approval.request", "approval.response",
    "ping", "pong",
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
    intent: str | None = None  # 預留：phantomcheck://notify


@dataclass
class VoiceCommand:
    text: str
    source: VoiceSource = "manual"
    confidence: float | None = None
    target: str | None = None  # 預留：phantomcontrol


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
class Envelope:
    type: MessageType
    src: Src
    ts: int
    data: dict[str, Any] = field(default_factory=dict)
    v: int = PROTOCOL_VERSION
    id: str = ""
    replyTo: str = ""
    dst: Dst | None = None
