# Production Dependency Inventory

The scheduled GitHub Actions workflow submits the installed Python packages from the production virtual environment to the repository dependency graph. It uses a dedicated SSH key restricted to the inventory command and GitHub's short-lived workflow token for submission.

This covers Python packages only. It does not inventory Ubuntu `apt` packages or Nginx; use AWS Inspector and Systems Manager for host-level vulnerability and patch coverage. The production instance currently reports Ubuntu 24.04 with Nginx 1.24.0, and `amazon-ssm-agent` is inactive.

## One-Time Setup

1. On the administrator's Windows workstation, generate a dedicated key in a local PowerShell window. Do not reuse the personal or deployment key:

   ```powershell
   ssh-keygen -t ed25519 -f "$HOME\.ssh\halopy_inventory" -C "github-actions-halopy-inventory"
   ```

   When prompted for a passphrase, press Enter twice to leave it empty. The key is dedicated to a forced, read-only inventory command and must not be used for interactive login.

2. Deploy this repository revision to `/home/ubuntu/halopy` so `scripts/halopy_production_inventory.sh` exists on the server.

3. On the workstation, display the public key with `Get-Content "$HOME\.ssh\halopy_inventory.pub"`. On the server, append one line to `/home/ubuntu/.ssh/authorized_keys`, replacing `<PUBLIC_KEY>` with the complete public key line:

   ```text
   command="/bin/sh /home/ubuntu/halopy/scripts/halopy_production_inventory.sh",restrict <PUBLIC_KEY>
   ```

   Ensure `/home/ubuntu/.ssh` has mode `700` and `authorized_keys` has mode `600`. The `restrict` option disables forwarding and interactive access; the forced command can only report the deployed commit SHA and Python package inventory.

4. In GitHub, add a repository Actions secret named `HALOPY_PRODUCTION_SSH_KEY` containing the complete contents of the private file `halopy_inventory`. Enter it directly in GitHub Settings; do not paste it into chat or commit it.

5. Run **Submit production dependency snapshot** once from the repository Actions tab. Confirm the run succeeds and inspect the repository dependency graph. Later runs occur weekly on Monday and can also be started manually.

The workflow pins the production SSH host key in `.github/production_known_hosts`. If the server is rebuilt and its SSH host key changes, verify the new fingerprint through a trusted channel before updating that file.