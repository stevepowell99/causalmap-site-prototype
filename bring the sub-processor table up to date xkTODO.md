# Bring the sub-processor table up to date

`content/privacy.md`'s sub-processor table, for Rubicon only. The Causal Map app's rows (Cloud Functions in two regions, Claude on Vertex) were corrected from the code on 27 November 2026.

- TensorX is listed (8 December 2026), because the Causal Map app's AI coding uses it for Qwen4 on Global projects. Its retention cell follows TensorX's reply of 9 December 2026 to Steve: prompts and outputs are never stored (DPA clause 2.2.3), Annex 2's retention period covers account data only, and no opt-in retention mode exists.
- Rubicon's other model provider, Scaleway (Paris), is not listed, beside Lyceum. `rubicon/rubicon/coordinator/open_weights.py` reads its key from the local `rubicon/.env`; whether hosted Ruby, now parked, ever sends them project text is not settled from the code. List them only once something real goes through them.

Verify each against the code and the provider's own terms before writing it; a push publishes.
