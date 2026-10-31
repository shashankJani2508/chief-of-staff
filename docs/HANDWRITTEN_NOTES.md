# Handwritten notes

In a lecture, tap "Upload handwritten notes" and add a photo of your page. The app turns it into text you can
search and revise from, and keeps your original photo next to it so you can check.

## What it does, and what it never does

- It **transcribes**: same words, same order, your spelling and language. Boxes, ticks, mind maps, trees,
  tables and arrows are kept as those shapes. A sketch that is not text becomes a neutral line such as
  `[drawing: a curve]`.
- It **never invents**: no summary, no corrections, no translation, no added headings, no explanations. A word it
  cannot read is written `[?]` and the line is marked uncertain. The code rejects any output that does not fit
  the fixed shapes, and asks once more before giving up with a clear message.
- You can **edit** any word. Your correction always wins, and the note shows as edited.
- **Delete** hides the note in this app only, with Undo (like every other item).
- Notes are searchable in Find and appear in Revise under "My notes".

## Privacy: the free-tier key trade-off

Reading handwriting needs a vision model, so the photo is sent to Google's Gemini. With a free-tier key Google may
use that data to improve its products. So while `GEMINI_DATA_POLICY=fixtures_only` (the current setting) the app
refuses each upload (HTTP 409, "consent_required") until you tick, for that one upload, "Send this photo to
Google's Gemini (free tier) to be transcribed". Nothing else changes: background jobs (descriptions, embeddings,
syncs) are still blocked from sending your text, and the saved notes are not embedded or described by AI.

The original photo and the transcription are stored encrypted (the same key as the rest of your data). Note text
and image bytes are never written to logs.

## Switch to full privacy with a paid key

1. Create a paid-tier Gemini API key (paid-tier data is not used for training; check Google's current terms).
2. Put it in `GEMINI_API_KEYS` and set `GEMINI_DATA_POLICY=all`, then redeploy.
3. The consent tick is no longer asked for. Each note records `free_tier: false`. Note: `all` also lets the other
   features send your real documents to Gemini, so read docs/SECURITY.md before switching.

## UNVERIFIED

- That Gemini accepts the block schema as `response_json_schema` (it is recursive for boxes and trees). If a live
  upload returns "could not transcribe", the schema is the first thing to flatten.
- Transcription quality on real handwriting has not been tried live yet.
