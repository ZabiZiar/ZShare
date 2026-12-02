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

## Try Direct Link

Download and extract the current Android APK and Windows EXE preview artifacts from GitHub Actions. Both devices need the same preview revision.

1. On the phone, tap **Connect to PC** and grant the Wi-Fi permission if Android asks.
2. On Windows, click **Connect to phone** and scan the phone's QR. With no camera, open a QR photo taken directly from the phone. Treat the QR as private. It expires after two minutes and authorizes a single pairing.
3. On the receiver, choose **Receive** and choose a destination on Windows. On the sender select **Send**. Android saves approved files in Downloads/ZShare. There are no manual network fields.
4. Click **Disconnect** when finished. Windows removes the temporary network profile. Android stops its temporary hotspot.

Direct Link needs compatible Android hotspot and Windows WLAN hardware. Windows may temporarily switch away from its Internet connection. Transfers use authenticated TLS with the exchanged certificates. The previews are development builds. Use a verified distribution channel for production.

### Scan the Windows QR

With both devices on the same local Wi-Fi, choose **Show connection QR** on Windows, then **Scan PC QR** on Android. Choose **Open camera**, photograph the code and confirm the photo, or use **Choose image** to open an existing QR photo. The QR is valid for two minutes and is used once. This route uses the existing local network and needs no Android hotspot. Both apps must be updated to this revision. If Windows requests network access, allow ZShare on the private network you are using.
