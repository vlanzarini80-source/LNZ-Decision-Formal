# Public evidence verification (P1 pilot)

Requires Node.js 20+ and curl. No Floot account or credentials.

```sh
curl -fSL https://lnz-engine.floot.app/_api/lnz_claude_p1_evidence -o evidence.json
node evidence/verify.mjs evidence.json extracted
```

The verifier checks signatures using the supplied ephemeral public keys, request bindings, source reconstruction, hashes, verdict and axiom log consistency, and eight tampering controls per receipt. It does not authenticate the signer, prove GitHub artifact provenance, or establish autonomy. A coordinated replacement of payload and key is outside its trust guarantees.

For Lean reproduction use a separate clean checkout of worker commit d35f91c581f61dd1f810698789deebf17a13e778. Install the toolchain specified there, inspect the worker workflow and reproduce its Mathlib environment. Verify the lake-manifest.json SHA-256 against the signed receipt before running. From that configured project use `lake env lean /absolute/path/to/extracted/Candidate_1.lean` and likewise Candidate_3.lean. Record exit codes and complete logs, including #print axioms. Do not edit the extracted files. Dependency setup and independent Lean execution remain to be validated; a mismatch is not a PASS.

The script is a P1/base-context pilot, not a universal proof checker.