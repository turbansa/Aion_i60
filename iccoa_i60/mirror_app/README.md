# ICCOA Mirror for Redmi 10C / Android 13

Experimental phone-side Mirror client for the GAC AION i60 ICCOA CarLink flow. It does not install anything in the head unit and does not use car ADB, root, CAN writes, firmware changes, USB accessory mode, Shizuku, or a dashboard shell.

## What is included

- Bluetooth LE discovery and the ICCOA ClientInfo/ServerInfo exchange.
- Wi-Fi Direct connection and ICCOA AUTH.
- CONTROL, MEDIA, SENSOR, RTSP/WFD, and UIBC listeners.
- Phone-screen H.264 encoding and AAC playback capture through Android MediaProjection.
- Optional vehicle touch through the user-enabled accessibility gesture API.
- A small native Android UI; no Compose, OpenHeadunit Lite, Android Auto, YouTube, USB, or native shell dependencies.

The reusable protocol and projection code is derived from AionLink Open X at commit `8caa10bc31a127a293706e06d95c66c990c16298` (Build 237 research snapshot). AionLink is GPL-3.0-or-later; the license is included in `LICENSE`. No proprietary APK, DEX, native library, keystore, VIN, or credential is included.

## Build

The project uses Android Gradle Plugin 8.9.1, Kotlin 2.1.20, Gradle 8.13, compile SDK 35, target SDK 35, and minimum SDK 29. Android 13 is the intended test target.

```bash
export JAVA_HOME=/path/to/jdk-21
export ANDROID_HOME=/path/to/android-sdk
gradle :app:assembleDebug
gradle test
```

In this research environment Gradle was invoked with the locally downloaded Gradle 8.13 binary because no wrapper distribution was cached. The generated debug APK is signed with the local Android debug key. It is not a Play Store release and has not been tested on a physical Redmi or in a vehicle.

## Use

1. Install the APK through the phone's normal unknown-apps installer.
2. Enable Bluetooth and Wi-Fi. Grant nearby-device, location/Wi-Fi, microphone, and notification permissions when requested.
3. Optionally enable **ICCOA Mirror: vehicle touch** in accessibility settings for car-originated touch and media keys.
4. Open ICCOA Mirror, tap **Find car**, select the car, and enter its six-digit code.
5. Allow **entire screen** capture when Android asks. A fresh grant is required for each connection; single-app capture can break audio.
6. Start CarLink/Mirror on the vehicle and wait for the RTSP/PLAY exchange.

The current minimal client requires Wi-Fi Direct (P2P), not access-point mode. It does not implement QUICK reconnect, persistent authentication keys, automatic reconnect, phone-volume muting, Android Auto, or app-specific YouTube/navigation playback. Audio capture depends on Android's playback-capture policy; some apps can opt out.

## Verification status

- Debug APK build: passed.
- Copied JVM protocol/projection tests: passed.
- APK signature and zipalign checks: passed.
- Physical Redmi 10C installation: not performed.
- AION i60 / firmware `GAC_T51_IDC_S003_260310_0742921_R` vehicle test: not performed.

The APK is a research artifact. Do not treat a successful build as proof of vehicle compatibility.
