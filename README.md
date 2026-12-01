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
