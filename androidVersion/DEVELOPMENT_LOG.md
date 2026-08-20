# Virtual Meow Cat Cam — Android Development Log

Date: 2026-08-20
Project: /Users/burakozturk/Utils/virtualmeowcatcam/androidVersion

## Purpose
This Android app is a native Kotlin implementation of the desktop gesture-controlled cat meme camera. It uses CameraX + MediaPipe Tasks Vision to detect hand/face gestures and overlays a meme image or animated video frame on the live camera preview.

## Verified project status
The project was successfully verified to compile with Java 17 and Gradle.

Verified command:

```bash
export JAVA_HOME="/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home"
export PATH="$JAVA_HOME/bin:$PATH"
cd /Users/burakozturk/Utils/virtualmeowcatcam/androidVersion
gradle :app:compileDebugKotlin --console=plain
```

Result:

```text
BUILD SUCCESSFUL in 1s
```

## APK build
The APK was built successfully and is available at:

```text
androidVersion/app/build/outputs/apk/debug/app-debug.apk
```

Verified command:

```bash
export JAVA_HOME="/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home"
export PATH="$JAVA_HOME/bin:$PATH"
cd /Users/burakozturk/Utils/virtualmeowcatcam/androidVersion
gradle :app:assembleDebug --console=plain
```

Result:

```text
BUILD SUCCESSFUL in 11s
```

## Important environment setup notes
- Android build requires Java 17+.
- Gradle must be launched while JAVA_HOME points at the Java 17 JDK.
- The SDK path was set in a local.properties file inside the project root. Current value:

```properties
sdk.dir=/opt/homebrew/share/android-commandlinetools
```

## Project layout
- app/src/main/java/com/virtualmeowcatcam/
  - MainActivity.kt
  - MediaPipeAnalyzer.kt
  - GestureState.kt
  - MemeRenderer.kt
  - MemeCatalog.kt
  - ProcessedFrameSink.kt
- app/src/main/assets/
  - hand_landmarker.task
  - face_landmarker.task
  - memes/...
  - memes/spin cat.mov

## Known implementation notes
- The app uses CameraX preview + ImageAnalysis.
- MediaPipe hand and face landmark detectors run on each camera frame.
- The gesture logic is mirrored from the Python desktop app and lives in GestureState.kt.
- Meme rendering is performed in MemeRenderer.kt.
- The spin asset is intentionally preserved as the original MOV file and is handled as an animated frame source rather than assuming MP4-only support.
- Public Android SDKs cannot generally publish a system-wide virtual camera to the host OS; this app is primarily a native in-app camera overlay preview, which is the practical fallback unless device-specific privileged integration is used.

## Next development tasks
1. Validate on a real Android device/emulator to tune gesture thresholds and camera orientation.
2. Improve the output sink abstraction if a device-specific virtual camera or bridge is added later.
3. Consider adding live debug overlays and more gesture tuning controls.
4. Optionally create a release APK and signing config when ready to distribute.

## Useful commands for later
```bash
cd /Users/burakozturk/Utils/virtualmeowcatcam/androidVersion
export JAVA_HOME="/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home"
export PATH="$JAVA_HOME/bin:$PATH"

gradle :app:compileDebugKotlin --console=plain
gradle :app:assembleDebug --console=plain
```

## Known issue / caveat
The Android SDK toolchain is installed via Homebrew command-line tools in /opt/homebrew/share/android-commandlinetools. If the environment is reset later, re-install the Android SDK packages and set local.properties again.

## Current crash status
The current debug build crashes immediately after the app is granted camera permission. This is the highest-priority issue to investigate next. The likely focus is the camera lifecycle / analysis initialization path after permission acceptance, especially the MediaPipe analyzer and the ImageAnalysis setup in MainActivity.kt.
