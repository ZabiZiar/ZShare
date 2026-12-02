# Integration status

ZShare V7 is a development preview. Desktop and Android support manual certificate pairing and one file per authenticated connection. Both senders prepare the SHA-256 offer before opening TLS. The desktop progress view accumulates payload bytes and reports speed and estimated time remaining.

Android writes incoming payloads to a pending Downloads/ZShare entry. It publishes the entry after verifying its digest and sends completion after publication. Earlier versions stored private received copies. This change applies to new transfers.

The Linux Kotlin test suite includes a Python/JVM mutual-TLS round trip over loopback. It uses python3 and OpenSSL on PATH and exercises the production transfer sessions in both directions. This checks protocol interoperability independently of Android Keystore, MediaStore and the physical Wi-Fi link.

Run the desktop suite with `python -m unittest discover -s tests -v` and the Kotlin suite with `gradle -p android :core:test` (Gradle 8.10.2, JDK 17, Android SDK 35). The Android Preview APK and Windows Preview EXE workflows package development builds.

Open release gates include physical-device transfers, interruption recovery, background transfers, discovery and QR pairing in the application UIs, large-file and disk-exhaustion tests, and measured Wi-Fi throughput. Desktop receive requires a destination filesystem supporting hard links.
