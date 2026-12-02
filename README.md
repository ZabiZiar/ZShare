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
