# Native read-consent fixture

CI-only, not an installable Agentic Smart Home integration. Never stage this on a user's system. The official Core 2026.12.2 container exercises the native config flow, entity registry and two synthetic sensor states. The test observes the actual state getter, confirms exactly one selected lookup, then checks that a replaced identity and a removed selection both make zero further lookups. There is no App token, exported endpoint, model, or runtime network. The existing App is unchanged.

An in-Core integration is trusted Core code. Its subset is enforced by this code before lookup, not by a platform sandbox. The flow-manager test does not establish browser or administrator enforcement, a HAOS/Supervisor lifecycle, a Marketplace install, options/reconfiguration, or a transport for live reads. A separate disposable HAOS test must cover actual settings UI and roles before choosing a shipping architecture.

Compare one native integration with an App plus a separately installed integration. A [setup link](https://contributors.home-assistant.io/marketplace/guides/integrations/#link-to-the-setup) does not install the package; the Marketplace [Add from link flow for unlisted repositories](https://www.home-assistant.io/integrations/marketplace/#custom-repositories) needs a GitHub connection. This proof does neither, and makes no release claim.
