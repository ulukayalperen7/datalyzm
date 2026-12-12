# 0001 — Conditional direct upload and asynchronous profiling

Accepted on 2026-12-12.

Use S3 SigV4 PUT with a signed content length and `If-None-Match: *`. FastAPI commits metadata before disclosing the URL. S3 starts a separate analyzer, which uses DynamoDB conditional updates for leases and completion. Keep only a bounded JSON profile in the owning item's record. Store the source CSV in S3.

Proxying the upload through the API would increase request size, duration, and Lambda work. S3 presigned POST provides a size policy, while the chosen PUT also makes the first live object immutable until user deletion. A signed PUT started before deletion can still arrive. The S3 event handler removes an object whose record is missing or deleting. Exhausted deliveries require an operator check for orphaned objects.

Revisit event destinations and a durable retry queue if analysis becomes business-critical or grows beyond this demo's limits. The required cloud test exercises the actual browser PUT and direct-upload limits.
