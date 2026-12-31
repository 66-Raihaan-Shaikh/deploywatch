# Codex evidence index

This directory contains sanitized project evidence. Review every artifact before sharing; automated redaction is not a comprehensive confidentiality audit. The upload PDF and transcript are outside the repository.

- [Evidence pack](codex-evidence-pack.md)
- [Lifecycle matrix](lifecycle-matrix.md)
- [Session index](session-index.csv)
- [Proposed release notes](release-notes-v0.1.0.md)

Method: select local session files whose recorded working directory is the DeployWatch repository. Use visible user messages and assistant commentary/final responses; exclude private reasoning, system/developer messages, raw tool outputs and attachments. Forked context may repeat information. The pack summarizes command evidence rather than reproducing the complete tool-call log. UTC timestamps and cumulative-token snapshots are labeled; missing values are not inferred.

The locally generated professional review PDF was reported as 171 pages: 19 judge-facing pages and 152 appendix pages, totaling 833,160 bytes. Its export included 33 visible user messages and 176 visible assistant messages across two associated sessions, including a fork. These are snapshot counts, not independently deduplicated totals. The PDF and transcript stay outside the repository and require a human confidentiality review before submission. Earlier screenshots, including a synthetic fixture, are identified in [the screenshot inventory](../screenshots/README.md).
