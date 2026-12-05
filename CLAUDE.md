@AGENTS.md

## Claude Code specifics
- Shell is Windows: prefer the Bash tool (Git Bash); quote paths — the repo path contains spaces and `+`.
- Use `backend/.venv/Scripts/python` for Python commands.
- The repo lives in a Google Drive folder: Drive may drop `desktop.ini` files into `.git/`. If git reports `bad object refs/desktop.ini`, run `find .git -name desktop.ini -delete`.
- Course PDFs need a text extractor (no poppler installed); extract text with `pypdf` in a scratch venv, not the project venv.
