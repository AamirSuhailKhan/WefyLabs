# Shipping image consent default verification

API image aa23b113d9060885dd277d6ea40859c27ef3ed9244d5a41af3177de53827054e is built from committed repair4ca5c52. Its1146exported Git blobs and1142packaged source hashes match;99production dependency pins and the isolated runtime checks pass. Owned build context and probe container removal are verified.

The actual default entrypoint reaches readiness against the existing owned synthetic PG/Redis. All9HTTP liveness/readiness/auth-required/surface-denial/no-store cases pass. The independent shipping image/runtime/current-source review passes. No startup DDL/migrations, provider credentials or background worker are enabled.

The unchanged rolled-back default probe uses the same retained labelled fixture and child code across old and new images. The old image stores OPTED_IN and evaluates GRANTED/true. The new image stores PENDING and evaluates UNKNOWN/false. Both transactions finish with0selected consent rows, without commit, send or worker execution. Independent code/artifact/ownership/readiness/cleanup/container-network absence comparison passes. Existing consent records are not rewritten or retrospectively validated.

The final fresh committed4ca5c52 Next15.5.29 frontend/APIaa23 pair completes42real browser conditions and11selected SQL checks in one parent, with273committed source hashes unchanged,22fresh lock pins, owned cleanup and an independent raw Git/lock/runtime/artifact review. Three1440/375/logout captures are inspected; mobile fits without horizontal overflow. Current code already passes875V6methods0failures/errors/skips atf51e226d and pinned91methods/116subtests/108testpins/1381source-file review. The shipping99production pins and native108test pins have different scopes. The2pre-existing unused-import lint findings remain isolated and unchanged.

Broader defaults/history/schema, current full backend, approved worker/provider lane, Linux frontend shipping, recovery/load/manual accessibility/operators/business/source rights remain OPEN. L0 RED; L1 BLOCKED; L2 EXTERNAL_BLOCKED. No push, deployment or external message action occurred.
