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
