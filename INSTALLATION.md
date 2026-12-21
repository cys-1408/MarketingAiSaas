# Installation

## Windows one-click launch

Extract the complete folder to a writable location and double-click **Start Marketing Copilot.cmd**. The first run needs an internet connection, disk space for dependencies and around 1.3 GB for the model. If uv, Node.js or Ollama are missing, the launcher uses Windows Package Manager (winget from App Installer). Windows may request approval for installations. Use Node 24 or a compatible current LTS version.

The launcher prepares a private Python 3.12 environment, installs dependencies, creates missing configuration, builds the dashboard and starts the local SQLite app at http://127.0.0.1:8100. It starts Ollama on 127.0.0.1:11434 and downloads llama3.2:1b if missing. Unpaired local workspaces use this model directly. Existing companion pairings take precedence. Production uses the paired connector.

Leave the command window open while working. Ctrl+C stops the app. Ollama can stay running for other applications. A second click opens the existing app. Stop the server before applying source changes. Keep .env and copilot.db together and private. This local profile uses in-process ingestion. Use [Live setup](LIVE_SETUP.md) for production Docker services and private registration. Email and provider access require your own credentials.

## Manual development setup

Use Python 3.12, uv and Node 24. Run these commands from the project root for the development server without automatic local AI.

~~~powershell
uv venv --python 3.12
uv pip install -r requirements.lock
.venv/Scripts/python configure.py
npm.cmd ci --no-audit
npm.cmd run build
.venv/Scripts/python -m uvicorn app:app --port 8100 --no-access-log
~~~

Run configure.py once. It creates .env with random keys and refuses to overwrite an existing file. Preserve these keys across restarts. The development profile creates copilot.db automatically. Run only the last command on later launches unless frontend code changes. Leave the terminal open. Ctrl+C stops the server.

On Linux or macOS use the same uv commands, .venv/bin/python and npm. For live UI editing start npm run dev in a second terminal. Its proxy targets port 8100. Open the Vite URL printed there. The compiled version is available at http://127.0.0.1:8100.

## Optional services

- For password recovery configure SMTP_HOST, SMTP_FROM, SMTP_USER, SMTP_PASSWORD and PUBLIC_URL. Use SMTP_SECURITY=ssl with SMTP_PORT=465 or SMTP_SECURITY=starttls with SMTP_PORT=587. Both verify the server certificate. Reset links expire after 30 minutes.
- For Google Analytics register the web redirect URI PUBLIC_URL/api/v1/oauth/google. Configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env. Enable Analytics Data API and authorize a user with read access to the target property. The adapter requests analytics.readonly. Set PUBLIC_URL to the actual origin without a trailing slash. Restart after changing configuration.
- For the companion install httpx on the same computer as Ollama and run the connector as described in USER_GUIDE.md. No local model is downloaded by the app.
- For Google Ads, Meta Ads, Mailchimp and HubSpot see [platform setup](INTEGRATIONS.md).
- For production services see DEPLOYMENT.md. Use a fresh database for migrations. The development server creates tables directly, so avoid applying the initial migration over a populated development database.

