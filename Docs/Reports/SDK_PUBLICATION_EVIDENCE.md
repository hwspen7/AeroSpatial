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

## Exact attempt and owner handoff

The prerelease request is `2eb8c65a8afca9bfea921c50d32e50e07893dd92`.
The [canonical publisher](https://github.com/hwspen7/AeroSpatial/actions/runs/50403169663/job/155510902219)
used the job's built-in `GITHUB_TOKEN` and declared Actions read /
Contents write. Its read-only preflight passed with exact source and
artifact pins. The command `python Scripts/Validation/publish-sdk-release.py publish`
selected the approved draft-prerelease path and exited 1:

```json
{"method":"POST","path":"/releases","http_status":403,"accepted_permissions":"contents=write; contents=write,workflows=write","body":{"message":"Resource not accessible by integration","documentation_url":"https://docs.github.com/rest/releases/releases#create-a-release","status":"403"}}
```

The earlier direct ref route used the same named command with the reference
publication mode, the workflow token and Contents write. Its first mutation
`POST /repos/hwspen7/AeroSpatial/git/refs` returned 403 and process exit 1;
the historical log retained no HTTP response body. It did not create a tag.
The draft route actually reached GitHub and did not dispatch the public matrix.

The authenticated inspection returned:

| Read | HTTP | Response and meaning |
|---|---:|---|
| Repository metadata | 200 | Default branch `refactor/organized-source-layout`. |
| Effective branch/tag/push ruleset listing with parent rules | 200 | `[]`; no ruleset names were exposed. |
| Default Actions workflow permissions | 403 | `Resource not accessible by integration`; GitHub requested `administration=read`. Repository default was not asserted. |
| Default branch protection | 403 | `Resource not accessible by integration`; GitHub requested `administration=read`. Hidden protection was not inferred. |
| Exact workflow-tree comparison | 200 | The legacy target differs in `core-tests.yml`, `sdk-publication.yml` and `sdk-release-assets.yml`. The current target does not differ. |

The integration is denied at the release write. GitHub's accepted-permissions
header and the legacy workflow-tree difference are consistent with the
[documented Workflows write requirement for that target](https://docs.github.com/en/rest/releases/releases#create-a-release).
The Actions job already requests Contents write and cannot grant itself
Workflows write. No existing protection, credentials or tags were changed.

**One owner action:** Publish the verified prerelease pair in
[GitHub Releases](https://github.com/hwspen7/AeroSpatial/releases) using a
repository principal authorized for both exact targets: `native-sdk-1.4.0`
at `a0929f934da5e2a516437254f87556d68eeb62e2` and `native-sdk-1.6.0`
at `fff7eb636d6a4652d22a434296c97e93b0027451`. Resolve the exact targets
rather than selecting the latest default-branch tip. Set each to prerelease
and attach its six individually verified archive/manifest files from
[the exact successful package artifacts](https://github.com/hwspen7/AeroSpatial/actions/runs/50402341735);
the separately supplied upload bundle has these in `legacy/` and `current/`.
Do not upload the outer archive as a substitute for the individual SDK files
and do not remove branch/tag protections.

**One verification command after publication (read-only matrix):**

```sh
curl -fsS -o /dev/null https://api.github.com/repos/hwspen7/AeroSpatial/releases/tags/native-sdk-1.4.0 && curl -fsS -o /dev/null https://api.github.com/repos/hwspen7/AeroSpatial/releases/tags/native-sdk-1.6.0 && gh workflow run sdk-publication.yml --repo hwspen7/AeroSpatial --ref refactor/organized-source-layout -f request_sha=2eb8c65a8afca9bfea921c50d32e50e07893dd92
```

We executed that exact command before publication. Its first public guard
reported `curl: (22) The requested URL returned error: 404` and exit 22.
It did not call GitHub workflow dispatch. Independent public queries returned
HTTP 404 and `{"message":"Not Found","status":"404"}` for both exact release
lookups. A direct remote Git query listed neither exact SDK ref. With both
releases visible, the verification workflow uses no publishing job and
only accepts the pinned public assets after the actual old-header client
passes against both ABI releases on all three hosts.
