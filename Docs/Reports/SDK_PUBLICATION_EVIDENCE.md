# SDK publication evidence

Observation checkout: `080b9301b122a8f9295a2b150b65d8ae95ff0051`.

- Canonical primary: the actual [publisher job](https://github.com/hwspen7/AeroSpatial/actions/runs/50394295329/job/155480317568)
  used `python Scripts/Validation/publish-sdk-release.py publish`. GitHub
  reported `Actions: read`, `Contents: write`. Source required its first
  write to be `POST /repos/hwspen7/AeroSpatial/git/refs`. The job logged
  `SDK publication gate: GitHub API POST failed with HTTP 403` and exit 1.
  The original client did not preserve that response body; its refusal
  cause cannot be assigned to a specific setting or rule from the log alone.
- Public REST read: `GET /repos/hwspen7/AeroSpatial` returned HTTP 200 and
  default branch `refactor/organized-source-layout`.
  `GET /rulesets?targets=branch%2Ctag&includes_parents=true&per_page=100`
  returned HTTP 200 with `[]` (no public ruleset names). Public reads of
  `GET /branches/refactor%2Forganized-source-layout/protection` and
  `GET /actions/permissions/workflow` returned HTTP 401
  `{"message":"Requires authentication"}`. No setting or protection was
  inferred from a denied read.
- Public lookup of `GET /git/ref/tags/native-sdk-1.4.0` and
  `GET /releases/tags/native-sdk-1.6.0` returned HTTP 404
  `{"message":"Not Found"}`; Git's remote tag listing found neither input.
- Alternate canonical Actions Releases API path and authenticated settings
  evidence: pending a reviewed manifest-only push activating the exact
  prerelease request. No local credential was used for a write.
- Negative verification ran with public unauthenticated downloads and exact
  pinned Ubuntu manifest digests:

```sh
python Scripts/Validation/qualify-sdk-release.py published hwspen7/AeroSpatial /tmp/unused-legacy-probe --old native-sdk-1.4.0 a0929f934da5e2a516437254f87556d68eeb62e2 a7b5d687e85580859b6a8aa6f04d4b9cbb65529283dd20db07b2dcd9be6c00b0 4 --new native-sdk-1.6.0 619408ec8e1626d1a4688aebbdb0f594cdab2e02 df7a1828d70758f3597e8328edd3eead056532638b3edb712f6fdcaa4662641b 6 --require-prerelease
```

Exit 1, stdout empty:

```text
SDK release gate: public release is absent for hwspen7/AeroSpatial/native-sdk-1.4.0 (HTTP 404)
```

CI release input qualification is tracked independently from the public
download result. No ABI was graded from absent public assets.
