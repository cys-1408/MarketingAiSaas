# Private deployment on your PC

This setup uses your existing computer and internet connection. It provisions no paid services. Free tiers and license terms can change. Check [Docker Desktop eligibility](https://docs.docker.com/subscription-billing/desktop-license/) for your organization. Electricity, internet, uptime and backups remain your responsibility.

## Prepare the host

1. Install dependencies from [Installation](INSTALLATION.md) and start Docker with Linux containers. Run the commands below from this project directory in PowerShell. Use a private directory with access limited to your Windows account. Keep .env.live out of shared folders, backups without encryption and chat.
2. Choose an available name at [DuckDNS](https://www.duckdns.org/) and point it at your public IP. Update the record when that address changes. The application does not need your DNS token. Check the router can receive inbound connections. If your ISP uses carrier-grade NAT without forwarding, stop before public launch. Keep the service local until you have working inbound access.
3. Use a dedicated Gmail account with two-step verification and an [app password](https://support.google.com/accounts/answer/185833). Some accounts cannot create one. Use the same address for SMTP_USER and SMTP_FROM, smtp.gmail.com, ssl, 465. An alternative provider can use starttls on 587.
4. For GA4, enable the Analytics Data API and register a web OAuth client with the exact redirect https://YOUR-HOST/api/v1/oauth/google. Enter its client ID and secret when prompted. Google Ads uses a developer token and an optional manager customer ID. All Google fields can be skipped at launch.

~~~powershell
.venv/Scripts/python live_setup.py
.venv/Scripts/python live_setup.py --check-smtp
.venv/Scripts/python live_setup.py --invite
$live = @('compose','--env-file','.env.live','-p','marketing-live','-f','compose.yaml','-f','compose.edge.yaml')
docker @live config --quiet
docker @live build api
~~~

The SMTP check verifies TLS and authentication without sending mail. The invite command issues a private registration code for one email address, valid for 24 hours. Use your own email for the first account. Rerun it for each additional account. Each person still needs a separate workspace invitation to see shared data.

The wizard creates independent production keys and preserves them on reruns. Do not delete or regenerate these keys after storing data. Back up .env.live securely. Avoid shell environment overrides and never paste rendered Compose configuration or logs containing secrets.

## Launch only when ready

The next command binds HTTP and HTTPS on all IPv4 interfaces. Allow inbound TCP 80 and 443 to this computer through the router and host firewall for [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https). Keep 8200, Docker, databases and Ollama private. Keep the host awake. Stop the disposable load project before launch because it shares ports and a network range.

~~~powershell
docker @live up -d --no-build --wait --wait-timeout 300
docker @live ps
~~~

From another network, check that HTTP redirects to the correct HTTPS name, the certificate is trusted and /metrics returns 404. Create an account with your private code. Check password recovery using your own mailbox. Connect authorized accounts in Integrations using [the five provider instructions](INTEGRATIONS.md). Confirm publication in Data Sources and reconcile a small time window with each provider before using results.

After configuration changes, rerun the launch command with --force-recreate. In a new shell define $live again. Stop with docker @live down, preserving volumes. Disable router forwarding if taking the host offline. Back up the database, graph, vectors, jobs and certificate volumes together with encrypted copies of the keys. Test recovery on an isolated machine before relying on this installation for customer data.
