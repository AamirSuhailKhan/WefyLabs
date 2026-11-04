# Document ingestion security

Knowledge document uploads and version uploads require a clean ClamD result before storage or database mutation. The security file-scan endpoint reports `clean` only after this same gate. Other object-storage uploads currently perform structural checks; this change does not certify antivirus coverage for those paths.

## Configuration

Set server-only `CLAMAV_HOST`, `CLAMAV_PORT` (default3310) and `CLAMAV_TIMEOUT_SECONDS` (default10, maximum30). An unset host is `NOT_CONFIGURED`; it never means clean. There is no automatic test/development bypass. The application uses streamed bytes, not daemon-visible file paths.

ClamD TCP has no built-in authentication or encryption. Keep it on an isolated private network and maintain its signature databases and scan limits. See the [official ClamD protocol guide](https://docs.clamav.net/manual/Usage/ClamdProtocol.html) and [daemon operations documentation](https://docs.clamav.net/manual/Usage/Scanning.html). Engine/database version and signature freshness are not currently recorded or verified by this API.

The client permits at most four simultaneous scans per event loop. Its deadline includes waiting for a slot, connecting, streaming and reading the complete response. A clean result requires the exact single clean response and a closed connection. Missing configuration, timeout, transport errors, malformed/truncated/extra replies and scan-limit results fail closed. Found signatures reject the file. The configured daemon's stream limit must accommodate the application's25MiB maximum.

## Upload and parser behavior

- Knowledge uploads normalize supported MIME aliases and require the declared type to match the extension. Generic MIME types are resolved from a supported extension. Text documents require UTF-8 and cannot contain binary null bytes.
- Office validation bounds directory allocation before opening the ZIP. Limits:1000 entries,50MiB total expansion,16MiB per non-XML member,8MiB per XML member,200:1 expansion ratio, XML depth128 and200000 XML nodes per member. It reads members in bounded chunks and checks CRCs. It rejects unsafe/original filenames, duplicates, encryption, unsupported compression, inconsistent directory metadata, document-type mismatch, XML entity/DOCTYPE declarations, macro-enabled package types and vbaProject.bin parts. No members are extracted.
- These structural limits are resource policy and format validation, not a malware verdict. They can reject unusually large or complex legitimate files; policy changes require review and relevant regression checks.
- Scan evidence, including exact byte SHA256 and result, is saved in the parse job's `result_summary.malware_scan`. The parse worker preserves it when adding parsing metadata.
- Parser dependencies do not fall back to raw binary bytes as text. Invalid, partial, empty or inconsistent parse results mark the document/job failed and do not queue extraction or chunking. Permanent parse errors are not automatically retried.
- Supported single-frame JPEG/PNG/TIFF files are validated and sent to the actual OCR stage without fabricated text. Image metadata is limited to25million pixels. Multi-frame images require separate uploads. OCR is marked used only after a complete nonempty valid result; missing/broken OCR cannot mark a document parsed.

Knowledge endpoints return422 for invalid/rejected files,413 for oversized uploads and503 when scanning is unavailable. The security file-scan endpoint uses400 for invalid/rejected files,413 for size and503 for unavailable scanning. Existing documents remain accessible subject to their existing permissions; unavailable scanning is not proof that historical documents were scanned.

## Verification status

Native protocol/format checks verify actual local socket framing, byte preservation, checksums, fragmented/error/timeout replies, bounded archives/images and bounded concurrent scans (53passed). The recorded protocol server is a test boundary. A separate real ClamAV1.4.6 daemon with a synthetic-only signature database also passed clean-byte and actual synthetic-signature detection checks. This does not verify official signature databases or production detection coverage.

Packaged local PostgreSQL/HTTP/storage/ClamAV/Tesseract checks passed (11tests), including upload rejection before writes, scan evidence, actual OCR text, version concurrency, deletion races, stale parse jobs and tampered bytes. A separate real Celery parser-worker proof passed with eager execution disabled, an isolated Redis database and dedicated consumer queue. It verifies actual saved bytes, worker SUCCESS, independent PARSED/completed database state and two real correctly routed downstream messages. Only the initial queue destination is redirected for test isolation; no task body, result or broker is mocked. Exact own messages, result, file and tenant data were cleaned. Downstream/model stages were not consumed by this proof.

The frozen focused regression passed127tests; an additional real DOCX round-trip check preserves supplied paragraph/table text. Whole backend regression remains pending. No production scanner was configured or contacted. Production daemon configuration, maintained signatures and live connection acceptance remain owner-controlled.

Knowledge processing version races, durable stage publication/cleanup and broad upload antivirus coverage remain separate open work. Current checks do not certify those behaviors or overall production readiness.
