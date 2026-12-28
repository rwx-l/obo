---
name: release
description: Build the Obo release SBOM with Trivy.
---

Generate the release SBOM.

```sh
trivy image --format spdx-json --output sbom.json "$IMAGE"
```

Keep the separate vulnerability scan.
