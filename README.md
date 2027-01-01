# Jarvis: AI Butler Assistant

A voice assistant for Windows with the personality of a dry British butler. Talk to it normally and it answers, "sir".

## What it can do
- Understands natural speech and follow-up questions
- Plays music on Spotify and changes the volume
- Opens apps and websites
- Searches the web
- Reads Gmail and Google Calendar (read only)
- Shows an animated world map
- Keeps a to-do list and sets timers
- Runs deep research
- Has a phone page, a lock screen and a just-for-fun "money LARP" mode
- Animated interface with a 3D knowledge galaxy


<img width="1914" height="874" alt="Screenshot 2027-01-01 132320" src="https://github.com/user-attachments/assets/552ed716-9b3a-4236-a2a5-9cfac277af8a" />
<img width="1910" height="889" alt="Screenshot 2027-01-01 132240" src="https://github.com/user-attachments/assets/409a456a-96ab-4596-904e-a2f993df6ce2" />
<img width="1919" height="891" alt="Screenshot 2027-01-01 132415" src="https://github.com/user-attachments/assets/55b7ea74-a3e1-4079-a5f1-7ddd4287680b" />

## What you need
- Windows and Python
- A Gemini API key, or Ollama for a local model
- Optional: Spotify Premium, a Tavily key for web search, a Google account for mail and calendar

## Getting started
1. Download this repository.
2. Copy `config.example.json` to `config.json` and add your own keys.
3. Run `start-all.bat`.
4. Open http://localhost:4700

Setup is still rough. Some features need extra steps, and the Kokoro voice files are not included. Better instructions are coming.

## Credits
I started the base by following another creator's prompts, then developed it on my own with the help of AI.

## License
MIT
