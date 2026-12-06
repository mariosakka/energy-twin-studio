@AGENTS.md

## Claude Code specifics
- Shell is Windows: prefer the Bash tool (Git Bash); quote paths — the repo path contains spaces and `+`.
- Use `backend/.venv/Scripts/python` for Python commands.
- Course PDFs need a text extractor (no poppler installed); extract text with `pypdf` in a scratch venv, not the project venv.
