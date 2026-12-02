# ZShare V7

Offline, secure, bidirectional wireless file transfer for Windows and Android.

**Status: development foundation; not a release.**

## Architecture
- Windows: retain Python/PySide6 desktop UI where practical.
- Android: native Kotlin application.
- ZTP/1: versioned application protocol over authenticated TLS/TCP; benchmark QUIC before adoption.
- Discovery: DNS-SD/mDNS with explicit pairing and manual fallback.
- Files: opaque binary streams, bounded memory, 64-bit lengths, integrity verification, receiver consent.

## Milestones
1. Audit legacy desktop source and define interoperable protocol.
2. Implement authenticated bidirectional streaming and discovery.
3. Build native interfaces and interruption recovery.
4. Test throughput, integrity, memory, and interoperability on real devices.
5. GitHub Actions: Windows EXE and Android APK artifacts.

No internet is required for local transfers. Build dependencies may require internet. No throughput is guaranteed before benchmarking.

Keep signing keys, private files, and credentials out of Git.

## Try the development preview

1. Download the Android Preview APK or Windows Preview EXE artifact from a successful GitHub Actions run for the branch you want to test. Unzip the artifact on the target device.
2. Connect both devices to the same Wi-Fi network or hotspot. Exchange public certificate bundles in both directions. Android can scan the other screen, and the desktop app can read a QR image. Verify each SHA-256 fingerprint on the other device.
3. Start **Receive files**, choose the expected number of files, and select a destination folder on Windows. Android saves approved files in Downloads/ZShare.
4. On the sender, use **Find nearby receiver** or enter its IP and port. Select the files and send them. Each completed file is verified separately. **Stop after current file** ends a batch at a file boundary.

The Windows preview smoke test starts the packaged application with an isolated identity and checks a certificate QR round trip. The Android preview is a debug APK. Physical-device tests and production signing remain release gates.

### Direct Link (Android and Windows)

1. On Android, tap **Direct Link • show connection QR** and grant the Android Wi-Fi permission when prompted.
2. On Windows, click **Direct Link • connect to phone** and scan the phone QR with the PC camera. With no camera, open an image of the QR taken directly from your phone. Approve the switch to the temporary Wi-Fi network. Avoid sharing or retaining that image since it contains a temporary password.
3. Display **Show my pairing QR** on Windows and scan it with the Android app. Confirm **Pair** on the phone.
4. For a PC-to-phone transfer, tap **Receive files** on Android and choose the count. Choose **Send files** on Windows. Windows finds the receiving phone on the temporary network. For phone-to-PC, start Windows receive first and use Android **Find nearby receiver**.
5. End the session with **Stop Direct Link** on Android. Windows deletes its temporary WLAN profile when ZShare exits.

Direct Link requires a Wi-Fi adapter and support for Android local-only hotspot. Some PCs lack WPA3 support or have policies blocking WLAN profile changes. The local-only network may temporarily interrupt the PC's Internet connection.
