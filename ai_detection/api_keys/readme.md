# API keys

Everything in this folder except this readme is ignored by git (see `.gitignore`).

One file per service, containing **only the key** as plain text on one line
(no quotes, no `KEY=` prefix; a trailing newline is fine):

| File | Service | Where to get the key |
|---|---|---|
| `gemini.txt` | Google Gemini API | https://aistudio.google.com → Get API key |

An environment variable of the same name (`GEMINI_API_KEY`) wins over the file.

Claude needs no key file: `run_ai.py claude` uses the Claude Code CLI with your own
login (subscription). Run `claude auth login` once if it reports an expired login.
