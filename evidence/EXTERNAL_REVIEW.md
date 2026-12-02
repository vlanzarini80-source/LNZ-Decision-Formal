# Independent review of LNZ P1

No Floot credentials are necessary. Run on infrastructure you administer, not the author's runner. The author must not execute or sign on your behalf.

Checkout reproduction commit d2d6f5449324a3b19de75ac0c151b6baba033727 from this repository. Historical evidence: https://github.com/vlanzarini80-source/LNZ-Decision-Formal/actions/runs/46812236149/artifacts/15571227764 (may require GitHub login; retention limited). Follow evidence/README.md and the clean reproduction workflow, retaining the original receipt bytes, sources, dependency manifest and complete logs. Compare source and manifest hashes with receipts. Record both fresh exit codes and axiom lists. Report discrepancies and failed steps, not just successes.

The alternative-kernel pilot is a separate workflow; its outcome is not assumed. Inspect its actual export and checker results. An elaboration failure is not an alternative-kernel rejection. Never permit sorryAx.

## Attestation

Create a JSON report with your identity or public institutional profile, relationship/conflicts, UTC execution time, infrastructure control, software versions and commits, manifest hash, exact source hashes, commands, actual verdicts, exit codes, axiom lists, SHA-256 of logs and any export, discrepancies and limitations. Specify whether the original Lean kernel or an alternative kernel was used. Include unsuccessful attempts. Do not claim autonomous proof generation was observed unless independently tested.

Sign exact report bytes with your own existing independently identifiable Ed25519 key, or generate a new key and publish its fingerprint through your established institutional or public identity channel. Keep the private key local.

```sh
openssl pkeyutl -sign -rawin -inkey reviewer-private.pem -in report.json -out report.sig
openssl pkeyutl -verify -rawin -pubin -inkey reviewer-public.pem -in report.json -sigfile report.sig
```

Publish report.json, report.sig, reviewer-public.pem and logs through your own channel. A valid signature alone does not establish identity or independence. An author-controlled copy is not independent attestation. No reviewer has yet signed this experiment.
