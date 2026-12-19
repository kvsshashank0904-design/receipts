# Recording script: 5 clips, about 3½ minutes in total

Speak naturally. You don't need to say the words exactly. Pausing, stumbling and repeating a sentence are all fine, because Claude cuts them in the edit.

## Before you press record

1. Close WhatsApp, notifications and any other tabs. Zoom the browser to 125% (Ctrl and +).
2. Open the app (`.venv\Scripts\python.exe -m streamlit run app.py`).
3. In the sidebar, click **Reset memory**, then **Load history into memory**. Wait until it says *"Remembered 7 meeting(s)"*. Do this before recording.
4. Pick **2026-04-08 · Kirana Cloud · Diligence call** in the meeting dropdown.
5. OBS: record the full screen at 1920×1080 with your mic on.

---

## Clip A: face intro (about 30 s, webcam or phone)

> "Hi, I'm [NAME]. I built **Receipts**, an AI agent for investors that remembers every claim a startup founder makes and shows you the receipt when their story changes.
>
> An investor meets the same startup five or six times before investing, while tracking dozens of others. The founder's numbers drift between meetings: revenue, customers, team. Nobody re-reads three months of notes before every call. Receipts does, using Hindsight as its memory."

---

## Clip B: screen, memory OFF (about 40 s)

**Do:** in the sidebar, switch **Hindsight memory** to OFF. Click **Analyse with memory OFF**.

> "This is a real diligence call from the 8th of April, with Kirana Cloud's founder Rohan. First, memory is switched off, so this is a normal AI assistant that only sees today's meeting."

**Wait for the grey box, then point at it with your mouse.**

> "It says nothing in this conversation looks inconsistent. And it's right: inside one meeting, nothing is. The problem only shows up across time."

---

## Clip C: screen, memory ON (about 90 s, the main part)

**Do:** switch **Hindsight memory** to ON. Click **Analyse with memory ON**.

> "Now the same transcript, with Hindsight memory on."

**When the three red cards appear, move the mouse over each one as you talk.**

> "Three red cards.
>
> First: the founder says *₹4.2 crore ARR*. That sounds big, but it's ₹35 lakh a month. On the 3rd of March he told us *₹40 lakh MRR*. Revenue went down 12%, hidden by a change of units. And here's the receipt: his exact words and the date.
>
> Second: in January his co-founder Arjun *runs engineering*. Today Arjun is *advising part-time*.
>
> Third: the team went from 20 people to 14."

**Do:** scroll down and click **Show every memory call**.

> "Every card is backed by real Hindsight recall calls: you can see each query and what came back. The AI only reads the transcript. The comparison is plain code, so it can't invent an accusation. No receipt, no flag."

**Do:** on the **Team size** card, type in the box: `Support team outsourced to a partner in Indore` and click **Explained**. Then click **Analyse with memory ON** again.

> "Now I tell it the founder had a good reason for the team change. That verdict is saved in Hindsight. Let's analyse the meeting again…"

**Point at the grey card.**

> "…the team card is grey now: *not raised again*, and it quotes my own note back to me. It learned from me."

---

## Clip D: screen, try to fool it (about 30 s)

**Do:** click the **Try to fool it** tab. Leave Kirana Cloud selected and the example sentence as it is. Click **Check this statement**.

> "And this is the fun part. Pretend to be the founder and say something: *'We've only raised ₹2 crore, and we have 24 months of runway.'*"

**When the red cards appear:**

> "Caught. In January he said ₹3 crore, and 18 months of runway, so by now it should be about 13, not 24."

**Do:** click the **Founder timeline** tab and hold it for 3 seconds (the charts and trust score).

---

## Clip E: face ending (about 20 s)

> "What surprised me was that the hard part wasn't the AI model. It was deciding what the agent should remember, and in what shape. Hindsight let me keep exact facts with their dates in one place and the bigger picture in another, and it remembers my feedback too. That's what makes it get better every week. The code is on GitHub. Thanks for watching!"

**Also take one clear photo of your face** (good light, looking at the camera) for the YouTube thumbnail.

---

Put the files in `hindsight-hackathon/video/raw/` as `A.mp4`, `B.mp4`, `C.mp4`, `D.mp4`, `E.mp4`, plus the photo. One long recording is also fine: Claude will cut it.
