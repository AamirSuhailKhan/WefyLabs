# Current V6 regression evidence

First increment: evidence/security-before.json records3tests and6failures. After repair, evidence/security-after-v3.json records3passed; evidence/security-related.xml records13passed. HTTP tests use real synthetic JWT/DB, only get_db overridden. Comparison aliases reject all-foreign/mixed lists and preserve owned comparison; foreign book write is denied without mutation; owned write succeeds. Security assertions UNKNOWN; erasure local PII anonymized/suppressed with truthful PARTIAL response. Full erasure and all-path STOP still open.
