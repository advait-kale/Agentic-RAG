# Releasing

Steps to cut a release of Agentic RAG Inbox Pilot. Run them from the repo root in PowerShell.

## 1. Check

```powershell
uv run pytest
uv run pytest -m live      # needs Ollama and Supabase running
```

Make sure no secrets are staged. This should print nothing:

```powershell
git diff --cached --name-only | Select-String -Pattern '\.env$|client_secret|token\.json|credentials\.json'
```

## 2. Bump the version

Set `version` in `pyproject.toml` (for example `0.1.0`).

## 3. Build the exe

```powershell
uv run python -m PyInstaller --noconfirm run.spec
```

This writes `dist\run.exe`. (Calling `uv run pyinstaller` directly can fail with "uv trampoline failed to canonicalize script path"; `python -m PyInstaller` avoids it.)

Smoke test it. The exe reads `.env`, `client_secret.json` and `gmail_token.json` from its own folder, so copy them next to it first (`dist\` is gitignored):

```powershell
Copy-Item .env, client_secret.json dist\
.\dist\run.exe
```

You should see the banner. Then run `/health`, ask one question, and `/exit`.

## 4. Package

```powershell
$v = "0.1.0"
$pkg = "dist\pkg"
New-Item -ItemType Directory -Force $pkg | Out-Null
Copy-Item dist\run.exe "$pkg\InboxPilot.exe"
Copy-Item README.md, .env.example, LICENSE $pkg
Compress-Archive -Path "$pkg\*" -DestinationPath "dist\InboxPilot-v$v-windows-x64.zip" -Force
```

`dist\` is gitignored, so the zip never ends up in a commit.

## 5. Commit, tag and push

```powershell
git add -A
git status                 # check the list before committing
git commit -m "Release v0.1.0"
git pull --no-rebase origin main
git push origin main
git tag -a v0.1.0 -m "v0.1.0"
git push origin v0.1.0
```

## 6. Publish the GitHub release

With the GitHub CLI:

```powershell
gh release create v0.1.0 "dist\InboxPilot-v0.1.0-windows-x64.zip" --title "v0.1.0 - Inbox Pilot" --notes-file dist\release-notes.md
```

Or on the web: open the repo, go to **Releases** and then **Draft a new release**, choose tag `v0.1.0`, paste the notes and attach the zip.

## Release notes template

```markdown
## Agentic RAG Inbox Pilot vX.Y.Z

### What's new
- ...

### Download
`InboxPilot-vX.Y.Z-windows-x64.zip`: unzip, put your `.env` (from `.env.example`) and `client_secret.json` next to `InboxPilot.exe`, start Ollama, then run `InboxPilot.exe`.

### Requirements
- Ollama with `qwen3:8b` and `qwen3-embedding:0.6b`
- A Supabase project with `sql/init_supabase.sql` applied
- A Google OAuth Desktop client for the Gmail API
```
