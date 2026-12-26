#!/usr/bin/env bash
# Aniket Universal Typer — One-Click APK Build Script

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
ANDROID_DIR="$PROJECT_ROOT/android"

echo "=========================================================="
echo "   🚀 Building Aniket Universal Typer Android APK"
echo "=========================================================="

export JAVA_HOME="${JAVA_HOME:-/home/aniket-singh/jdk-17}"
export ANDROID_HOME="${ANDROID_HOME:-/home/aniket-singh/android-sdk}"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export PATH="$JAVA_HOME/bin:$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$PATH"

echo "JAVA_HOME:    $JAVA_HOME"
echo "ANDROID_HOME: $ANDROID_HOME"

cd "$ANDROID_DIR"
./gradlew assembleDebug

APK_SRC="$ANDROID_DIR/app/build/outputs/apk/debug/app-debug.apk"
DIST_DIR="$PROJECT_ROOT/release"
mkdir -p "$DIST_DIR"
cp "$APK_SRC" "$DIST_DIR/AniketUniversalTyper-debug.apk"

echo ""
echo "=========================================================="
echo "🎉 APK Build Successful!"
echo "APK Location: $DIST_DIR/AniketUniversalTyper-debug.apk"
echo "=========================================================="
echo "To install on your connected phone via ADB:"
echo "  adb install -r $DIST_DIR/AniketUniversalTyper-debug.apk"
echo "=========================================================="
