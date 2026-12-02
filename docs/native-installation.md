# Native installation

Native `process`/batch execution is a packaged Millefeuille feature, not an
assistant launcher. Installing a Python wheel alone is not the full native
runtime installation. The portable/legacy commands have a different platform
contract, documented in the README.

## Required runtime

- Python 3.11+ and `pip install '.[native]'` from the source checkout (or
  `pip install 'millefeuille[native]'` when using an available distribution).
  The native extra installs `PyPDF2>=3.0.1,<4`; base-only installation is not
  sufficient for the native PDF decode boundary.
- Linux x86-64, POSIX descriptor-relative/no-follow operations and locks, sealed
  `memfd` support, and a kernel/container policy permitting the existing native
  seccomp decoder. Windows and macOS native processing are not supported. Do
  not disable isolation or substitute another decoder when capabilities fail.
- `node` on PATH. The qualified OpenClaw installation uses Node
  `>=24.16.0 <25 || >=26.1.0`. The native worker enforces that floor/range; also
  obey any stricter requirement of the installed OpenClaw package.
- An ordinary, trusted installed **OpenClaw** package exposing these public
  exports, with callable `getRuntimeConfig`, `prepareSimpleCompletionModelForAgent`
  and `completeWithPreparedSimpleCompletionModel`:
  - `openclaw/plugin-sdk/runtime-config-snapshot`
  - `openclaw/plugin-sdk/simple-completion-runtime`

The current qualified package identifies itself as OpenClaw `2026.10.5`.
Version text alone does not establish SDK compatibility: the product resolves
and imports the actual public exports and checks the required functions before
model preparation. Missing/incompatible exports fail closed. No private SDK
file, raw HTTP implementation, GPT API-key route, or alternate auth adapter is
substituted. Follow OpenClaw's normal supported installation procedure separately;
Millefeuille does not install, update, configure, or restart a Gateway.

## Select the installed OpenClaw package

For a global or otherwise separately installed package, explicitly configure its
absolute package manifest location:

```sh
export MILLEFEUILLE_OPENCLAW_PACKAGE_JSON=/absolute/installed/openclaw/package.json
```

This is a **nonsecret installation setting**, not an auth store or an arbitrary
SDK-file override. For a normal npm global installation, `npm root -g` locates
the module directory; select its existing `openclaw/package.json`. Do not point
at another package or a fabricated manifest. The manifest must identify
`openclaw` and declare both public exports. Node's package export resolver must
resolve each entry inside that same installed package.

Without this setting, the worker first uses normal Node package resolution from
its installed module location. If no OpenClaw package is available there, it
retains the existing qualified container location `/app/package.json` for
compatibility. An explicit bad setting or an incompatible resolved installation
is an error, not permission to try another installation. `NODE_PATH`,
`NODE_OPTIONS`, `LD_PRELOAD` and `LD_AUDIT` remain forbidden; they are not SDK
installation configuration. No custom helper executable is needed.

## Ordinary ChatGPT OAuth

Authenticate the intended account using OpenClaw's own supported OAuth setup,
under the same OS user and normal OpenClaw configuration/agent context as
Millefeuille. Do not extract/copy tokens, copy an auth store, or export a ChatGPT
access token. Select the already configured, exact identifiers:

```sh
export MILLEFEUILLE_EXECUTION_PROFILE=native-sdk-bridge/v1
export MILLEFEUILLE_OPENCLAW_AGENT=your_existing_agent_id
export MILLEFEUILLE_OPENCLAW_PROFILE=openai:your_existing_oauth_profile
```

These identifiers are nonsecret references. Existing OpenClaw configuration
selectors continue to be handled by OpenClaw itself, not by a Millefeuille
credential parser. At actual dispatch the public SDK owns configuration/auth
resolution and OAuth lifecycle. The completion boundary still requires the
selected profile, OAuth mode, expected model/provider and the exact ChatGPT
backend URL before any completion. An API-key profile is not acceptable and
there is no direct/proxy API-key fallback.

Zotero/Mistral/Decision API acquisition is separate from ChatGPT OAuth. The
packaged native credential route and its protected configuration are described
in [native-auth.md](native-auth.md). Installation readiness does not acquire or
renew those credentials, waive an existing hold, or authorize paid requests.

## Read-only installation preflight

After installation, from outside the source checkout:

```sh
millefeuille process --help
python -m millefeuille.domain.native_sdk_bridge --preflight
```

The second command checks Linux/POSIX prerequisites, real PyPDF2 imports/version,
Node availability/version, the selected OpenClaw package and actual public SDK
imports/functions. It returns JSON and exit 0 only for installation readiness,
or a fixed actionable code and exit 2. The same Python checks run before owned
native worker dispatch and the same SDK checks run before model preparation.
There is no extra runtime worker, monitor, supervisor or refresh script.

The installation preflight does **not** load OpenClaw configuration/auth stores,
call model preparation/completion, refresh OAuth, contact providers, decode a
PDF, or process/write back a paper. Its `authentication_checked:false` and
`provider_called:false` are intentional: a green installation check is not proof
of OAuth validity, real decoder isolation or end-to-end paper acceptance. The
existing native decoder performs its real kernel isolation probe before private
input access; unsupported isolation still refuses without a substitute.

If installation fails, repair the named prerequisite through ordinary approved
installation/configuration, then recheck. Never use an API key, auth-store copy,
HTTP bridge or assistant-written runtime helper to bypass a refusal.
