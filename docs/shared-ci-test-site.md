# Shared CI test-site setup

The composite action in `actions/setup-test-site` creates a fresh Frappe bench
under the job's temporary directory, installs the checked-out app on a new
site, and enables tests. It exports `BENCH_ROOT` for subsequent steps. The
caller supplies the app package, disposable site name, and Frappe Git ref.

The caller checks out the app at the workspace root, sets up Python and Node,
and provides the required packages and disposable MariaDB and Redis services.
The action uses the CI service credentials from the existing workflow template.
Each invocation creates its own bench. Native builds, assets, migrations,
seeding, and test commands are owned by the consuming workflow.

Vendor the action at a full kit SHA with a directory entry in `skills.lock`:

```text
vendor dee-pat/frappe-agent-kit actions/setup-test-site <kit-sha> .github/actions/frappe-test-site
```

After synchronizing the copy, call `./.github/actions/frappe-test-site` from the
checked-out app's workflow or a local composite wrapper. A setup command that
fails stops the caller's job. To roll back, restore the old app setup steps and
remove the vendoring entry and copy.

## Pilot status

The kit action and its offline setup contract are ready for the first consumer.
SolarModel is the first pilot. It retains its runner preflight and keeps asset
building before migration. Acceptance requires both its full Server suite and
its Browser specs on independent CI sites. Changes to the bootstrap templates
and other consumers can follow after the pilot.
