# Security Policy

## Reporting a vulnerability

Please report security issues privately through GitHub's **Security advisories**
for this repository. Do not open a public issue for a vulnerability that could
expose local files, bypass the loopback boundary, or execute untrusted media.

Include the affected version, operating system, reproduction steps, and the
smallest harmless sample that demonstrates the issue. Please allow time for a
fix before public disclosure.

## Threat model

Persian Subtitles Creator is a local application. It binds the web service to
`127.0.0.1` by default, has no telemetry, and never sends media or transcripts
to a remote service. An explicit model download is the only expected outbound
request.

The project treats media files and model folders as potentially untrusted
input. Vulnerabilities in FFmpeg, PyAV, CTranslate2, or downloaded model files
remain upstream concerns, but this project should fail safely and must not
silently disable its local-only protections.

## Supported versions

Security fixes are applied to the latest release on the `main` branch.
