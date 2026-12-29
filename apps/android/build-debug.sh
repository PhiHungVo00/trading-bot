#!/usr/bin/env bash
# Free SDK-only debug build. Each run uses a disposable signing key (not a store identity).
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sdk=${ANDROID_HOME:?Set ANDROID_HOME to the installed Android SDK}
bt=${ANDROID_BUILD_TOOLS:-"$sdk/build-tools/35.0.0"}
jar="$sdk/platforms/android-35/android.jar"
out=${1:-"$PWD/build"}
mkdir -p "$out"
out=$(cd "$out" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp/classes" "$tmp/dex"
"$bt/aapt2" compile --dir res -o "$tmp/res.zip"
"$bt/aapt2" link --manifest AndroidManifest.xml -I "$jar" --min-sdk-version 26 --target-sdk-version 35 -o "$tmp/app.apk" "$tmp/res.zip"
# JDK 17+ module API works with JDK distributions that omit a separate javac executable.
java -m jdk.compiler/com.sun.tools.javac.Main -source 8 -target 8 -bootclasspath "$jar:$bt/core-lambda-stubs.jar" -d "$tmp/classes" src/dev/paperlab/control/MainActivity.java
(cd "$tmp/classes" && zip -q -r "$tmp/classes.jar" .)
"$bt/d8" --min-api 26 --lib "$jar" --output "$tmp/dex" "$tmp/classes.jar"
(cd "$tmp/dex" && zip -q "$tmp/app.apk" classes.dex)
"$bt/zipalign" -p -f 4 "$tmp/app.apk" "$tmp/aligned.apk"
export PAPER_KEY_PASS
PAPER_KEY_PASS=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
keytool -genkeypair -alias paper-ci -keystore "$tmp/debug.p12" -storetype PKCS12 -storepass:env PAPER_KEY_PASS -keypass:env PAPER_KEY_PASS -dname "CN=Paper Lab Disposable Test" -keyalg RSA -keysize 2048 -validity 30
"$bt/apksigner" sign --ks "$tmp/debug.p12" --ks-pass env:PAPER_KEY_PASS --out "$out/Paper-Lab-debug.apk" "$tmp/aligned.apk"
"$bt/apksigner" verify --verbose "$out/Paper-Lab-debug.apk"
(cd "$out" && sha256sum Paper-Lab-debug.apk > SHA256SUMS)
