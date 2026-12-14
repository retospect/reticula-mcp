# Reticule on Hetzner

The primary origin is `https://reticule.tech`. The app serves the website, OAuth
and `/mcp` there. Use Reticule for new connections. The published MCP paths
still use the package prefix `reticula/`. Reuse existing connections by URL.

## Prepare the host

Check the SSH host key, hostname (`ubuntu-4gb-hel1-1`), available disk and RAM,
Docker Compose, port ownership and networks before installing. The dedicated
proxy needs TCP 80 and 443, loopback 8787 for the app, and 172.31.88.0/24 for
the application network. When a proxy already serves other sites, use that
proxy, adapt the upstream to 127.0.0.1:8787 and trust the Docker gateway
instead. Keep the existing sites in place.

Run `deploy/reticule/package` in the worktree. It builds
`instance/reticule-source.tar.gz` from the application and build inputs.
Only this archive goes to the host. Keep all access credentials, local
settings and test databases off the server.

For a **fresh** instance on a host with free ports, copy the archive to a
new private directory and run the following there as root. Check that the
Docker project name and volumes are unused. For an existing installation
retain the database and keys. Read the upgrade and restore steps in
`docs/operating.md` before migrating. A database dump alone is insufficient
for a server running with encrypted signing keys.

```sh
set -eu
umask 077
tar --no-same-owner -xzf reticule-source.tar.gz
cp reticule-source.tar.gz deploy/reticule/
cd deploy
version=$(python3 -c 'import tomllib; print(tomllib.load(open("../pyproject.toml", "rb"))["project"]["version"])')
# The Postgres container reads this directory as its own user.
chmod 755 db-init
test ! -e .env
mkdir secrets
openssl rand -base64 32 > secrets/reticula.key
chown 10001:10001 secrets/reticula.key
{
  echo COMPOSE_PROJECT_NAME=reticule
  echo COMPOSE_FILE=compose.yaml:compose.source.yaml:compose.reticule.yaml
  echo "RETICULA_VERSION=$version"
  echo RETICULA_DB_PASSWORD=$(openssl rand -hex 24)
  echo RETICULA_DB_ADMIN_PASSWORD=$(openssl rand -hex 24)
} > .env
docker compose config --quiet
docker compose up -d --build --wait db app
curl -fsS http://127.0.0.1:8787/healthz
curl -fsS http://127.0.0.1:8787/.well-known/oauth-protected-resource/mcp
```

Store a protected copy of the key away from the server and database backups.
The public URL must already match the expected issuer. Run
`docker compose up -d --wait proxy` to enable TLS. The proxy keeps its ACME
state in its own volume. It serves only the source archive from disk.

## Namecheap cutover

Save the existing records first. In Advanced DNS, replace the apex URL
redirect for reticule.tech with an A record for `@` pointing to the server's
public IPv4 (`2.29.123.35` on 14 December 2026). Replace the parking CNAME at `www` with `reticule.tech.`.
Keep mail, TXT, CAA and unrelated names intact. Check IPv6 routing before
adding any AAAA records. Allow for the previous 30-minute TTL.

Check HTTPS from outside Hetzner with `uv run python deploy/reticule/check --primary`
from the worktree. Run `scripts/smoke https://reticule.tech`
once on the fresh instance. It leaves a test account, a revoked connection
and the address of an erased note. Check the proxy sees separate client
addresses and that sign-in uses Secure cookies.

After the new site works, replace the reticula.to URL redirects at `@` and
`www` with an apex A to the same IP and a `www` CNAME to `reticule.tech.`.
When both old names resolve to the server, add `RETICULE_REDIRECT_OLD=1` to
`deploy/.env` and run `docker compose up -d --wait --no-deps proxy` to issue the
legacy certificates. Check both HTTP and HTTPS on all three aliases with `/connect?from=test`.
Expect 308 and `https://reticule.tech/connect?from=test`. Run the check again
without `--primary` to cover all six redirects. Existing MCP
connections must be re-added with the new URL and signed in again.

Keep the old instance available until account and data continuity has been
verified. If a rollback is needed, restore the saved DNS records and preserve
any new writes and the key on Hetzner. Avoid accepting writes on two
independent copies of the same accounts.

## Recovery and maintenance

The deployed stack is under `/opt/reticule/deploy`. Use the dedicated
`~/.ssh/hetzner-reticula` identity for root SSH. Password login over SSH is off.
The Hetzner firewall `reticule-tech-hel1` is scoped to this machine and allows
inbound TCP 22, 80 and 443 plus ICMP. Check the kernel reboot flag when
planning maintenance. Docker and the stack restart automatically.

The nightly job in `/etc/cron.d/reticule-backup` runs the copy of
`backup.sh` beside `compose.yaml` at 02:30 UTC. It stores a signed, encrypted
Postgres dump and .env archive in `backups/` and prunes files older than
14 full days. Monitor `backup.log`, storage and available /dev/shm space.
This is on-host recovery only. Copy the encrypted archives and signatures
to separate storage for disaster recovery.

Keep the private SSH key that matches `backup-recipient.pub` until the last
archive encrypted to it has expired. Verify signatures using the independent
copy of `allowed_signers`. Decrypt in a private directory on a trusted machine
with age and an appropriate umask. Keep the server key separate from archives.
The database restore also needs the original `secrets/reticula.key` from the
independent key copy. See the operating guide for the restore procedure.

```sh
umask 077
ssh-keygen -Y verify -f allowed_signers -I reticule-backup -n reticule-backup -s "$archive.sig" < "$archive" &&
  age -d -i ~/.ssh/hetzner-reticula "$archive" | tar -xf -
```
