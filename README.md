# Synthetic Android APK quality checks

A standalone black-box emulator harness. It contains only newly written synthetic PDF caller/provider code and a loopback mock IPP printer. It does not contain or build the target app's source or history.

Run manually with an exact draft release asset ID in this repository, expected SHA-256, package ID and version metadata. The workflow reads the draft asset through its repository-scoped token. If the token cannot access it, the job fails rather than publishing the asset or using a broad credential. The target APK is never committed, attached to an Actions artifact, or published by the workflow. Only screenshots of synthetic test screens are retained.

Checks cover repeated content-granted VIEW/SEND, caller-owned navigation, edited-preview Keep/discard, modal deferral, and an isolated loopback synthetic print job surviving another external share. The workflow never contacts a real printer. A failed assertion remains failed and is reviewable; genuine emulator/device evidence is required before any readiness claim.
