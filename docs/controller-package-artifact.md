# Deterministic controller package artifact

Humidity Intelligence publishes one short-lived, branch-bound package artifact for
external validation by the separately governed HI Lab Controller. This is an optional
distribution evidence lane. It is not a Home Assistant runtime dependency, HACS
release, GitHub Release asset, deployment instruction, rollback source, or release
approval.

## Fixed provider contract

- Workflow: `.github/workflows/controller-package.yml`
- Source branch: `senyo888-patch-1` only
- Artifact name: `humidity-intelligence-controller-package`
- Retention: seven days
- Source profile: `public_patch_1`
- Package contract: `hi-package-public-v20-conventional-1` for V2.0;
  `hi-package-public-v21-conventional-1` for V2.1.0 through V2.1.2 beta/rc/stable
  and the exact versions `2.1.3-beta.1`, `2.1.3-rc.1` and `2.1.3`.
  The `2.2.0-beta.1`, `2.2.0-beta.2`, `2.2.0-beta.3`, `2.2.0-beta.4`, `2.2.0-beta.5`, `2.2.0-beta.6`, `2.2.0-rc.1` and the final `2.2.0` use `hi-package-public-v22-conventional-1`.
  All include the outdoor observer and shared card renderer. Beta 2 through Beta 4 require the standalone mini-card. Beta 3 and Beta 4 also require the timing receiver.
  RC1 requires the same guidance files as Beta 6, including the mini-card, report receiver, combined rooms and opening response. Builds with report-time support include their receiver. The optional Zigbee2MQTT listener is installed separately on the bridge. External
  consumers must recognize that contract to accept the artifact.
  The unpublished `2.3.0-beta.1`, `2.3.0-beta.2`, `2.3.0-beta.3`, `2.3.0-beta.4`, `2.3.0-beta.5`, `2.3.0-beta.6`, `2.3.0-beta.7`, `2.3.0-beta.8`, `2.3.0-beta.9`, `2.3.0-beta.10`, `2.3.0-beta.11`, `2.3.0-beta.12`, `2.3.0-beta.13`, `2.3.0-beta.14`, `2.3.0-beta.15`, `2.3.0-beta.16`, `2.3.0-beta.17`, `2.3.0-beta.18`, `2.3.0-beta.19`, `2.3.0-beta.20`, `2.3.0-beta.21`, `2.3.0-beta.22`, `2.3.0-beta.23`, `2.3.0-rc.1`, `2.3.0-rc.2` and `2.3.0` use `hi-package-public-v23-conventional-1`.
  RC.1 requires the same files as Beta 23.
  All these candidates require the final V2.2 guidance files plus `mcp.py`, `helpers/answers.py`,
  `helpers/output_binding.py`, `helpers/score_reading.py` and
  `ui/stability_dialog.js`. Betas 3 through 23 also require all three dashboard helpers,
  both household helpers, `household.py` and `household_publications.py`. Consumer support must be verified separately.
  Betas 5 through 23 also require `assist.py` and `helpers/assist_agents.py` together.
  Betas 7 through 23 require `helpers/conversation.py`. Earlier candidates reject this file.
  Betas 14 through 23 require `helpers/environment.py`. Betas 18 through 23 also require
  `helpers/attention.py` and `helpers/equipment.py`. Earlier candidates reject these additions.
  The builder rejects signed-in Assist under earlier version labels.
- Provenance subject: the strict `artifact-manifest.json` produced from the exact
  workflow commit

The workflow runs after relevant package, builder, test, or workflow changes on Patch
1. It cannot run as this provider on `develop`, `main`, a tag, a pull-request merge
ref, or another repository.

## Artifact contents

The GitHub Actions artifact contains exactly:

```text
artifact-manifest.json
humidity_intelligence/<tracked installable component files>
```

The builder reads Git blobs from the exact immutable commit rather than mutable
working-tree bytes. The manifest binds the commit, full repository tree, integration
version, package-contract identity, ordered file paths, Git blob identities, SHA-256
digests, sizes, executable flags, and the deterministic aggregate package hash.

Repository documentation, tests, scripts, workflows, site content, UI Gallery
material, ignored/local credentials, runtime data, caches, and private evidence are
outside the selected tracked component. The separate household companion in
`tools/household_adapter/` is also excluded, including its integration and
provisioning code. Sibling runtime paths still require explicit classification.
Before upload, the workflow runs the
repository's redacted tracked-file Gitleaks scan as well as the package regression
contract. Any unclassified runtime-looking path, executable component file, unsafe
Git object, missing required path, invalid manifest, path collision, forbidden
filename, high-confidence private-key marker, or size overflow fails the build closed.
These controls are safeguards, not permission to store secrets in tracked component
files.

## Local reproduction

Run from a clean Git-managed checkout or worktree:

```bash
artifact_dir="$(mktemp -d)/controller-package"
python3 scripts/build_controller_package.py \
  --repository . \
  --commit HEAD \
  --output "$artifact_dir"
```

The command creates local files only and prints a public-safe JSON summary. Repeating
it for the same commit in a different empty output directory must produce byte-for-byte
identical files and the same manifest and package hashes.

## Lifecycle and rollback boundary

An uploaded artifact proves only that the workflow produced retained candidate bytes
for one exact commit. Artifact availability, successful provenance attestation,
download, controller quarantine, `VERIFIED_CANDIDATE`, Stage A preparation, Home
Assistant restart, deployment verification, observation, baseline acceptance, tag,
GitHub Release, HACS availability, and Stable promotion remain separate facts and
decisions.

The mutable Patch 1 branch is not a rollback store. If a separately authorized
controller deployment occurs later, rollback remains bound to the exact verified
predecessor retained by that deployment. Artifact expiry after seven days is expected
and does not remove or rewrite Git history or any published release.

The isolated `tools/stability-scenario/` demo and its tests are repository validation
material and are excluded from the integration package. Other unclassified runtime-
looking files under `tools/` still fail closed. Betas 14 and 15 each contain 117 component files, including the required `helpers/environment.py`. Earlier versions reject that file.
The artifact manifest is an additional packaging file. Derive each later candidate’s inventory from its exact
commit and artifact manifest rather than reusing this dated count.

<a id="v21-candidate-identity"></a>

## V2.1.1 package identity

V2.1.0 introduced the V2.1 contract ID, retained for V2.1.1; the existing V2.0 identity is
unchanged. Source profile, branch, selected paths, manifest schema, deterministic
hashing and security checks remain the same. A controller must explicitly recognize
the V2.1 contract before accepting a v2.1.1 package. Producing this artifact does not
assert downstream controller compatibility or authorize controller changes/deployment.

V2.1.1 packages the optional `adaptive_output/` subsystem and its JavaScript
resource. Completeness checks compare every tracked component file, so this directory
cannot be silently omitted from controller artifacts.
