# Circleback: lecture summaries in the Courses tab

Circleback joins your online lectures from your calendar, takes the notes, and sends the finished meeting to
this app. The app files it under the right lecture by itself. You tap nothing.

## Set it up (about 5 minutes, once)

1. In Circleback, connect your **MESA Google Calendar** (Settings, Calendar).
2. Turn on **automatic joining** for the lecture events you want recorded.
3. In Circleback open **Automations**, then **New automation**, and choose **Send webhook request**.
4. Set the URL to `https://cos-api.vercel.app/api/hooks/circleback`.
5. Copy the **signing secret** Circleback shows you.
6. Put that secret in the API's environment as `CIRCLEBACK_WEBHOOK_SECRET` (the same place as your other
   secrets, never in git; `.env.example` lists the name only). On Vercel: project settings, Environment
   Variables, then redeploy.

How it is stored: the secret lives only in the server environment. Every request from Circleback carries an
`X-Signature` header (a hash of the message made with that secret). The app recomputes it and rejects anything
that does not match (HTTP 401). If the secret is not set the address answers 503 and stores nothing.

## What happens to each meeting

- The notes, the action items and the transcript are saved (encrypted) and become searchable in Find, with the
  exact place, for example `Circleback "AI with Mihirr Sose" › Notes`.
- The app matches the meeting to a lecture in code, never with AI: first by time (the meeting starts within 30
  minutes of a scheduled class), then by the meeting name if two classes overlap, then by name plus the same
  day if no class overlaps.
- **Unmatched meetings** are never guessed. They appear under "Unsorted lectures" in the Courses tab, stay
  searchable in Find, and you can move one to a lecture with the picker. A meeting you moved by hand stays
  where you put it, even if Circleback sends it again.
- Circleback may send the same meeting up to 9 times; the app saves it once.

## UNVERIFIED

- Whether webhooks (Automations) are available on your Circleback plan. The official page
  (https://circleback.ai/docs/webhook-integration) does not state plan requirements.
- That the first real delivery matches the documented fields (`id`, `name`, `createdAt`, `duration`, `notes`,
  `actionItems`, `transcript`, `attendees`, `tags`, `icalUid`, `url`). Missing fields are tolerated; a missing
  `id` is rejected with 400.
- Whether Circleback's `createdAt` is the meeting start (assumed) rather than the time processing finished.
  If matching misses by hours on the first real lecture, tell me and I will switch the time field.
