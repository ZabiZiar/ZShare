# Integration status

ZShare V7 is a development preview. Desktop and Android support manual certificate pairing and one file per authenticated connection. The file picker accepts up to 100 files in one batch. Set the same expected count on the receiver. Each file uses a fresh authenticated connection, and completed files survive rejection or failure later in the batch. Stop after current file ends a batch between files and exits an idle listener. Both senders prepare the SHA-256 offer before opening TLS. The desktop progress view accumulates payload bytes and reports speed and estimated time remaining.

Android writes incoming payloads to a pending Downloads/ZShare entry. It publishes the entry after verifying its digest and sends completion after publication. Earlier versions stored private received copies. This change applies to new transfers.

The Linux Kotlin test suite includes a Python/JVM mutual-TLS round trip over loopback. It uses python3 and OpenSSL on PATH and exercises the production transfer sessions in both directions. This checks protocol interoperability independently of Android Keystore, MediaStore and the physical Wi-Fi link.

Windows and Android advertise while waiting for a file. Choose Find nearby receiver on the sending device or enter the IP and port manually. Both apps display the public certificate as a QR code. Android scans with the camera, and Windows imports a QR image. Enter the independently verified fingerprint for the selected peer.

Run the desktop suite with `python -m unittest discover -s tests -v` and the Kotlin suite with `gradle -p android :core:test` (Gradle 8.10.2, JDK 17, Android SDK 35). The Android Preview APK and Windows Preview EXE workflows package development builds.

Open release gates include physical-device transfers, interruption recovery, background transfers, large-file and disk-exhaustion tests, and measured Wi-Fi throughput. Desktop receive requires a destination filesystem supporting hard links.

Each app keeps the latest 100 completed transfers on the device. The history records the filename, direction and completion time. The desktop and launcher use the original ZShare V6 logo.

This Android preview generates a new Keystore identity with TLS-compatible signing parameters. If upgrading an older preview, exchange and verify the Android certificate again.
