# Security

`lliki-graph` is local-only. It reads markdown files inside the wiki directory,
makes no network calls and needs no credentials. Links that resolve outside the
wiki directory, including through symlinks, are reported as `outside` and are
never read.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's private reporting instead:
<https://github.com/brunofbloq/lliki-graph/security/advisories/new>.
Include the version, your platform and steps to reproduce. You can expect a first
reply within a few days.

## Supported versions

Only the latest released version gets fixes.

## For contributors

Never commit API keys, tokens, private keys, `.env` files or local state such as
`wiki/tasks/scratchpad.md`.
