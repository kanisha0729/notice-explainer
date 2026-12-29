# Notice Explainer

Official English notices can be hard for family members to follow. Paste one and get a simple Tamil or English explanation, on screen and read aloud.

Built for the Sarvam Year-End Hackathon (Open Initiative).

## Sarvam products used
- Sarvam 105B (chat completion)
- Bulbul v3 (text to speech)

## Run it (Windows)
    py -m pip install -r requirements.txt
    copy .env.example .env
    notepad .env        (paste your Sarvam API key)
    py -m streamlit run app.py

## How it works
Paste a notice (up to 4000 characters), pick a language, then press "Explain".

## Limits
Explanations are AI-generated; check dates and amounts against the original. Do not paste private ID or account numbers. Nothing is saved between sessions.
