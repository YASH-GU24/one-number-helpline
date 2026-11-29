# One Number — 3-Minute Demo Video (assembly plan)

Target length: **2:55**. The narration is already recorded — AI voiceover files
are in `demo/voiceover/` (listen to `ALL-combined.wav` for a full read-through,
~82 s of speech). You assemble: voiceover + two real call recordings + screen
captures of the dashboard.

## Raw material

| Asset | Where to get it |
|---|---|
| Voiceover segments 01–07 | `demo/voiceover/*.wav` (ready) |
| Ayushman call audio (2m05s) | Dashboard interaction `04:50:17` — download from the interaction page you linked |
| Eligibility call audio | Dashboard interaction `04:54:39` — same, download |
| Dashboard screen capture | Record one-number-helpline.onrender.com while the Ayushman card pops in (or re-stage: the board is wiped on each deploy, so do one fresh call, or screen-record the KB editor separately) |

Trim the call recordings: **Ayushman to ~65 s** (keep: request + 2 field
questions, then jump-cut to read-back, confirmation, and reference number) and
**eligibility to ~30 s** (question → one follow-up → verdict).

## Timeline

| Time | Audio | On screen |
|---|---|---|
| 0:00–0:16 | `01-hook` (16 s) | Dashboard hero, slow zoom toward the CALL NOW card |
| 0:16–0:23 | `02-ayushman-lead` (7 s) | Phone dialling the number, dashboard visible behind |
| 0:23–1:28 | **Ayushman call clip, trimmed to 65 s** | Split view: call waveform + dashboard; when it submits, the application card animates in — hold on it |
| 1:28–1:43 | `03-ayushman-after` (15 s) | Hover the application card: name, village, reference number highlighted |
| 1:43–1:50 | `04-eligibility-lead` (7 s) | Cut back to the phone |
| 1:50–2:20 | **Eligibility call clip, trimmed to 30 s** | Keep the verdict sentence intact — it's the payoff |
| 2:20–2:31 | `05-eligibility-after` (11 s) | Still frame of the call, or captions of the verdict |
| 2:31–2:46 | `06-platform` (15 s) | KB editor: edit a scheme field, press Save |
| 2:46–2:57 | `07-close` (11 s) | Dashboard hero, zoom to the number: 0 7965 861481 |

## Narration text (as recorded)

1. **Hook** — "India has a portal for everything, and crores of people who
   can't use any of them. No smartphone, no internet, no English. So we built
   the opposite of a portal. One Number. A single phone line that gets
   government work done. And it's live right now."
2. **Ayushman lead** — "Watch a real call. Ramesh wants an Ayushman health
   card. He just dials the number and talks, in Hindi."
3. **Ayushman after** — "Two minutes of conversation. Name, family, village.
   Read back, confirmed, submitted. The application appears on the live
   dashboard before he hangs up, with a reference number he can track any time."
4. **Eligibility lead** — "It doesn't just take applications. Ask whether a
   scheme fits you, and it asks the right questions back."
5. **Eligibility after** — "A clear verdict, with the reason. No guesswork and
   no misinformation. Verdicts come from a rules engine, and facts come from a
   live knowledge base."
6. **Platform** — "And that knowledge base is just a web page. Edit a scheme,
   press save, and the very next call answers with the new information. Swap
   the schemes for loan products, and the same engine becomes a bank's
   helpline tomorrow."
7. **Close** — "One Number. Every service, one phone call, from any phone in
   India. Call it yourself. Zero, seven nine six five, eight six one, four
   eight one."

## Assembly tips

- iMovie or CapCut is enough: drop the voiceover segments on one audio track,
  call clips on another, screen recordings on video.
- Duck the call audio to ~20% under narration if they ever overlap; otherwise
  keep them sequential as in the timeline.
- Add subtitles for the Hindi call sections so non-Hindi-speaking judges can
  follow (the interaction pages show the transcript — copy from there).
- Keep one untrimmed call recording as a backup "it's real" artifact.
- Want a different narrator voice, slower pace, or a Hindi narration track?
  The segments regenerate in seconds — just ask.
