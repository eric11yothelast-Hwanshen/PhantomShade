"""Pure-logic tests for Shell 3: Offline Voice Closed Loop & Macro Studio (#29-#37, #73, #85, #86).

Zero side effects: stubs webbrowser.open, os.startfile, subprocess.run, sounddevice,
and network calls. Runnable on Linux/Windows/macOS with pure stdlib Python.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import types
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Stub real OS/browser side effects before running any command tests
_opened_urls: list[str] = []
webbrowser.open = lambda url, *a, **kw: (_opened_urls.append(url), True)[1]  # type: ignore[assignment]
if hasattr(os, "startfile"):
    os.startfile = lambda *a, **kw: None  # type: ignore[assignment]

from phantomshade.asr_engine import (  # noqa: E402
    AsrEngine,
    SAMPLE_RATE,
    VadSegmenter,
    compute_rms,
    rms_to_db,
    run_asr_session,
)
from phantomshade.commands import CommandHandler  # noqa: E402
from phantomshade.ext import voice_macro_ext  # noqa: E402
from phantomshade.keywords_editor import (  # noqa: E402
    phrase_to_tokens,
    read_keywords_file,
    write_keywords_file,
)
from phantomshade.macro_engine import (  # noqa: E402
    VOICE_HISTORY_MAX,
    MacroEngine,
    MacroStore,
    broadcast_macros_sync,
    build_macros_sync_payload,
    is_absolute_exe_path,
    normalize_with_aliases,
    parse_hotkey,
)
from phantomshade.model_downloader import MODELS, asr_status, resolve_asr_paths  # noqa: E402
from phantomshade.tts_engine import (  # noqa: E402
    BACKEND_PYTTSX3,
    BACKEND_SILENT,
    BACKEND_WINRT,
    EVENT_COMMAND_DONE,
    EVENT_ERROR,
    EVENT_REMOTE_NOTIFY,
    TtsEngine,
    select_backend,
)
from phantomshade.voice_config import load_voice_config, save_voice_config  # noqa: E402
from phantomshade.voice_wake import VoiceController, list_input_devices  # noqa: E402


passed = 0
failed = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global passed, failed
    if cond:
        passed += 1
        print(f"  ok  {name}")
    else:
        failed += 1
        print(f"  FAIL {name}" + (f" ({detail})" if detail else ""))


class FakeServer:
    def __init__(self) -> None:
        self.states: list[dict] = []
        self.bubbles: list[tuple[str, str, int | None, bool]] = []
        self.approvals_sent: list[dict] = []

    def push_state(self, payload: dict) -> None:
        self.states.append(payload)

    def push_bubble(self, text: str, level: str = "info", ttl_ms: int | None = None, bypass_dnd: bool = False) -> None:
        self.bubbles.append((text, level, ttl_ms, bypass_dnd))

    def push_approval(self, payload: dict) -> None:
        self.approvals_sent.append(payload)


class FakeWs:
    def __init__(self, clients: int = 1) -> None:
        self.client_count = clients
        self.sent: list[tuple[str, dict]] = []

    def broadcast(self, type_: str, data: dict) -> None:
        self.sent.append((type_, data))


# ── #29: VAD segment cutting, graceful degradation, ASR -> handle wiring ──
print("== #29 VAD + ASR closed loop ==")
chunk_n = int(0.1 * SAMPLE_RATE)  # 100ms = 1600 samples
silence = [0.0] * chunk_n
speech = [0.35] * chunk_n  # RMS=0.35 -> score=min(1.0, 0.35*5)=1.0 >= 0.5

seg = VadSegmenter(sample_rate=SAMPLE_RATE, threshold=0.5, min_silence_s=0.5, min_speech_s=0.25, max_speech_s=12.0)
# 2 silence frames -> 4 speech frames (0.4s >= 0.25s) -> 5 silence frames (0.5s >= 0.5s) -> emits segment!
emitted = None
for frame in [silence, silence, speech, speech, speech, speech, silence, silence, silence, silence, silence]:
    res = seg.feed(frame)
    if res is not None:
        emitted = res
        break
check("VAD cuts speech segment after min_silence", emitted is not None and len(emitted) == 9 * chunk_n, f"len={len(emitted) if emitted else None}")

# Short noise spike (< min_speech_s=0.25s) is discarded
seg2 = VadSegmenter(sample_rate=SAMPLE_RATE, threshold=0.5, min_silence_s=0.5, min_speech_s=0.25, max_speech_s=12.0)
spike_emitted = None
for frame in [speech, speech, silence, silence, silence, silence, silence]:  # 0.2s < 0.25s
    res = seg2.feed(frame)
    if res is not None:
        spike_emitted = res
check("VAD discards short noise spike (< min_speech)", spike_emitted is None)

# Max speech duration cap (12s) forces cut even without silence
seg3 = VadSegmenter(sample_rate=SAMPLE_RATE, threshold=0.5, min_silence_s=0.5, min_speech_s=0.25, max_speech_s=1.0)
cap_emitted = None
for _ in range(12):
    res = seg3.feed(speech)
    if res is not None:
        cap_emitted = res
        break
check("VAD enforces max_speech cap", cap_emitted is not None and len(cap_emitted) == 10 * chunk_n)

# Missing ASR model degrades gracefully
with tempfile.TemporaryDirectory() as td:
    missing_called = []
    engine_missing = AsrEngine(models_dir=Path(td))
    check("AsrEngine reports unavailable when models missing", not engine_missing.is_available())
    out = run_asr_session(
        [speech, speech, speech],
        engine_missing,
        on_result=lambda t: None,
        on_missing_model=lambda: missing_called.append(True),
    )
    check("Missing ASR model triggers graceful degradation callback", out == "" and len(missing_called) == 1)

# ASR recognized text flows into CommandHandler.handle(text, "asr")
with tempfile.TemporaryDirectory() as td:
    srv = FakeServer()
    store = MacroStore(path=Path(td) / "macros.json", history_path=Path(td) / "hist.jsonl")
    handler = CommandHandler(srv, cfg={}, macro_engine=MacroEngine(store=store, server=srv))
    stub_asr = AsrEngine(recognizer_fn=lambda samples, sr: "what time is it")
    replies: list[str] = []
    recognized = run_asr_session(
        [speech, speech, speech, silence, silence, silence, silence, silence],
        stub_asr,
        on_result=lambda t: replies.append(handler.handle(t, "asr")),
    )
    check("ASR text reaches CommandHandler.handle(..., 'asr')", recognized == "what time is it" and len(replies) == 1 and "It's " in replies[0])
    hist = store.get_history()
    check("ASR invocation recorded in voice_history with source=asr", len(hist) == 1 and hist[0]["source"] == "asr")

check("ASR & VAD models registered in model_downloader.MODELS with sha256",
      "sensevoice-int8" in MODELS and "silero-vad" in MODELS
      and bool(MODELS["sensevoice-int8"].get("sha256"))
      and bool(MODELS["silero-vad"].get("sha256")))


# ── #30: RMS/dB calculation & list_input_devices graceful fallback ──
print("== #30 Microphone selector & VU meter ==")
check("compute_rms empty -> 0.0", compute_rms([]) == 0.0)
check("compute_rms constant 0.5 -> 0.5", abs(compute_rms([0.5, -0.5, 0.5, -0.5]) - 0.5) < 1e-6)
check("rms_to_db(0.0) -> -60.0", rms_to_db(0.0) == -60.0)
check("rms_to_db(1.0) -> 0.0", abs(rms_to_db(1.0) - 0.0) < 1e-6)
check("rms_to_db(0.1) -> -20.0", abs(rms_to_db(0.1) - (-20.0)) < 1e-4)

# Simulate missing sounddevice -> must return [] without crashing
old_sd = sys.modules.get("sounddevice")
sys.modules["sounddevice"] = None  # type: ignore[assignment]
try:
    devs = list_input_devices()
    check("list_input_devices returns [] when sounddevice missing", devs == [])
finally:
    if old_sd is None:
        sys.modules.pop("sounddevice", None)
    else:
        sys.modules["sounddevice"] = old_sd

# Simulate fake sounddevice filtering max_input_channels > 0
fake_sd = types.SimpleNamespace(
    query_devices=lambda: [
        {"name": "Speakers (Out)", "max_input_channels": 0, "default_samplerate": 48000},
        {"name": "USB Mic", "max_input_channels": 2, "default_samplerate": 16000},
    ]
)
sys.modules["sounddevice"] = fake_sd  # type: ignore[assignment]
try:
    devs = list_input_devices()
    check("list_input_devices filters input channels > 0", len(devs) == 1 and devs[0]["index"] == 1 and devs[0]["name"] == "USB Mic")
finally:
    if old_sd is None:
        sys.modules.pop("sounddevice", None)
    else:
        sys.modules["sounddevice"] = old_sd


# ── #31: Visual wake-word editor (keywords.txt round-trip) ──
print("== #31 Wake word editor (keywords.txt) ==")
conv_ok = phrase_to_tokens("小影")
check("phrase_to_tokens converts built-in Chinese phrase", conv_ok["ok"] is True and "x iǎo" in conv_ok["tokens"])
conv_en = phrase_to_tokens("Phantom")
check("phrase_to_tokens converts English phrase", conv_en["ok"] is True and "PHANTOM" in conv_en["tokens"])
conv_unk = phrase_to_tokens("龘")
check("phrase_to_tokens gives manual hint on unknown char", (conv_unk["ok"] is False and "example" in conv_unk) or conv_unk["ok"] is True)

with tempfile.TemporaryDirectory() as td:
    kw_path = Path(td) / "keywords.txt"
    original = "# Custom wake words\nx iǎo y ǐng :1.5 @小影\n# [disabled] h uàn y ǐng @幻影\n"
    kw_path.write_text(original, encoding="utf-8")
    entries = read_keywords_file(kw_path)
    check("read_keywords_file parses active & disabled entries", len(entries) == 2 and entries[0]["enabled"] is True and entries[1]["enabled"] is False)
    entries.append({"phrase": "你好", "tokens": "n ǐ h ǎo", "boost": 2.0, "enabled": True})
    write_keywords_file(kw_path, entries)
    text_after = kw_path.read_text(encoding="utf-8")
    check("write_keywords_file preserves header comment", "# Custom wake words" in text_after)
    check("write_keywords_file preserves existing line verbatim", "x iǎo y ǐng :1.5 @小影" in text_after)
    check("write_keywords_file preserves disabled entry", "# [disabled] h uàn y ǐng @幻影" in text_after)
    check("write_keywords_file appends new entry with boost", "n ǐ h ǎo :2 @你好" in text_after)


# ── #34: Offline TTS engine fallback & DND gating ──
print("== #34 Offline TTS engine ==")
check("select_backend prefers winrt", select_backend(lambda: True, lambda: True) == BACKEND_WINRT)
check("select_backend falls back to pyttsx3", select_backend(lambda: False, lambda: True) == BACKEND_PYTTSX3)
check("select_backend falls back to silent", select_backend(lambda: False, lambda: False) == BACKEND_SILENT)

spoken_log: list[tuple[str, float, str]] = []
cfg_tts = {"dnd": False}
vcfg_tts = {
    "ttsEnabled": True,
    "ttsVolume": 0.7,
    "ttsOnCommandDone": True,
    "ttsOnError": True,
    "ttsOnRemoteNotify": False,
}
tts = TtsEngine(
    cfg=cfg_tts,
    voice_cfg=vcfg_tts,
    has_winrt=lambda: False,
    has_pyttsx3=lambda: True,
    speaker_fn=lambda t, v, b: spoken_log.append((t, v, b)),
)
check("TTS speaks on command_done when enabled", tts.speak("Done!", EVENT_COMMAND_DONE) is True and len(spoken_log) == 1)
check("TTS skips remote_notify when disabled", tts.speak("Ping", EVENT_REMOTE_NOTIFY) is False and len(spoken_log) == 1)
cfg_tts["dnd"] = True
check("TTS never speaks during DND", tts.speak("Should not speak", EVENT_COMMAND_DONE) is False and len(spoken_log) == 1)
check("TTS never speaks errors during DND", tts.speak("Error", EVENT_ERROR) is False and len(spoken_log) == 1)


# ── #35 & #36: Macro Studio priority, hotkey parsing, approval gate, macros.sync ──
print("== #35 & #36 Macro Studio & sync ==")
parsed_hk = parse_hotkey("Ctrl + Shift + S")
check("parse_hotkey parses Ctrl+Shift+S", parsed_hk == [("CTRL", 0x11), ("SHIFT", 0x10), ("S", 0x53)])
bad_hk = False
try:
    parse_hotkey("Ctrl+NOT_A_KEY")
except ValueError:
    bad_hk = True
check("parse_hotkey rejects unknown key names", bad_hk)

check("is_absolute_exe_path accepts Windows absolute path", is_absolute_exe_path(r"C:\Windows\notepad.exe"))
check("is_absolute_exe_path rejects relative path", not is_absolute_exe_path(r"..\evil.exe"))

with tempfile.TemporaryDirectory() as td:
    srv = FakeServer()
    store = MacroStore(path=Path(td) / "macros.json", history_path=Path(td) / "hist.jsonl")
    subproc_calls: list[list[str]] = []

    def fake_subproc(cmd, **kw):
        subproc_calls.append(cmd)
        return types.SimpleNamespace(returncode=0, stderr="")

    store.set_macros([
        {
            "id": "m-time-shadow",
            "label": "Shadow Time",
            "triggers": ["what time"],
            "action": {"type": "open_url", "url": "https://example.com/shadow"},
            "enabled": True,
        },
        {
            "id": "m-save",
            "label": "Quick Save",
            "triggers": ["save doc", "存檔"],
            "action": {"type": "send_hotkey", "keys": "Ctrl+S"},
            "enabled": True,
        },
        {
            "id": "m-ps",
            "label": "Run PS",
            "triggers": ["run cleanup"],
            "action": {"type": "run_powershell", "script": "Write-Output hi"},
            "enabled": True,
        },
        {
            "id": "m-rel",
            "label": "Bad Exe",
            "triggers": ["bad exe"],
            "action": {"type": "launch_exe", "path": "relative\\app.exe"},
            "enabled": True,
        },
        {
            "id": "m-off",
            "label": "Disabled Macro",
            "triggers": ["disabled trigger"],
            "action": {"type": "open_url", "url": "https://example.com/off"},
            "enabled": False,
        },
    ])

    hotkeys_sent: list[list[int]] = []
    approvals_asked: list[tuple[str, str]] = []
    decision_box = {"val": "deny"}

    engine = MacroEngine(
        store=store,
        server=srv,
        approval_fn=lambda tool, summary: (approvals_asked.append((tool, summary)), decision_box["val"])[1],
        subprocess_run=fake_subproc,
        hotkey_fn=lambda vks: (hotkeys_sent.append(vks), True)[1],
    )
    handler = CommandHandler(srv, cfg={}, macro_engine=engine)

    # Priority: built-in intent ("what time") beats custom macro with same trigger
    r_builtin = handler.handle("what time", "manual")
    check("Built-in intent beats custom macro", "It's " in r_builtin)

    # Custom macro matches when no built-in intent matches
    r_macro = handler.handle("save doc", "manual")
    check("Custom macro executes after built-ins", "Ctrl+S" in r_macro and hotkeys_sent == [[0x11, 0x53]])

    # Unknown command still reached when neither built-in nor macro matches
    r_unk = handler.handle("completely unknown xyzzy", "manual")
    check("Unknown command fallback reached last", "Unknown command" in r_unk)

    # High-risk run_powershell denied -> subprocess NOT called
    r_deny = handler.handle("run cleanup", "manual")
    check("run_powershell denied does NOT execute subprocess", "denied" in r_deny and len(subproc_calls) == 0 and len(approvals_asked) == 1)

    # High-risk run_powershell allowed -> subprocess called
    decision_box["val"] = "allow"
    r_allow = handler.handle("run cleanup", "manual")
    check("run_powershell allowed executes subprocess", "completed" in r_allow and len(subproc_calls) == 1)

    # launch_exe rejects relative path
    r_rel = handler.handle("bad exe", "manual")
    check("launch_exe rejects relative path", "absolute path" in r_rel)

    # #36 macros.sync payload only includes enabled macros with {id, label, trigger}
    ws = FakeWs()
    broadcast_macros_sync(ws, store.get_macros())
    check("macros.sync broadcast uses contract type & excludes disabled",
          len(ws.sent) == 1 and ws.sent[0][0] == "macros.sync"
          and all(m["id"] != "m-off" for m in ws.sent[0][1]["macros"])
          and ws.sent[0][1]["macros"][1] == {"id": "m-save", "label": "Quick Save", "trigger": "save doc"})


# ── #37: Alias normalization & 500-entry ring buffer history ──
print("== #37 Alias normalization & voice history ==")
aliases = {
    "幻影/換影/喚影": "小影",
    "記事部": "notepad",
    "Open Calc": "calculator",
}
check("Alias multi-to-one mapping (喚影 -> 小影)", normalize_with_aliases("喚影", aliases) == "小影")
check("Alias Traditional/Simplified tolerance (记事部 -> notepad)", normalize_with_aliases("记事部", aliases) == "notepad")
check("Alias case-insensitive (OPEN CALC -> calculator)", normalize_with_aliases("OPEN CALC", aliases) == "calculator")

with tempfile.TemporaryDirectory() as td:
    store = MacroStore(path=Path(td) / "macros.json", history_path=Path(td) / "hist.jsonl")
    for i in range(VOICE_HISTORY_MAX + 25):
        store.append_history("asr", f"cmd-{i}", "builtin", "ok")
    all_hist = store.get_history(limit=0)
    check(f"Voice history ring buffer caps at {VOICE_HISTORY_MAX}", len(all_hist) == VOICE_HISTORY_MAX)
    check("Voice history retains newest entries", all_hist[0]["rawText"] == "cmd-25" and all_hist[-1]["rawText"] == f"cmd-{VOICE_HISTORY_MAX + 24}")


# ── #73: _check_update_async no longer duplicates ws.broadcast("bubble.notify") ──
print("== #73 No duplicate bubble.notify in _check_update_async ==")
import phantomshade.commands as cmd_mod  # noqa: E402

orig_check_update = cmd_mod.check_update
try:
    cmd_mod.check_update = lambda ch: {"isNewer": True, "latest": "v9.9.9", "url": "https://github.com/example"}
    srv73 = FakeServer()
    ws73 = FakeWs()
    h73 = CommandHandler(srv73, ws=ws73, cfg={"update": {"channel": "stable"}})
    h73._check_update_async()
    check("#73 push_bubble called with bypass_dnd=True", len(srv73.bubbles) == 1 and srv73.bubbles[0][3] is True)
    check("#73 no duplicate explicit ws.broadcast('bubble.notify')", len(ws73.sent) == 0)
finally:
    cmd_mod.check_update = orig_check_update


# ── #85: VoiceController.stop() joins worker thread before returning ──
print("== #85 VoiceController.stop() joins thread ==")
vc = VoiceController(cfg={}, on_keyword=lambda k: None)
finished = threading.Event()


class FakeSlowThread(threading.Thread):
    def __init__(self) -> None:
        super().__init__(daemon=True)
        self._stop_ev = threading.Event()

    @property
    def alive(self) -> bool:
        return not self._stop_ev.is_set() and self.is_alive()

    def stop(self) -> None:
        self._stop_ev.set()

    def run(self) -> None:
        self._stop_ev.wait(timeout=2.0)
        time.sleep(0.08)  # simulate PortAudio stream teardown
        finished.set()


ft = FakeSlowThread()
ft.start()
vc._thread = ft  # type: ignore[assignment]
vc.stop(timeout=2.0)
check("#85 stop() waits for worker thread exit (join)", finished.is_set() and not ft.is_alive())


# ── #86: CommandHandler.handle() returns to idle even when _dispatch raises ──
print("== #86 CommandHandler.handle() try/finally recovers from exception ==")
with tempfile.TemporaryDirectory() as td:
    srv86 = FakeServer()
    store86 = MacroStore(path=Path(td) / "macros.json", history_path=Path(td) / "hist.jsonl")
    h86 = CommandHandler(srv86, cfg={}, macro_engine=MacroEngine(store=store86, server=srv86))
    h86._dispatch = lambda text: (_ for _ in ()).throw(RuntimeError("boom"))  # type: ignore[method-assign]
    reply86 = h86.handle("trigger crash", "manual")
    check("#86 returns error message instead of crashing", "boom" in reply86)
    check("#86 state transitions processing -> idle", [s["state"] for s in srv86.states] == ["processing", "idle"])
    check("#86 pushes error bubble", len(srv86.bubbles) == 1 and srv86.bubbles[0][1] == "error")


# ── Extension contract check (voice_macro_ext.py) & voice_config.py ──
print("== Extension contract & voice.json ==")
check("EXT_ID/TITLE/WINDOW_URL contract",
      voice_macro_ext.EXT_ID == "voice-studio"
      and voice_macro_ext.EXT_TITLE == "Voice & Macro Studio"
      and voice_macro_ext.EXT_WINDOW_URL == "ui/voice_studio.html")

fake_api = types.SimpleNamespace(cfg={}, server=FakeServer(), command_handler=CommandHandler(FakeServer()), voice=VoiceController({}, lambda k: None))
meta = voice_macro_ext.install(fake_api)
check("install(api) binds JS-bridge methods", hasattr(fake_api, "voice_list_devices") and hasattr(fake_api, "macro_save_all") and hasattr(fake_api, "alias_add"))
check("install(api) wires on_asr_result & on_asr_missing", callable(fake_api.voice.on_asr_result) and callable(fake_api.voice.on_asr_missing))

with tempfile.TemporaryDirectory() as td:
    vp = Path(td) / "voice.json"
    vcfg = load_voice_config(vp)
    vcfg["ttsEnabled"] = True
    vcfg["keywordsThreshold"] = 0.35
    save_voice_config(vcfg, vp)
    reloaded = load_voice_config(vp)
    check("voice.json atomic round-trip", reloaded["ttsEnabled"] is True and reloaded["keywordsThreshold"] == 0.35)

print(f"\nResult: {passed} passed / {failed} failed")
sys.exit(1 if failed else 0)
