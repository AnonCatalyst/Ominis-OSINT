# Ominis help menu

Ominis-OSINT prints a branded help header above every `-h` / `--help`
screen and `ominis help <command>`: original pure-ASCII wordmark, author
(AnonCatalyst / WinterGate Intelligence Collective), version, motto, project
and support links, followed by normal argparse usage and options and an
onboarding footer. Usage and options follow the header; the artwork is
decorative only.

## Styled overview

![Ominis-OSINT help menu overview](screenshots/help-menu-styled.png)

A version-neutral styled composition of the real `ominis --help` output (with
the version row omitted) featuring the
[Ominis-OSINT emblem](screenshots/ominis-osint-icon.png) and a dark
violet/ember palette. It is a styled overview; the raw terminal captures
follow below.

## Top-level help (`ominis --help`)

![Ominis 1.6.5 top-level help menu](screenshots/help-menu-1.6.5.png)

The same output is saved as plain text in
[`screenshots/help-menu-1.6.5.txt`](screenshots/help-menu-1.6.5.txt).

## Command and subcommand help (`ominis help search`)

![Ominis 1.6.5 search command help](screenshots/help-menu-search-1.6.5.png)

Every command and subcommand supports `-h` / `--help` and the `ominis help`
path fallback, for example:

```sh
ominis --help
ominis search --help
ominis username --help
ominis help case init
```

## Plain fallback for Arch Linux

Arch Linux is detected from `/etc/arch-release` or `ID=arch` / `ID_LIKE`
containing `arch` in `/etc/os-release`. On Arch the ASCII art is replaced by a
compact plain wordmark and the same author/version/motto/support block, so the
help stays readable in environments where the art is not wanted.

![Ominis 1.6.5 plain help fallback](screenshots/help-menu-plain-1.6.5.png)

Overrides work on any platform:

- `OMINIS_PLAIN_HELP=1` — force the plain header.
- `OMINIS_ASCII_ART=1` — force ASCII art when off Arch.

The raw screenshots above were rendered from the `ominis --help`,
`ominis help search` and `OMINIS_PLAIN_HELP=1 ominis --help` output at version
1.6.5; the help layout is unchanged in 1.6.6. See [`COMMANDS.md`](COMMANDS.md) for the command and option reference.
