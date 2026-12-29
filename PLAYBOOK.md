# Submission playbook (deadline: Dec 29, 11:59 PM IST)

## 1. Set up (15 min)
1. Download the zip, right-click > Extract All.
2. Open the extracted `notice-explainer` folder, click the address bar, type `powershell`, press Enter.
3. Run `py -m pip install -r requirements.txt`
4. Get your API key from https://indus.sarvam.ai/key-management
5. Run `copy .env.example .env`, then `notepad .env`. Replace `paste_your_key_here` with your key and save.

## 2. Run and test (20 min)
1. Run `py -m streamlit run app.py` (a browser tab opens).
2. Paste this: "All students must pay the exam fee of Rs. 500 before 10 January at the college office. Bring your ID card."
3. Choose Tamil, press Explain. Check the date and amount are right and the audio plays.
4. Repeat in English.
5. If you see an error, copy the whole message and send it to Claude. Stop the app with Ctrl+C.

## 3. Push to GitHub (15 min)
1. On github.com create a **public** repo named `notice-explainer`. Do not add a README.
2. In the same folder run:

       git init
       git add .
       git status

3. Make sure `.env` is NOT in the list. `.env.example` should be.
4. Then run:

       git commit -m "Notice Explainer"
       git branch -M main
       git remote add origin https://github.com/kanisha0729/notice-explainer.git
       git push -u origin main

No git? Use "uploading an existing file" on the new repo page and upload every file EXCEPT `.env`.

## 4. Demo video (30 min)
Record with Win+Shift+R (Snipping Tool) and turn the microphone and system audio on. About 2 minutes:
1. 0:00 Problem: "Family members can struggle with English notices."
2. 0:20 Solution: "Paste it, read it and hear it in simple Tamil."
3. 0:40 Show it working with a sample notice in Tamil, then English.
4. 1:40 Name the two Sarvam products: Sarvam 105B and Bulbul v3.

Upload to YouTube (Unlisted) or Google Drive (Anyone with the link).

## 5. Submit (15 min, finish by 11:00 PM)
1. Open the repo and video links in a private window.
2. Go to https://tally.so/r/GeLR4p
3. Add every team member's name and email, track (Open Initiative), repo link and video link.
4. Live link: leave it out if the form allows.
5. Submit and screenshot the confirmation.
