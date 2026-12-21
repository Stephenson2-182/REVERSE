# Investigation storage

## Catalog

[Migration 001](../src/reverse/storage/migrations/001.sql) defines the current catalog. It supersedes the proposed per-case file layout above. A single local database supports global case lookup. Composite case keys scope evidence, file digests, observations, estimates, snapshots and replay relationships. The files table holds exact BLOB bytes. Each evidence archive locator identifies a case and digest. The review field reflects current disposition. Recorded decisions and duplicate imports remain in audit. Only the case code and record IDs should be used for lookups.

Observation time is elapsed binary64 seconds. No clock transformation is implied. Each observation has one scalar measurement and an original record ordinal. Inputs and configs freeze versioned solver assumptions, selected row identities, provenance and numeric values using round-trip JSON. Diagnostics store residuals in selection order. Estimates store the full parameter vector, covariance, standard errors, intervals and transformed factor. Trajectory positions and pointwise half-widths use grid order. Velocity is constant in the parameter record. Failed runs keep diagnostics only. Snapshot immutability is enforced by the application API. Graph, event, advanced covariance and review revision tables remain proposals.

## Normalization

[Migration 002](../src/reverse/storage/migrations/002.sql) and the Python migration runner add normalization(cid, eid, revision, parser, rules, canonical, sha256, origin). The composite key binds each revision to one evidence registration. Revision 1 covers initial import or verified schema-1 migration. An explicit reclassification adds revision 2 without changing the archived BLOB or historical run inputs. The newest revision is checked against regenerated source and relational records.

## Document review

No schema change is required. A document_review audit event stores the evidence ID, decision, justification, source assessment, observations and limits. The most recent decision is projected only for unparsed records. Exclusion also sets the existing excluded flag. Numerical review remains pending for all other documentary decisions. Integrity failure takes precedence. Reclassification does not carry semantic approval into the numerical eligibility test. Historical records keep their input context, including the original qualitative eligibility set when available.

## Additional migrations

[Timeline](../src/reverse/storage/migrations/003.sql), [graph](../src/reverse/storage/migrations/004.sql) and [evaluation snapshots](../src/reverse/storage/migrations/005.sql) extend the original case catalog. Preserve a closed copy before opening an older catalog. See the [user guide](USER_GUIDE.md).
