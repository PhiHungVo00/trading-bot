#!/usr/bin/env bash
# Build and launch the candidate on a disposable, already booted Android emulator.
set -euo pipefail
if [[ $# != 3 ]]; then
  echo "Usage: ANDROID_SERIAL=emulator-NNNN bash $0 CANDIDATE_CHECKOUT WHEEL EVIDENCE_DIR" >&2
  exit 2
fi
candidate=$(realpath "$1")
wheel=$(realpath "$2")
mkdir -p "$3"
evidence=$(realpath "$3")
: "${ANDROID_HOME:?Set ANDROID_HOME to the Android SDK directory}"
: "${ANDROID_SERIAL:?Select a disposable Android emulator explicitly}"
if [[ ! $ANDROID_SERIAL =~ ^emulator-[0-9]+$ ]]; then
  echo "Select a disposable emulator. This script installs an APK." >&2
  exit 2
fi
export PATH="$ANDROID_HOME/platform-tools:$PATH"
if [[ $(adb shell getprop sys.boot_completed | tr -d '\r') != 1 ]]; then
  echo "The selected emulator has not booted." >&2
  exit 2
fi
work=$(mktemp -d)
forwarded=false
cleanup() {
  if [[ $forwarded == true ]]; then
    adb reverse --remove tcp:8770 >/dev/null 2>&1 || true
  fi
  rm -rf -- "$work"
}
trap cleanup EXIT
if adb reverse --list | grep -q 'tcp:8770'; then
  echo "TCP 8770 is already forwarded on this device. Use a clean emulator." >&2
  exit 2
fi
bash "$candidate/apps/android/build-debug.sh" "$evidence" 2>&1 | tee "$evidence/build.log"
(cd "$evidence" && sha256sum --check SHA256SUMS)
python -I -m venv "$work/venv"
"$work/venv/bin/python" -I -m pip --disable-pip-version-check install --no-deps --no-index "$wheel"
# Fail if installation is rejected. The app's UI smoke opens the native start
# screen, taps the real control, then checks the forwarded web pairing screen.
adb install "$evidence/Paper-Lab-debug.apk" | tee "$evidence/install.log"
grep -Fxq Success "$evidence/install.log"
forwarded=true
(cd "$work" && "$work/venv/bin/python" -I "$candidate/apps/android/smoke-emulator.py" \
  "$evidence/pairing.png") | tee "$evidence/launch.log"
