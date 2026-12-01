# ZTP/1 — draft

## Transport
Authenticated TLS 1.3 over TCP is the baseline. QUIC is a future benchmark candidate. Never silently downgrade to plaintext. Both peers may listen and initiate transfers. Pairing must verify peer certificate fingerprints through an authenticated out-of-band exchange (QR or verified code); persist trusted identities and allow revocation.

## Discovery
Advertise `_zshare._tcp.local.` via DNS-SD. Discovery metadata is untrusted. Advertise protocol version and port; never advertise secrets. Manual endpoint entry is a fallback.

## Framing
After TLS authentication, control frames use a 4-byte unsigned big-endian length followed by UTF-8 JSON (maximum 65536 bytes). Version 1 messages: hello, offer, accept, reject, complete, error. Offer contains transfer UUID, basename, byte length (decimal string, max signed 64-bit), and SHA-256 digest. Receiver explicitly accepts before payload. Payload is exactly the declared number of raw bytes, followed by a framed completion response. One file per connection initially; multiple files use a queue. Resume and multiplexing are deferred to negotiated extensions.

## Safety
Reject invalid lengths, traversal paths, reserved filenames and insufficient storage. Write to a temporary file in the selected destination; verify length and digest before atomic finalization. Never overwrite without consent or execute received files automatically. Apply timeouts, bounded concurrency and bounded buffers.

## Performance
Start with 256 KiB streaming buffers; benchmark 64 KiB through 4 MiB. Compare single and parallel streams, CPU, RAM, disk throughput and goodput against a network baseline. Compression is disabled initially. Report measured payload bytes per second, not link rate.

## Acceptance
Test both directions, empty files, Unicode names, unknown extensions, files above 4 GiB, rejection, disconnects, corrupt payloads and untrusted peers. No release until real Windows/Android interoperability is verified.
