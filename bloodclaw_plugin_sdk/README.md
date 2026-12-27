# BloodClaw Plugin SDK preview

Use the SDK from a Linux checkout with Python 3.12 or later. No additional packages are required. The [authoring skill](../skills/plugin-author/SKILL.md) describes the development process. Each plugin ships with a separate usage skill.

## Create a draft

Start at the repository root and create a private directory you control. Never run Python from an untrusted plugin directory.

```bash
export PYTHONPATH="$PWD"
mkdir -m 700 plugin-drafts
cd plugin-drafts
python3 -B -m bloodclaw_plugin_sdk create text-stat
python3 -B -m bloodclaw_plugin_sdk check text-stat
```

The generator creates a renamed word counter and refuses to overwrite an existing folder. The checker prints a content digest on success and exits with a nonzero status on failure.

| File | Preview contract |
|---|---|
| [plugin.toml](../examples/plugins/word-count/plugin.toml) | SDK version 1, three numeric version components and an empty grants list. Names start with a lowercase letter, use single hyphens between segments and have at most 63 characters. |
| [main.py](../examples/plugins/word-count/main.py) | Register synchronous functions with `@tools.register("name")`. The worker passes one text field of at most 32,768 UTF-8 bytes and expects a signed 64-bit integer. |
| [tests/test_plugin.py](../examples/plugins/word-count/tests/test_plugin.py) | Cover the handler contract. Never run tests from third-party bundles directly on the host. |
| [skills/word-count/SKILL.md](../examples/plugins/word-count/skills/word-count/SKILL.md) | Match the directory and skill name to the plugin. Use double-quoted YAML fields in order, first `name`, then `description`. Put tool references in backticks. |

## Migrate an earlier draft

Translate the companion skill and rename its five level-two headings to `## Usage`, `## Invocation`, `## Example`, `## Limits` and `## Errors`, respectively. Missing headings produce `missing_guidance`. Run `check` again and review the new digest before submitting the revision. The SDK never rewrites existing drafts.

## What validation covers

`check` accepts only the four files above. It checks structure, sizes, manifest, headings, tool references and statically visible registrations without importing handlers or running tests. A digest lets you compare revisions. Review provenance, safety, instructions, side effects and permissions separately.

`Toolset.call` provides a worker interface without sandboxing. The preview includes no plugin host or gateway access. See [the architecture](../ARCHITECTURE.md) §12.2 for the planned lifecycle.
