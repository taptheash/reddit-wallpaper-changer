# Development Guide

The current developer guide is **[CLAUDE.md](CLAUDE.md)**: layout, commands, checks
before handing off a change, and runtime facts.

Quick start:

```
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pytest
cd src && python main.py
```

Build and relaunch the .exe: `build.bat`

(The earlier version of this file described the Reddit/PRAW design, which no longer exists.)
