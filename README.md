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

In Windows, choose **Show connection QR** to start ZShare’s temporary Wi-Fi Direct hotspot. On Android tap **Scan PC QR**, scan the code and approve the Android connection prompt. This mode requires neither a router nor an existing shared network. Keep the QR private. It expires after two minutes.

If the Windows adapter cannot host Wi-Fi Direct, **Connect to phone** still scans a phone-hosted Direct Link QR. Choose **Use existing Wi-Fi** if both devices are already on the same local network. If Windows asks whether to allow ZShare on the local network, review and approve the prompt for this connection.

The Windows EXE includes the Wi-Fi Direct helper. When running from source, publish `desktop/hotspot/ZShare.Hotspot.csproj` for Windows x64 and place `ZShare.Hotspot.exe` at the repository root. The CI workflow checks pairing and builds both apps. The Windows and Android radio behavior requires physical hardware.

### Connection, storage and transfer diagnostics

- On Android, use **Connection checks** to open the system Wi-Fi panel or request Bluetooth activation. Bluetooth is optional and does not carry ZShare transfers. Returning from the Wi-Fi panel resumes a connection action when possible.
- On Windows, the dashboard displays radio and service states, including WLAN AutoConfig and Bluetooth Support Service. Windows settings remain in control of the radios.
- **Storage** shows mounted volume capacity, used space and free space. Android categories cover readable MediaStore photos, videos and audio. Windows classifies files from a bounded scan of local disks, removable volumes and RAM disks. Protected files, apps, system data and unscanned files may be included in **Other / unclassified**.
- The transfer panel shows per-file bytes, smoothed throughput and estimated time remaining. The estimates use measured payload throughput. The quoted speeds in any software loopback measurement do not represent actual Wi-Fi speed.

### Windows Menu and compact connection QR

The Windows **Menu** opens Connection, Transfer files, Storage, Connection checks and Recent transfers as sections in the main window. Its Storage cards show used, free and total space, with a single segmented bar for the readable categories.

The PC QR is displayed in the main window on a white background with a quiet zone. The compact alphanumeric code uses fewer QR modules than the former JSON format. Update both apps to scan the new code. Android 7.2 also accepts Windows's earlier QR formats.
