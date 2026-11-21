# CLAUDE.md

See AGENTS.md: querying .rvt files with rvt-ballet (cold, read-only `rvt-ballet query` commands; guide in docs/agent-queries.md; skill in skills/rvt-query, install it with `rvt-ballet install-skill`).

## Publishing policy (public repo)
This repo is PUBLIC on GitHub (baleti). Put progress, handoffs and docs in it normally. Confidential material (office/employer
project files, names and paths, client/project identifiers, personal info, credentials, personal emails, internal hosts/IPs)
goes ONLY in `private/` (git-excluded, never committed). In tracked files refer to it by generic names: office-A, office-B,
office-C, projectQ, office-model, <private-corpus>, remote-host. Commit as baleti <baleti@users.noreply.github.com>. Never commit
sample/customer models, outputs, logs or caches. History is scrubbed by git-filter-repo; see ~/replace.txt on the hosts for the rules.
