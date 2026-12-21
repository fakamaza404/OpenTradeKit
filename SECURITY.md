# Security Policy

## Reporting a vulnerability

Please do not report security vulnerabilities in public issues or pull requests.

Use GitHub's **Report a vulnerability** option in the repository's Security tab when private vulnerability reporting is enabled. If that option is unavailable, contact the repository maintainer privately through GitHub before sharing technical details.

Include:
- A concise description of the affected component and potential impact.
- Steps to reproduce the issue, preferably with a minimal proof of concept.
- Any relevant version, environment, and dependency information.

Do not include real customer records, credentials, private supplier quotations, or other confidential trade data in a report.

## Scope

Reports involving unsafe file handling, unintended data disclosure, dependency vulnerabilities affecting OpenTradeKit, or exploitable input-validation flaws are relevant.

OpenTradeKit is a calculation and document-generation toolkit. It does not provide authentication, payment processing, or secure storage of commercial records. Do not treat generated CSV, Excel, or PDF files as tamper-proof or digitally signed records.
