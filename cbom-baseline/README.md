# cbom-baseline

One file per estate repository: the CycloneDX 1.6 CBOM and the CNSA 2.0 grading qryx
produced for that repository's `origin/main` at the commit each file names. Written by
`scripts/cbom-baseline.py`, read by `gates/c29-cbom-baseline.py`. Do not edit by hand;
regenerate.

```sh
scripts/cbom-baseline.py --qryx /path/to/qryx --qryx-commit <commit of the qryx build>
```

Produced on 2026-12-05 by qryx at `da43fae` (PR 97, parameter-set grading).

## Assets regraded by that change

The same trees scanned by qryx before PR 97 and after, CNSA 2.0 grading only
(@measured `qryx scan --format cnsa` on `git archive origin/main` of each repository,
old build from `4413c3d`, new from `da43fae`, 2026-12-05):

| Repository | Asset | Before | After |
|---|---|---|---|
| trailryx | ML-KEM-768 (`crates/trailryx-crypto-aws/src/hybrid.rs:102`) | compliant (as "ML-KEM") | non-compliant: post-quantum, below the CNSA 2.0 level |
| trailryx | ML-DSA-65 (`codec.rs:265`, `segment.rs:97`) | compliant (as "ML-DSA") | non-compliant: post-quantum, below the CNSA 2.0 level |
| trailryx | SLH-DSA (`codec.rs:266`, `segment.rs:98`) | compliant | non-compliant: post-quantum, outside CNSA 2.0 |
| genaryx | ML-DSA-44, ML-DSA-65 (`crates/signing/src/mldsa.rs:31`) | compliant (as "ML-DSA") | non-compliant: below the CNSA 2.0 level |
| genaryx | ML-DSA-87 (`mldsa.rs:31`) | compliant (as "ML-DSA") | compliant |
| heraldyx | TLS 1.2 minimum (`internal/deliver/deliver.go:317`) | not reported | issue (low severity: allows a classical key exchange downgrade) |
| netryx | TLS 1.2 minimum (`cmd/netryx/console.go:1937`) | not reported | issue (same) |

No other repository holds an ML-KEM, ML-DSA or SLH-DSA name qryx's detectors read. qryx's Go
detectors do not read `crypto/mldsa` or `crypto/mlkem` yet, so Go services that use them (keyryx's
ML-DSA-65, for one) do not appear here; `expectations/cbom-lifetimes.json` says so where it
matters.
