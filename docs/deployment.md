# Deployment notes

## Local live operation

Live mode is the default. A new live database contains an administrator only; it does not create sample cameras, zones, incidents, or simulated measurements. Use `AEGIS_MODE=demo` explicitly when you want the training animation and synthetic incident examples.

## Pairing phones

The dashboard issues a random single-use QR pairing token that expires after five minutes. The phone and server must be reachable on the same network. The phone browser then requests its camera and GPS permission and sends small JPEG frames to the server up to twice per second. The ingest token is temporary, per-camera, and expires after twelve hours. Stopping the phone invalidates its token; after a server restart, generate a fresh QR code.

Mobile browsers require a secure context for `getUserMedia()` and geolocation. Use trusted HTTPS on the computer's LAN IP, set `AEGIS_HOST=0.0.0.0`, `AEGIS_TLS_CERT`, `AEGIS_TLS_KEY`, and `AEGIS_PUBLIC_URL`, and allow the port through the private-network firewall. `localhost` on a phone means the phone, not the computer. Guest Wi-Fi isolation can block phone-to-computer connections.

For a local certificate, tools such as mkcert can create a certificate for the computer's LAN IP and localhost. Trust the tool's root CA on the phone. Never transfer the root CA private key. For field use, use certificates and key management approved by the venue's IT/security team.

## Field integration environment

Before connecting venue cameras, use a dedicated service account and network segment, a long random `AEGIS_SECRET_KEY`, strong administrator credentials, HTTPS, restricted firewall rules, OS-level database permissions, encrypted backups, and monitored storage. Do not publish the built-in server directly to the internet.

This is a single-process prototype using SQLite and a threaded standard-library HTTP service. A production deployment needs a maintained API gateway, PostgreSQL, secret management, role separation, rate limiting, metrics/log aggregation, backup/restore drills, and reviewed retention policies. Do not interpret a connected feed as validated emergency monitoring.

## Capacity and validation

Each configured camera currently loads its own detector and tracker. Begin with a small authorized set and measure per-feed camera age, detector latency, skipped frames, CPU/GPU memory, network throughput, and reconnect behavior. The phone sender is limited to about two frames per second and 640px width; four feeds can be displayed in the grid, but smooth inference on four cameras depends on host hardware. This prototype does not provide redundant workers, hardware decoding guarantees, GPS accuracy guarantees, or a service-level objective.

The possible-fall alert uses bounding-box shape, image position, and persistence only. It is a review cue, not a validated fall classifier or medical assessment. Fire/smoke sensors, fall/pose models, crowd-crush indicators, dispatch, and evacuation routing require separately validated integrations before a venue relies on them.
