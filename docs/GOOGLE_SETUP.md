# Google Cloud setup (one time, about 15 minutes)

This connects the app to your Google account with read-only Gmail and Drive, and Calendar events.
You do it in the Google Cloud console in your browser. You never paste the Client ID or Secret into chat,
code or anywhere except `.env`.

Official guides used (checked 24 Oct 2026):
- Consent screen: https://developers.google.com/workspace/guides/configure-oauth-consent
- OAuth client: https://developers.google.com/workspace/guides/create-credentials
- Token expiry: https://developers.google.com/identity/protocols/oauth2 (section "Refresh token expiration")

Menu names not shown in those pages are marked UNVERIFIED: the console changes often, so if a name differs,
use the nearest match and tell Claude so this file can be fixed.

## Step 1. Create the project (and find out about Q4: can it be "Internal"?)

1. Sign in to https://console.cloud.google.com with your MESA account (shashank_jani@pg27.mesaschool.co).
2. Top bar → project picker → **New Project**. (UNVERIFIED menu name)
3. Name it `chief-of-staff`. Look at the **Organization** / **Location** field: (UNVERIFIED field names)
   - If it offers the MESA organisation (for example `mesaschool.co`) and lets you pick it: you **can** create
     projects inside MESA. Pick it. You can then choose **Internal** in Step 3 (answer to Q4: yes).
   - If it shows only "No organization", or creating fails with a permission error: you cannot (Q4: no).
     Use **External** in Step 3. Nothing else changes except the 7-day limit below.
4. Click **Create**, and make sure the new project is selected in the top bar.

## Step 2. Turn on the three APIs

**Menu → APIs & Services → Library** (UNVERIFIED menu name). Search for each, open it, click **Enable**:
- **Gmail API**
- **Google Drive API**
- **Google Calendar API**

Do not enable Google Keep API now. It comes later, only if Q9 is yes and MESA's admin allows it.

## Step 3. Configure the consent screen (Google Auth Platform)

Verified in the consent-screen guide above:

1. **Menu → Google Auth platform → Branding**. If it says "Google Auth platform not configured yet", click **Get Started**.
2. **App Information**: App name `Chief of Staff`; User support email: your MESA email. **Next**.
3. **Audience**: choose **Internal** (only if Step 1 showed the MESA organisation) or **External**. **Next**.
4. **Contact Information**: your MESA email. **Next**.
5. **Finish**: read the Google API Services User Data Policy, tick the box, **Continue**, then **Create**.
6. If you chose **External**: **Audience → Test users → Add users**, add your MESA email, **Save**.
   Leave the publishing status as **Testing** (do not publish; the app is only for you).
7. **Data Access → Add or Remove Scopes**. Add exactly these six (they match `GOOGLE_SCOPES` in `api/config.py`), then **Save**:
   - `openid`
   - `https://www.googleapis.com/auth/userinfo.email`
   - `https://www.googleapis.com/auth/userinfo.profile`
   - `https://www.googleapis.com/auth/gmail.readonly`
   - `https://www.googleapis.com/auth/drive.readonly`
   - `https://www.googleapis.com/auth/calendar.events`

   Never add `gmail.compose`, `gmail.send`, `gmail.modify` or full `drive`. The guide notes that for
   Internal apps scopes do not need to be listed and need no further Google review; adding them anyway is harmless
   and documents intent.

### Internal vs External: the 7-day rule

- **Internal**: only MESA accounts can sign in. No Google verification needed for these scopes. Sign-in lasts
  until you revoke it.
- **External + Testing**: Google's OAuth doc states that a project with an external consent screen in "Testing"
  status "is issued a refresh token expiring in 7 days" (unless it asks only for name/email/profile, and ours
  asks for more). In practice: **every 7 days the app loses access to Gmail/Drive/Calendar** and Settings shows
  Google as disconnected. Fix: Settings → Connect Google again (30 seconds). Source:
  https://developers.google.com/identity/protocols/oauth2
- Other reasons access ends (same doc): you remove the app's access, the token is unused for 6 months, you change
  your password (Gmail scopes), or an admin restricts a service (`admin_policy_enforced`).

## Step 4. Create the OAuth client

Verified in the credentials guide above:

1. **Menu → Google Auth platform → Clients → Create Client**.
2. **Application type**: **Web application**. Name: `Chief of Staff (localhost)`.
3. **Authorized JavaScript origins** → Add URI: `http://localhost:3000`
4. **Authorized redirect URIs** → Add URI: `http://localhost:3000/api/auth/callback`
   (exact, no trailing slash; the web app forwards it to the API).
5. If you see **Use this client for an AI-powered agent**, leave it unticked (the guide says it cannot be changed
   later; this app signs you in, it is not a third-party agent). (UNVERIFIED: effect of this option)
6. Click **Create**. The client appears under **OAuth 2.0 Client IDs**.
7. Open the client to see the **Client ID** and **Client secret**. (UNVERIFIED: whether the secret is shown in the
   creation dialog or only on the client page, and whether it can be shown again later; copy it straight into
   `.env` while it is on screen.)

For production (PROMPT 6) add the live HTTPS origin and `https://<live-domain>/api/auth/callback` to the same client.

## Step 5. Put the values into `.env`

Open `.env` in the project folder (Notepad is fine) and fill in:

```
ALLOWED_EMAIL=shashank_jani@pg27.mesaschool.co
GOOGLE_CLIENT_ID=<paste Client ID>
GOOGLE_CLIENT_SECRET=<paste Client secret>
```

Save. Do not paste these anywhere else (chat, email, git). `.env` is never committed.

## Step 6. Test sign-in

1. Start the app: double-click `scripts\dev.cmd` (see `README.md`).
2. Open http://localhost:3000 → **Sign in with Google**.
3. Pick your MESA account. One consent screen lists Gmail (read), Drive (read) and Calendar (events). Tick all and allow.
   (External + Testing shows a "Google hasn't verified this app" warning first: click **Continue**. UNVERIFIED wording.)
4. You land on **Today**. Settings → Google shows "Connected".
5. Any other Google account must get "403: not allowed" and nothing is stored.

If it fails with `redirect_uri_mismatch`, the URI in Step 4.4 does not match exactly.
