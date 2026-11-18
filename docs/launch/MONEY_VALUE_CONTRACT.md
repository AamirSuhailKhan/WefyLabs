# Finite money value boundary

18 November 2026 local checkpoint. Local code/tests; L0 RED / L1 BLOCKED / L2 EXTERNAL_BLOCKED.

Both existing money types now reject non-finite Decimal amounts, invalid ASCII currency labels and unbounded/non-integer precision. Shared computation controls allow precision0..12, at most256coefficient digits, nonzero adjusted exponents within-128..128, and string inputs up to256characters. Those are local implementation bounds, not currency metadata, database-column validation, available funds or verified account charges.

Billing Money requires an explicit currency for new amounts and integer minor-unit conversion. A copy inherits its recorded currency and precision; an explicit different currency is rejected instead of silently ignored. An explicit valid precision changes only the new copy. Booleans are not minor units, quantities or duration inputs. The value cannot be mutated or have fields deleted after hashing.

The earlier nine-entry table has now been replaced by the pinned primary-reference facts in [FX_PRECISION_REFERENCE.md](FX_PRECISION_REFERENCE.md), without guessed country/currency mappings. Missing exponent entries raise an unavailable/configuration error in minor-unit conversion, default rounding and currency formatting; no default2is substituted. A syntactically valid label alone does not verify ISO status or currency support. Current account/quote support and wider historical reference coverage remain separate requirements.

Arithmetic uses a private fixed512-digit Decimal context with HALF_UP constructor rounding. Quantization and arithmetic do not inherit the caller's rounding, precision or trap settings. Non-finite operands are rejected before computation. Copies/rounding and successful configured-currency arithmetic retain the existing object API. Billing Money continues to reject float inputs. The separate GlobalMoney.of convenience factory still accepts finite floats through its documented decimal-string bridge; that is not proof that every financial caller is free of floats or represents an authoritative price.

Initial9checks reproduced45failure entries and9errors, including subtests. First9pass after repair. Expanded12reproduced the copy-argument defect, then exposed an explicit-None/default distinction during repair; both failed snapshots are retained. A thirteenth check reproduced implicit INR selection. Final13checks pass with explicit currency. The first frozen related selection has86pass/1message-contract failure; the original actionable float-rejection message was restored without changing that assertion. Final related/combined results are recorded separately when complete.

Still open: broader currency/FX quote policies and dated reference coverage, complete authoritative currency/FX metadata and reconciliation, linked calculator/caller policies and persistence limits, scalar equality/hash semantics, actual invoice/payment/provider acceptance, and the complete current backend. This scoped boundary does not certify all accounting arithmetic, tax/legal rules, precision across every domain or actual financial outcomes.


Final selected verification:87related backend tests pass;334combined PostgreSQL tests pass. Both record source digest88183ad9256beea226945d972f5c81ac16e2012fd1f87ac272101e7753b86968. Evidence:money-values-existing-final.xml/invocation and money-values-combined-postgres.json. No full-suite/provider acceptance claim.
