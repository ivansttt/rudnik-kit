# The owner's decisions

The five questions of the first design, as the owner answered them on 13 Nov 2026. The specs and
`product.md` are written to these answers. Spec numbers are the current ones (001 to 042).

| # | Question | Decision | The specs it changed |
|---|---|---|---|
| 1 | Whose name is on it? | The owner's personal account: the GitHub account `ivansttt`, and the private repository's licence line, `Copyright (c) 2026 ivansttt`. Not a project organisation. | 001 (the licence line, the package's author), 003 (the one allowed identity), 041 (the README's address and licence), 042 (the root commit's author). `product.md`: install, privacy rule, licence. |
| 2 | May the kit read a Claude subscription's usage outside the CLI? | No in v1. A probe goes through a vendor's own CLI or a documented API key only. A Claude subscription seat reads `unknown`. | 032 (the rule is the owner's now, not a recommendation; nothing reads the token). `product.md`: quota probes. |
| 3 | With one model family, does a feature land? | No: hold until two families. Nothing lands without a reviewer of another family, and `init` says which second account costs least. The release acceptance runs need two usable families. | 009 (no last resort; a build must leave a reviewer; the cheapest second account), 010 (no same-family mark; a wait has a code), 011 (`init` says `held` and names the account), 023 and 025 (no marked review; the landing checks the rule again), 026 and 036 (a box with one family takes and plans nothing), 028 (`status` says `held` first), 030, 031 (`doctor` misses with one family), 037 (the ledger has no same-family field), 038, 040 (the real run uses two families), 041 (the README's "what you need"), 042 (who is asked, and what a pass is). `product.md`: who it is for, out, the runtime, the ready bar, risks. |
| 4 | Does rudnik-review go public, and does Rudnik depend on it? | It is published as its own repository once its measurement passes. It becomes the analysers plug-in in v2. The core runs without it. | No spec in v1. `product.md`: the v2 table. It decides the first v2 spec. |
| 5 | One codebase or two? | One. The public core becomes upstream; the private kit moves onto it once the plug-ins cover it. | No spec in v1. `product.md`: v2, "One codebase". |

Two consequences the answers left to the design, for the owner to overrule:

- **Decision 1.** The commit address is the account's GitHub no-reply address, so the account name
  is public and no mailbox is. The repository's name under the account is not fixed here.
- **Decision 3.** "Hold" also holds the build and the plan: a box with one family takes no spec
  and cuts no plan line, so no quota is spent on work that cannot land. With two families, a
  builder that runs out in the middle of a branch waits for its own plan; it does not fall back
  onto the family of its only reviewer.
