# Setup

About 30 minutes. You need a GitHub account, a Gmail account you create just for this, and an Anthropic API key.

## 1. Put the code on GitHub

1. Create a new **public** repository named `large-load-docket-watch` (public so it shows on your profile and Pages is free).
2. Push this folder to it:

   ```bash
   cd large-load-docket-watch
   git init && git add . && git commit -m "Initial commit"
   git branch -M main
   git remote add origin https://github.com/<your-username>/large-load-docket-watch.git
   git push -u origin main
   ```

3. In `config/dockets.yaml`, set `site_url` to `https://<your-username>.github.io/large-load-docket-watch` and `repo_url` to the repo link. Commit.

## 2. Create the inbox

1. Create a new Gmail account, for example `yourname.docketwatch@gmail.com`. Don't use your work or personal inbox: the tool reads every message from the commissions.
2. Turn on 2-Step Verification for that account (Google Account > Security).
3. Create an **app password** (Google Account > Security > App passwords). Copy the 16-character password. This is what the tool uses, not your account password.
4. IMAP is on by default for Gmail. If you use another provider, set `IMAP_HOST` (and `SMTP_HOST` for the email step) as extra secrets.

## 3. Subscribe that inbox to the dockets

**CPUC** (Subscription Service, free):

1. Go to https://subscribecpuc.cpuc.ca.gov/ and choose **New Subscriber** with the new Gmail address. An account number arrives by email.
2. Create one **Specific Proceeding** subscription each for `A2411007` and `R2604009`, with **Immediate** or **Daily** delivery.
3. For PG&E data center deals that move by resolution, add a **Documents and/or Industries** subscription for the Energy industry with the Resolution document type. The tool keeps only the resolutions that match a watched alias (such as `E-5455`) and ignores the rest.

**ACC** (eDocket "Follow a Docket", free):

1. Create an AZCC Portal account at https://efiling.azcc.gov/ with the same Gmail address.
2. Sign in, open **My Dockets**, choose **Add Followed Docket**, and follow each ACC docket in `config/dockets.yaml`.

When the first notifications arrive, open one from each commission and check it has links to documents. If the ACC email layout looks different from what the parser expects, save the email as `.eml`, drop it in `tests/fixtures/emails/` with party names replaced, and add a test.

## 4. Add the secrets

In the repo: **Settings > Secrets and variables > Actions > New repository secret**.

| Secret | Value |
| --- | --- |
| `IMAP_USER` | the Gmail address |
| `IMAP_PASSWORD` | the app password from step 2 |
| `ANTHROPIC_API_KEY` | from https://console.anthropic.com (set a monthly spend limit there) |
| `DIGEST_EMAIL_TO` | optional: where to email each digest, for example your personal address |

## 5. Turn on GitHub Pages

**Settings > Pages > Build and deployment > Source: GitHub Actions.**

## 6. First run

**Actions > Weekly digest > Run workflow.** Leave the fields blank. When it finishes:

- the site is live at your `site_url`
- a new file appears in `digests/`
- the summary at the bottom of the digest shows which sources worked

After that it runs by itself every Sunday evening.

## Local runs

```bash
export IMAP_USER=... IMAP_PASSWORD=... ANTHROPIC_API_KEY=...
python -m docketwatch run --site
open _site/index.html
```

Useful flags: `--no-llm` (no API calls), `--no-docs` (don't download PDFs), `--no-news`, `--end 2026-11-29`, `--eml-dir path/` (replay saved emails).

## Make it count on your profile

- Pin the repo on your GitHub profile and add the site link to the repo's **About** box.
- Add topics: `energy`, `data-centers`, `utility-regulation`, `cpuc`, `ferc`, `llm`, `python`.
- When a digest surfaces something notable, post the bottom line on LinkedIn with the link.
