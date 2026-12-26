# Security policy

## Reporting a problem

Please **don't open a public issue** for a security problem. Report it privately through GitHub's private vulnerability reporting: the **Security** tab of this repository, then **Report a vulnerability**. You should get a first reply within 7 days.

Don't include credentials, seeds, macaroons or unsanitized logs in a report. Describe the problem and how to reproduce it with disposable regtest data.

## In scope

This project is a local training tool for disposable regtest nodes. Examples of what to report:

- The dashboard server accepting requests it shouldn't (other hosts, origins or clients), or exposing a way to choose a node, network, command or file path.
- Credentials, keys or private data leaking into recordings, logs, evidence files or the static build.
- A script that could act on a non-regtest node or a real data directory.
- Tool installation accepting an unverified download.

## Out of scope

- Vulnerabilities in LND, Bitcoin Core or other upstream software: report them through the upstream project's security policy, for example [LND's](https://github.com/lightningnetwork/lnd/security/policy).
- Running the local dashboard on a public interface, which the docs tell you not to do.

## Supported versions

Only the latest commit on the default branch, with the component versions pinned in `versions.json`.
