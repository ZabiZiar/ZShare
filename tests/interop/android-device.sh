#!/usr/bin/env bash
set -euo pipefail
adb install -r android/app/build/outputs/apk/debug/app-debug.apk
adb install -r android/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
result=$(adb shell am instrument -w -r org.zshare.app.test/org.zshare.app.TransferInstrumentation)
echo "$result"
if ! grep -q 'INSTRUMENTATION_RESULT: zshare=verified' <<< "$result" ||
    ! grep -q 'INSTRUMENTATION_CODE: -1' <<< "$result"; then
    adb logcat -d -t 2000 -s AndroidRuntime:E
    exit 1
fi
