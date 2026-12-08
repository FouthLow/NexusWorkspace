# Nexus Workspace

A local-first visual workspace for developer notes, art references, code snippets, and project organization.

## Requirements
- Windows 10/11
- Python 3.10+
- Git (optional for this starter)

## Setup
1. Extract this folder.
2. Open it in VS Code.
3. Run `setup.bat`.
4. Run `run.bat`.

Manual setup:
```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m src.main
```

## Included in this starter
- Dark desktop UI
- Sidebar and toolbar
- Canvas with grid
- Zoom using mouse wheel
- Pan using Space + left-drag or middle-drag
- A movable starter card

## Roadmap
1. Canvas nodes and persistence
2. Notes, code blocks, and image references
3. Drag-and-drop and URL import
4. Integrated terminal
5. Git/GitHub panel
