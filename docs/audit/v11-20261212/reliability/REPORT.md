# V11 reliability follow-up

13 December 2026, Asia/Calcutta. The previous continuation matched all nine changed files and 1,456 backend inputs at resume. [Pre-change hashes](checkpoint.json) describe the eight files archived in ignored backups/v11/reliability.zip. [Current hashes](changed-source.json) also include the new package tests. To reverse this increment, compare the archive against current edits, restore only this increment's hunks and remove the added tests. No migration or production change.

## Dependency and packaging checks

The [original npm audit](../../../launch/evidence/v11-npm-before.json) reported 11 moderate findings in development dependencies. ESLint 9.39.5 stays within eslint-config-next's peer range. The TypeScript ESLint parser and plugin moved to 8.75.0. All non-development package entries matched the previous lock. Neither [full](../../../launch/evidence/v11-npm-after.json) nor [production-only](../../../launch/evidence/v11-npm-production.json) audit reported a finding. These are registry results at test time. ESLint 9 and Recharts 2 still emit lifecycle notices. Migrating past the current lint peer range or changing the chart library needs separate compatibility testing.

Windows tracing previously attempted to reproduce a directory junction and logged EPERM even on a zero exit. Web checks and the Recovery runner now install the lock into disposable snapshots with lifecycle scripts disabled and an empty user npm configuration. The check rejects missing standalone server or Next package files and traced-copy failures. Other snapshot consumers retain their existing link behavior. The developer's existing node_modules was left intact.

[Sixteen tooling tests](../../../launch/evidence/v11-reliability-tools.xml) passed including missing-package and trace-warning cases. The [Windows run](../../../launch/evidence/v11-web-locked.json) passed type checking, 157 specs, lint and production build. There were 22 lint warnings and zero traced-copy or EPERM warnings. The earlier Linux HTTP smoke used the prior lockfile.

## Worker resource measurements

The [first two-worker run](../../../launch/evidence/v11-parallel-memory.json) used exactly the previous serial backend inputs. Only the two-worker full suite was given 2,560 MiB. It kept two CPUs, file distribution, network isolation and the original 45-second test deadline. It passed 3,986 tests with 53 skips and 29 warnings in 2,547.99 seconds. The two-worker peak of 1,977,499,648 bytes exceeded the previous 1,536 MiB budget. The new limit had zero max events, swap peak and OOM kills. CPU throttling still occurred. Memory pressure is plausible. Earlier runs lack counters to establish one exclusive cause. The runner retains phases at least five seconds long and all failed phases.

## SQLite fixture lifetime

Two delayed aiosqlite worker warnings surfaced during consent and Celery lifecycle testing. A [direct Part 8 probe](../../../neon/evidence/v11-part8-before.xml) independently reproduced one opened connection and zero closes. The module fixture now disposes in finally. The membership test had an unreachable dispose and accepted arbitrary exceptions. It reuses the fixture and requires ForbiddenException with ORGANIZATION_MEMBERSHIP_REQUIRED. [Focused verification](../../../neon/evidence/v11-part8-after.xml) passed 79 tests with three deprecation warnings. The probe demonstrates a concrete leak. It cannot identify the exact historical thread.

## Controlled repeats and decisions

The [parallel repeat](../../../launch/evidence/v11-parallel-cleanup.json) retained the same 45-second deadline. One financial call and one command-center setup timed out. Both workers reported SQLAlchemy weak-reference cleanup within 0.22 seconds of each other. One delayed SQLite warning persisted. A [forced-collection trial](../../../launch/evidence/v11-parallel-gc-trial.json) spent 39.44 seconds in a single collection and produced a failed phase. It was stopped early and reverted. The [serial run](../../../launch/evidence/v11-verified-serial.json) passed the earlier timeout cases but measured only 429.55 operations per second against the 1,000 minimum in the mixed microbenchmark.

A benchmark-only collection experiment passed [11 focused checks](../../../launch/evidence/v11-reliability-replay.json) but its [full parallel execution](../../../launch/evidence/v11-reliability-full.json) timed out during collection in benchmark setup and during two unrelated calls. Forced garbage collection was removed completely. The microbenchmark still schedules the same 1,000 tasks, keeps its p99 and operations-per-second thresholds and now records both values in JUnit. The three samples measure local CPU and asyncio work. They cannot establish live customer capacity.

## Fresh-worker verification

The optional parallel command is `python scripts/research/v6_runtime/run_container_checks.py --suite backend --workers 2 --batches 6 --source-storage native-volume --label <new-label>`. It collects all tests first. It runs the microbenchmarks in a fresh group and distributes intact test files across six further groups. It rejects missing, repeated or substituted node IDs and propagates every group failure. The default scheduling and CI commands remain unchanged.

[Twenty-two verification tests](../../../launch/evidence/v11-bounded-tools.xml) passed. [Grouped run](../../../launch/evidence/v11-bounded.json) covered 4,039 unique test identities with zero missing or extra. Result was 3,985 passed, one failed, 53 skipped and 27 warnings. Peak container memory was 1,078,689,792 bytes. The benchmark measured 22,326 local operations per second and 0.116 ms p99. The qualification extraction case timed out in a SQLAlchemy collection callback. The log includes one late SQLite thread warning while running a Celery registration test. The origin of that connection remains unresolved. This mode helps isolate failures and limit memory. It has not met the parallel acceptance gate.

The [updated Chrome execution](../../../launch/evidence/v11-locked-chrome.json) on Chrome 158.0.8127.108 passed 112 Recovery checks with zero page errors and zero external page requests. The [workflow audit](../../../launch/evidence/v11-locked-chrome-invocation.json) passed 15 SQL checks. Owned API, relay, network and temporary resources were removed. The pre-existing synthetic PostgreSQL and Redis services were verified idle and returned to their original stopped state. Synthetic fixture rows remain in the owned database. No live providers, workers or hosted targets were used.

## Final acceptance and next investigation

The [serial baseline](../../../launch/evidence/v11-bounded-serial.json) passed 3,986 tests with zero failures, zero errors, 53 skips and 25 warnings in 2,954.48 seconds. No thread-exception warning appeared. The [JUnit results](../../../launch/evidence/v11-bounded-serial.xml) record 19,127 mixed local operations per second with a 0.119 ms p99. Run with `python scripts/research/v6_runtime/run_container_checks.py --suite backend --source-storage native-volume --label <new-label>`. The default remains serial.

[Closure](closure.json) verifies matching manifests, harness and all test names and skip reasons across the final serial and grouped runs. Both used 1,456 backend inputs. The 284 web inputs, 1,148 API inputs and ten changed files all matched. Owned cleanup succeeded. Warnings remain visible. Keep the two-worker gate open. The next diagnostic is a synchronized host paging and guest CPU trace on an isolated runner, with per-connection creation and close attribution for the SQLite warning. Neither higher memory nor smaller groups alone reliably prevented timeouts. No further deadline changes or automatic retries were used.

Hosted Neon remains blocked by missing approved disposable configuration, identity and budget. An administrator can supply the paths to ignored configuration and authorization files without sharing credentials. Preview boundaries, L0 RED / L1 BLOCKED / L2 EXTERNAL_BLOCKED and the production and commercial restrictions remain unchanged.
