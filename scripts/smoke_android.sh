#!/usr/bin/env bash
# PhantomShade Android Smoke Test Runner (#83)
#
# Runs locally against a connected USB/ADB device or Android Emulator
# (e.g. Poco F7 or CI emulator) to install an APK, launch MainActivity,
# optionally run deterministic Monkey smoke events, and fail on crashes/ANRs.
#
# NOTE: This skeleton script is NOT run in GitHub Actions build.yml.
#       See docs/E2E_TEST_PLAN.md for instrumentation test specs.

set -euo pipefail

APK_PATH=""
SERIAL=""
PKG="com.hwanshen.phantomshade"
ACTIVITY=".MainActivity"
MONKEY_EVENTS=60
RUN_MONKEY=1
OUT_DIR="/tmp/phantomshade-android-smoke"
DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: scripts/smoke_android.sh [options]

Options:
  --apk <path>             Path to APK to install (optional if already installed)
  --serial <id>            ADB device serial (passed as -s <id>)
  --pkg <name>             Android applicationId (default: com.hwanshen.phantomshade)
  --activity <name>        Launcher activity (default: .MainActivity)
  --monkey-events <N>      Number of Monkey smoke events (default: 60)
  --no-monkey              Skip Monkey stress events (launch + logcat check only)
  --out-dir <dir>          Directory for logcat.txt & screenshot.png
  --dry-run                Print planned ADB commands without executing
  -h, --help               Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apk)
      APK_PATH="${2:-}"
      shift 2
      ;;
    --serial)
      SERIAL="${2:-}"
      shift 2
      ;;
    --pkg)
      PKG="${2:-}"
      shift 2
      ;;
    --activity)
      ACTIVITY="${2:-}"
      shift 2
      ;;
    --monkey-events)
      MONKEY_EVENTS="${2:-60}"
      shift 2
      ;;
    --no-monkey)
      RUN_MONKEY=0
      shift
      ;;
    --out-dir)
      OUT_DIR="${2:-/tmp/phantomshade-android-smoke}"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

ADB_CMD=(adb)
if [[ -n "$SERIAL" ]]; then
  ADB_CMD+=(-s "$SERIAL")
fi

run_step() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '[dry-run]'
    printf ' %q' "$@"
    printf '\n'
    return 0
  fi
  "$@"
}

if [[ "$DRY_RUN" -eq 0 ]]; then
  if ! command -v adb >/dev/null 2>&1; then
    echo "ERROR: adb not found on PATH. Install Android platform-tools first." >&2
    exit 1
  fi
  STATE="$("${ADB_CMD[@]}" get-state 2>/dev/null || true)"
  if [[ "$STATE" != "device" ]]; then
    echo "ERROR: No online ADB device detected (state='$STATE'). Connect phone or pass --serial." >&2
    "${ADB_CMD[@]}" devices -l >&2 || true
    exit 1
  fi
fi

mkdir -p "$OUT_DIR"

if [[ -n "$APK_PATH" ]]; then
  if [[ ! -f "$APK_PATH" && "$DRY_RUN" -eq 0 ]]; then
    echo "ERROR: APK not found: $APK_PATH" >&2
    exit 1
  fi
  echo "==> Installing APK: $APK_PATH"
  run_step "${ADB_CMD[@]}" install -r -t "$APK_PATH"
fi

echo "==> Clearing logcat buffer"
run_step "${ADB_CMD[@]}" logcat -c

echo "==> Force-stopping previous instance & launching $PKG/$ACTIVITY"
run_step "${ADB_CMD[@]}" shell am force-stop "$PKG"
run_step "${ADB_CMD[@]}" shell am start -W -n "${PKG}/${ACTIVITY}"
if [[ "$DRY_RUN" -eq 0 ]]; then
  sleep 3
fi

if [[ "$RUN_MONKEY" -eq 1 && "$MONKEY_EVENTS" -gt 0 ]]; then
  echo "==> Running Monkey smoke ($MONKEY_EVENTS events, seed=42)"
  run_step "${ADB_CMD[@]}" shell monkey -p "$PKG" --pct-syskeys 0 --throttle 150 -s 42 "$MONKEY_EVENTS" || true
  if [[ "$DRY_RUN" -eq 0 ]]; then
    sleep 2
  fi
fi

LOG_FILE="${OUT_DIR}/logcat.txt"
SHOT_FILE="${OUT_DIR}/smoke_screen.png"

echo "==> Capturing logcat -> $LOG_FILE"
if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[dry-run] ${ADB_CMD[*]} logcat -d > $LOG_FILE"
  echo "[dry-run] ${ADB_CMD[*]} exec-out screencap -p > $SHOT_FILE"
  echo "OK: Android smoke dry-run complete."
  exit 0
fi

"${ADB_CMD[@]}" logcat -d -v time > "$LOG_FILE"
"${ADB_CMD[@]}" exec-out screencap -p > "$SHOT_FILE" 2>/dev/null || rm -f "$SHOT_FILE"

echo "==> Checking logcat for FATAL EXCEPTION / AndroidRuntime / ANR"
if grep -E "FATAL EXCEPTION|AndroidRuntime:.*${PKG}|ANR in ${PKG}" "$LOG_FILE" >/dev/null 2>&1; then
  echo "FAIL: Crash or ANR detected in $LOG_FILE:" >&2
  grep -n -C 5 -E "FATAL EXCEPTION|AndroidRuntime:.*${PKG}|ANR in ${PKG}" "$LOG_FILE" | head -n 60 >&2 || true
  exit 1
fi

PID="$("${ADB_CMD[@]}" shell pidof "$PKG" 2>/dev/null | tr -d '\r\n' || true)"
if [[ -z "$PID" ]]; then
  echo "WARN: $PKG process not currently active after smoke; verify logcat for silent exit."
else
  echo "OK: $PKG running cleanly (PID=$PID)."
fi

echo "OK: Android smoke finished with 0 fatal exceptions (logs: $LOG_FILE)."
