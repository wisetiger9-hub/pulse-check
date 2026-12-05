# Security Policy

## Supported scope

PulseCheck is a small command-line HTTP/HTTPS probe. It sends requests only to URLs explicitly supplied by the person running it. It is not designed as a hosted service, public URL-fetching API, port scanner, or network discovery tool.

Use it only against systems you own or are authorized to test. Avoid high request counts or short intervals that could disrupt a service.

## Reporting a vulnerability

Please report suspected security issues privately through GitHub's **Report a vulnerability** feature for this repository, if it is enabled. If private reporting is unavailable, contact the repository maintainer through their GitHub profile and avoid posting exploit details in a public issue.

Please include the affected version or commit, a concise impact description, and safe reproduction steps. Do not include real credentials, access tokens, or personal data.

## Security boundaries

- Only HTTP and HTTPS URL schemes are accepted.
- URLs containing embedded usernames or passwords are rejected.
- HTTP redirects are not automatically followed.
- This project has not undergone a professional security audit. These safeguards reduce specific risks but do not guarantee that every network or deployment risk is eliminated.
- If adapting this tool into a server-side service that accepts URLs from other users, perform a dedicated SSRF review and enforce network-level destination restrictions before deployment.
