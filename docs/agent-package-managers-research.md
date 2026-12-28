# What should Obo package as a harness?

Research and design recommendation · 28 December 2026 · Obo working tree based on `36401f5`

**Give a harness one installable version and let people inspect its parts in Library.** Start with the files that already change together. Give a shared instruction, skill or prompt an independent package version when another team or harness needs to upgrade it separately. A requirement on an existing runner can be just as important as a file the package ships.

## Three models worth combining

| Question | Closest precedent | Decision for Obo |
|---|---|---|
| Which files should reach each agent? | [Microsoft Agent Package Manager](https://microsoft.github.io/apm/concepts/how-apm-works/) | Read the existing dependency and target information where APM is in use. Give each output path one writer. |
| What changes together in a project? | [Helm charts and releases](https://helm.sh/docs/topics/charts/) | Preview the complete result with project settings. Record each adoption as a revision of that project's deployment. |
| What can we safely remove? | [GitHub Spec Kit bundles](https://github.github.com/spec-kit/bundles/overview.html) | Track what the harness needs separately from what its installation added. |

### What language does the parent speak?

There are three roles. A **parent package** declares what it needs. The **package manager** reads those declarations, selects versions and assembles the installation. A **runtime** later executes the workflow. The parent and its dependencies can exchange data through files and named inputs without calling each other's code.

| System | Manager implementation | What the author writes | Who acts on it? |
|---|---|---|---|
| [APM CLI](https://github.com/microsoft/apm/blob/main/pyproject.toml) | Python | [YAML manifest, Markdown skills and instructions](https://microsoft.github.io/apm/producer/create-a-package/), optional [shell commands](https://microsoft.github.io/apm/reference/cli/run/) | APM resolves dependencies and generates target files. The agent host reads them. An explicit script can invoke a runtime. |
| [Helm](https://github.com/helm/helm/blob/main/go.mod) | Go | [YAML metadata and values, Go templates, optional JSON Schema](https://helm.sh/docs/topics/charts/) | Helm renders Kubernetes manifests. The Kubernetes controllers act on the resulting resources. |
| [Spec Kit CLI](https://github.com/github/spec-kit/blob/main/pyproject.toml) | Python | [YAML bundle manifest](https://github.github.com/spec-kit/bundles/developing.html) with typed component references. Components can provide Markdown templates and Bash or PowerShell scripts. | The bundle installer delegates to component installers. A workflow runs separately. |
| Obo today | [Python](../pyproject.toml) and [React with TypeScript](../package.json) | [Markdown with a TOML settings block and Mermaid diagrams](../obo/agent/harnesses/discovery.md), plus [named includes](../obo/agent/system-prompts/discovery-scan.md) | Python maps each job to a prompt, supplies inputs, calls the provider and validates the response. The diagram documents that path. |

### APM handles the files an agent loads

APM calls tools such as Codex and Claude Code [harnesses](https://microsoft.github.io/apm/consumer/choose-harnesses/). An author can [package](https://microsoft.github.io/apm/producer/create-a-package/) skills, instructions and prompts together and depend on other packages. APM translates material into each target's format. It [leaves runtime decisions](https://microsoft.github.io/apm/concepts/how-apm-works/) such as tool permissions and skill activation to the agent host.

Obo's [Discovery harness](../obo/agent/harnesses/discovery.md) describes a workflow. It selects prompts, assembles requests and links to the code that validates replies. Distributing its Markdown files alone would leave a recipient without the [request contracts](../obo/contracts.py) and [implementation](../obo/discovery.py). For a first package, declare which installed Obo runner it requires and validate compatibility before adoption. Keep execution and permission checks in the installed application.

APM offers a useful way to see why **requested, resolved and installed** can differ.

1. The project declares dependencies and targets in [`apm.yml`](https://microsoft.github.io/apm/consumer/install-packages/).
2. [`apm lock`](https://microsoft.github.io/apm/reference/cli/lock/) resolves dependencies and writes `apm.lock.yaml` without changing target files. It can retain records of previously deployed files still on disk.
3. [`apm install --frozen`](https://microsoft.github.io/apm/concepts/how-apm-works/) reuses the lock and rejects a mismatched manifest. Installation writes individual assets. Generating an aggregate `AGENTS.md` takes a separate `apm compile`.

For an APM project, show which package supplied a file using the [lockfile's deployment paths and hashes](https://microsoft.github.io/apm/reference/lockfile-spec/). Compare those records with the file on disk. A file can be present even when its target was removed from the manifest. Whether an agent actually read that file requires separate evidence.

**Dependency resolution.** The following examples use the current documentation. The local APM 0.33.0 experiment below covers a narrower set of operations.

An illustrative parent declaration in `apm.yml` selects the target and the allowed release family.

```yaml
targets: [codex]
dependencies:
  apm:
    - "example/review-kit#^1.2.0"
```

Suppose the project also needs `example/evidence#^1.0.0` and the review kit needs `example/evidence#~1.3.0`. With tags `1.3.2`, `1.3.5` and `1.8.0`, the root alone could choose `1.8.0`. The child excludes it. The [range resolver](https://microsoft.github.io/apm/consumer/install-packages/) keeps the shallowest choice when all ranges permit it, otherwise selects the highest common match, here `1.3.5`. If the child requires `^2.0.0`, resolution fails and reports the conflicting paths. Frozen mode must keep an acceptable lock or fail. This example concerns SemVer ranges on the same Git dependency.

**Updates and recovery.** [APM's update guide](https://microsoft.github.io/apm/reference/cli/update/) separates moving to newer compatible releases from returning to an earlier set. For a project, recover the earlier manifest and lock together from Git and run `apm install --no-frozen` with a compatible CLI. Recompile aggregated instructions if used and inspect the resulting diff. User-wide installs keep one previous manifest and lock pair. Separately, [failed installs](https://microsoft.github.io/apm/reference/cli/install/) can restore touched files from temporary snapshots before the new lock is committed. That recovery covers an interrupted write. A successful but poor change needs a deliberate rollback.

### Helm distinguishes the package from each installation

In a [Helm chart](https://helm.sh/docs/topics/charts/), ordinary files under `templates/` belong to the chart. A subchart is another chart with its own metadata and version. A [library chart](https://helm.sh/docs/topics/library_charts/) can supply reusable template definitions. Helm combines the parent and its enabled dependencies into one release. This makes an instruction included by two prompts in a single harness a good candidate for an ordinary shared file.

| Helm operation | Equivalent question for a harness |
|---|---|
| [Update dependencies](https://helm.sh/docs/helm/helm_dependency_update/) and [rebuild from Chart.lock](https://helm.sh/docs/helm/helm_dependency_build/) | Which versions did we choose, and can we recover those inputs? |
| [Render templates locally](https://helm.sh/docs/helm/helm_template/) with [overrides](https://helm.sh/docs/topics/charts/) | Which prompts, settings and target files change in this project? Which validations still require the actual runner? |
| Inspect [release history](https://helm.sh/docs/helm/helm_history/) and [roll back](https://helm.sh/docs/helm/helm_rollback/) | Which revision was active during a benchmark, and can we restore it without overwriting later edits? |

For example, two projects could adopt a hypothetical Discovery 1.2. One project could then change its batch size from 12 to 6. That project has a new deployment revision. Both still use package 1.2. A rollback should restore the settings and exact package inputs together. It cannot reverse model calls or guarantee identical replies.

**How values cross the boundary.** An illustrative `Chart.yaml` fragment and corresponding parent `values.yaml` show the entire interface.

```yaml
# Chart.yaml
dependencies:
  - name: worker
    version: "~1.3.0"
    repository: "https://charts.example.org"
    condition: worker.enabled
---
# values.yaml
worker:
  enabled: true
  replicas: 3
```

The application subchart reads `{{ .Values.replicas }}`. Helm scopes the parent's `worker.replicas` to the child. The child can also read [explicit global values](https://helm.sh/docs/chart_template_guide/subcharts_and_globals/). It has no general access to the parent’s settings. A parent can [import selected child values](https://helm.sh/docs/topics/charts/) through `import-values`.

**Compatibility has several checks.** [Dependency update](https://helm.sh/docs/helm/helm_dependency_update/) selects the latest acceptable chart releases and writes a lock. [Dependency build](https://helm.sh/docs/helm/helm_dependency_build/) uses that lock when available. Each chart can package its own children. A [chart version](https://helm.sh/docs/topics/charts/) selects the package, `appVersion` describes the application, and optional `kubeVersion` constrains the cluster. Helm normally checks merged values against the parent and child schemas when supplied. If the child requires an integer, a parent override of `"three"` can fail even with a valid chart version. Whether two services speak the same protocol still needs a test.

**Rollback uses release history.** Helm's [rollback implementation](https://github.com/helm/helm/blob/main/pkg/action/rollback.go) copies the earlier chart, configuration, rendered manifest and hooks into a new revision. Rolling back revision 8 to 6 produces revision 9. This avoids selecting today's dependencies again. Helm 4 also offers [automatic rollback on failed upgrade](https://helm.sh/docs/helm/helm_upgrade/). Restoring a manifest cannot undo an external database migration by itself.

### Spec Kit gives a precise answer to shared ownership

A [Spec Kit bundle](https://github.github.com/spec-kit/bundles/overview.html) brings together extensions, presets, workflows and step types. Each component keeps its own installer. A bundle records both required components and those it contributed. A compatible independent install can satisfy a requirement, and removing the bundle preserves that install. Another bundle's remaining requirement also protects a shared component.

Consider a project with a manually installed review skill. Harness A needs that skill and adds an evidence guide. Harness B then uses the same guide. Removing A should leave the review skill in place because the user installed it, and retain the guide because B needs it. When B goes away, the guide becomes a removal candidate. Obo should check for local edits before deleting it.

Two more [Spec Kit design details](https://github.github.com/spec-kit/bundles/developing.html) matter here. When sibling bundles disagree, the parent must resolve the conflict explicitly. And even an exact version can disappear from a catalog. For rollback, retain the approved content or verify that an immutable source can still supply it.

**Compatibility and recovery.** A parent `bundle.yml` can constrain the CLI via `requires.speckit_version` and list versioned extensions, presets, workflows, steps and nested bundles under `provides`. [Bundle development](https://github.github.com/spec-kit/bundles/developing.html) requires exact versions for extensions, presets and workflows. An omitted step version follows the catalog. The [installer](https://github.github.com/spec-kit/bundles/cli.html) checks the active integration against the root and warns about differing child targets. Shared requirements must agree on versions, sources and relevant settings. A packaged component at `1.0.1` can satisfy a `1.0.0` pin with a warning for eligible types when no explicit source is specified.

On refresh, each installer updates its own components. If the third installer fails, Spec Kit attempts to remove newly added components. Changes already made to existing components can remain. Keep a recoverable project snapshot before refresh and inspect the files after a failure. The bundle record alone can miss a partial update.

## Other useful precedents

### Vercel Skills CLI

The [TypeScript CLI runs on Node.js](https://github.com/vercel-labs/skills/blob/main/package.json). Authors write [Markdown with YAML front matter](https://agentskills.io/specification). The optional `compatibility` field describes requirements such as Python or network access in prose. A host still needs to check those prerequisites.

The [project selects skills and target agents](https://github.com/vercel-labs/skills/blob/main/docs/commands.md). For Git sources, [`skills-lock.json`](https://github.com/vercel-labs/skills) records the commit and a hash covering the installed skill and supporting files. `skills check` detects changes and `skills update` advances the commit. To recover, restore the earlier lock and run `skills install --frozen-lockfile` in a clean checkout while that commit remains available.

### Claude Code plugins

The [CLI is proprietary](https://github.com/anthropics/claude-code/blob/main/LICENSE.md). I could verify [Python and TypeScript SDKs](https://code.claude.com/docs/en/agent-sdk/overview) that run the Claude Code binary, but couldn't confirm the plugin resolver's implementation language.

A parent plugin lists [dependencies in `plugin.json`](https://code.claude.com/docs/en/plugins/dependencies). For tagged Git releases, Claude Code seeks the highest version satisfying every parent's range and the host version. If one parent requires `~2.1` and a new one requires `~3.0`, installation fails and preserves the existing pair. For archive sources, an incompatible version can install and then disable the dependent plugin at load time.

[`claude plugin update` and `/reload-plugins`](https://code.claude.com/docs/en/plugins/install) update disk and then the running session. For recovery, reinstall from a known working marketplace tag when it contains the plugin. Check separately fetched dependencies with [`claude plugin list`](https://code.claude.com/docs/en/plugins/cli-reference) because the marketplace tag alone may leave their versions open.

### Kustomize

The [Go CLI](https://pkg.go.dev/sigs.k8s.io/kustomize/kustomize/v5) reads [`kustomization.yaml`](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/#bases-and-overlays). A parent overlay references bases and applies patches to matching resources. For a [remote base](https://github.com/kubernetes-sigs/kustomize/blob/master/examples/remoteBuild.md), `?ref=` selects a Git revision directly. Change that pin to upgrade. Build the result and use [`kubectl apply -k <dir> --dry-run=server`](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_apply/) to check acceptance by the cluster. For recovery, revert the overlay and pins, then reapply. Review newly created resources separately because ordinary apply leaves omitted objects in place.

### Langfuse prompt composition

Langfuse's [prompt service uses TypeScript](https://github.com/langfuse/langfuse/tree/main/web/src/features/prompts/server). A parent prompt [includes another text prompt](https://langfuse.com/docs/prompt-management/features/composability) with a tag such as `@@@langfusePrompt:name=rules|version=3@@@`. A label such as `production` can replace the version. The application must still test the rendered text against its expected inputs and response format.

To [promote or roll back](https://langfuse.com/docs/prompt-management/features/prompt-version-control), move the label to the desired version. [SDK caches](https://langfuse.com/docs/prompt-management/features/caching) can briefly serve an older result. Rolling back a parent that follows a moving child label can produce different text from the original run. Preserve each resolved child version or the rendered prompt for comparisons.

## What I tested locally

### Which parts of a harness reach Codex through APM?

I used APM 0.33.0 (`18c4c43`) and a temporary project outside the Obo checkout. The project declared `targets: [codex]` and a local dependency on a synthetic review package. It contained a skill with a supporting file, a global instruction under `.apm/instructions/`, and three ordinary Markdown files under `harnesses/`, `specs/` and `system-prompts/`.

- `apm install --only apm` copied the package into `apm_modules/` and deployed the two skill files into `.agents/skills/review/`.
- [`apm compile`](https://microsoft.github.io/apm/reference/cli/compile/) generated a root `AGENTS.md` with the instruction. The three ordinary Markdown files stayed in the module. The system prompt's Obo-style include remained unexpanded.

I appended a line to one deployed file at a time and checked the results.

| Edited file | `apm audit --ci` | `apm install --frozen` on 0.33.0 |
|---|---|---|
| `review/SKILL.md` | Reported drift, exit 1 | Replaced the edit, exit 0 |
| `review/notes.md` | Reported drift, exit 1 | Replaced the edit, exit 0 |
| Generated `AGENTS.md` | Reported no drift, exit 0 | Kept the edit. A subsequent compile replaced it. |

The [current install reference](https://microsoft.github.io/apm/reference/cli/install/) describes rejecting edits to files with locked hashes before deployment. The installed CLI behaved differently in this local fixture. Verify the actual CLI version and compare proposed writes against disk before invoking a writer. Helm and the other tools were reviewed from their documentation.

I also scanned the same skill with [Obo's inventory](../obo/inventory.py). Editing only `notes.md` left the skill fingerprint unchanged. Editing `SKILL.md` changed it. [Deployments](../obo/deployments.py) uses that fingerprint to compare versions. Two copies with different supporting scripts could therefore appear identical. This is a useful first improvement even for users who never install through Obo.

### What changes when one part of Discovery changes?

I followed the includes returned by [Obo's renderer](../obo/guidance.py) from each of the four [Discovery prompts](../obo/discovery_harness.py). Six instructions appear in all four. Scan and assessment also include the assessment rules and spec. I changed one source at a time in memory and compared the [rendered request variants](../obo/composition.py). No model calls were made.

| Change | Observed effect |
|---|---|
| Append a line to `current-obo.md` | All four Discovery prompts changed, including two through a nested reference. |
| Append a line to `assessment-rules.md` or `specs/assessment.md` | Only scan and assessment changed. |
| Append a line to `saved-next-step.md` | One of two skill review variants and two of four file review variants changed. |
| Set `scan_batch` to 6 instead of 12 | The [configuration snapshot](../obo/comparison.py) changed version. Its dependency and prompt fingerprints stayed the same. |

This gives Library a concrete preview to offer. Selecting a changed instruction could show which requests need retesting, including the conditions that activate it. Selecting a package could show which projects would receive those changes. The checks above measure composition and identity. Model quality still needs evaluation.

### Which incompatible changes does Obo catch?

I tried four independent edits in memory. I used [the harness parser](../obo/discovery_harness.py) for the prompt mapping and [the composition checks](../obo/composition.py) for edits to [the assessment rules](../obo/agent/instructions/assessment-rules.md).

| Candidate change | Result |
|---|---|
| Map scan to the assessment prompt | The parser rejected the mapping. The jobs have different response contracts. |
| Make the rules include themselves | The renderer rejected the cycle. |
| Remove the nested include of `current-obo.md` | Rendering succeeded. Scan and assessment both failed the independent required-section check. |
| Raise the threshold for proposing a skill from two follow-ups to five | Both prompts changed. All composition checks passed, even though the [Discovery harness](../obo/agent/harnesses/discovery.md) still describes two. |

Restoring the original source in memory reproduced all baseline prompt texts. This checks reconstruction only. A useful behaviour test would supply two distinct qualifying follow-ups in one conversation and compare the decision with a one-follow-up control. Include borderline cases like this when a dependency changes even if its version and schema pass.

## Worked design for Obo

**Keep orchestration in Python and use TOML for package declarations.** This matches [Discovery's existing settings parser](../obo/discovery_harness.py). Keep prose and templates in Markdown, diagrams in Mermaid and the inspection UI in TypeScript. APM can keep its native YAML wherever it manages the files. The following TOML illustrates a proposed interface. Obo does not read this manifest today.

```toml
name = "discovery"
version = "1.2.0"
runner = "obo.discovery"
runner_api = 1

[dependencies.assessment]
package = "team/assessment"
version = ">=1.3.0,<2.0.0"
requires = ["instructions.rules", "spec.assessment.v1"]

[operations.scan]
prompt = "system-prompts/discovery-scan.md"
uses = ["assessment.instructions.rules", "assessment.spec.assessment.v1"]
response = "scan.v1"
```

Here the author names a trusted runner, a dependency and the parts it needs. A child advertises named exports and their types. The parent binds those exports to the prompt's existing includes. The template still controls placement. A package cannot supply an arbitrary Python import or grant itself tools. Today the [scan request builder](../obo/discovery.py) already obtains the prompt name from the harness, composes it, supplies evidence separately and uses the [host's response format](../obo/contracts.py).

### One upgrade from request to rollback

1. **Resolve.** Suppose Discovery and a second workflow share one deployed assessment package. Discovery allows `>=1.3.0,<2.0.0` and the other workflow needs `>=1.4.0,<1.5.0`. Keep a valid existing pin on ordinary installs. On explicit update, with releases `1.4.2`, `1.4.4` and `1.5.0`, choose `1.4.4`. If another parent requires `>=2.0.0`, show both dependency paths and stop before writing. Resolve private copies independently only when they cannot collide in the host.
2. **Check compatibility.** Validate the runner API, required exports, settings, target capabilities and file ownership. Reject missing or cyclic references. If `1.4.4` drops `spec.assessment.v1`, fail even though its version fits. Render the affected variants and compare the actual requests. Evaluate the two-follow-up case before approving a change to that rule.
3. **Record the installation.** Suppose revision 8 would replace revision 7. Save the exact resolved source, content hashes, retained files, settings, rendered prompt fingerprints, runner identity and ownership for each revision. Recheck local edits just before writing. Stage changes and keep a record of prior file contents so an interrupted write can be repaired. Mark revision 8 active only after verification.
4. **Recover.** If installation fails, restore the files touched and leave 7 active. If 8 succeeds but later performs worse, preview revision 7 against the current project. Check that its runner is available, other consumers still accept the old dependency and local edits are preserved. If safe, restore the saved inputs as revision 9 and verify the resulting files and prompts against 7. If a shared consumer now requires the new version, show that blocker instead of silently downgrading it.
5. **Remove.** Release the departing parent's claims. Delete only unchanged files Obo installed and no remaining consumer needs. Leave independently installed files and files managed by APM with their owners.

Obo already supports [restoring earlier settings with today's code and prompts](../README.md#compare-discovery-settings) and [undoing individual edits](../README.md#edit-library-items-locally). A whole-deployment rollback would need the additional records described above. It can restore an input configuration. Model responses and external side effects remain outside that guarantee.

## Where to start in Obo

1. **Library** groups related assets under a harness and lists who uses each one. Keep standalone skills and instructions searchable. Derive includes from the templates and prompt mappings already present. Record separately which runner and response contracts must be available.
2. **Deployments** starts with a read-only comparison. Show the requested version, resolved inputs, project overrides and observed files. Hash the full skill directory. For APM-managed files, read its ownership records and let APM remain the writer.
3. **Review changes** shows the resulting files and assembled prompts, flags local edits and lists affected evaluations. Try it on the built-in Discovery harness first. Keep [Obo's current boundary](../README.md#where-obo-keeps-its-own-guidance) that opening a project cannot replace the running application's guidance.
4. **Adoption and rollback** can follow once Obo retains the approved inputs and prior contents. The [current version history](../README.md#inspect-and-compose-a-system-prompt) keeps fingerprints. Restoring an earlier revision requires the actual files, settings and a compatible runner. Link evaluations and subsequent Discoveries to that revision.

The first milestone needs no registry. It should answer one question reliably before adding installation controls. **If I change this shared instruction, which projects, prompts and tests are affected?**
