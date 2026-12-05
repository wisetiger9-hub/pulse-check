# Contributing

Thanks for considering a contribution to PulseCheck.

## Before opening a pull request

1. Keep changes focused and explain the user-visible behavior.
2. Add or update tests for changed behavior.
3. Run the test suite from the repository root:

   ```bash
   python -m unittest discover -s tests -v
   ```

4. Update the README when command-line behavior, output fields, or limitations change.
5. Do not commit credentials, API tokens, private URLs, or personal data.

## Pull request notes

Describe the problem, the approach taken, compatibility considerations, and the tests you ran. Keep network tests local and deterministic where practical. Do not add scanning, unsolicited network discovery, hidden telemetry, or requests to destinations the user did not explicitly configure.
