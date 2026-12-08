# Nexus Workspace

> A visual node-based canvas workspace for developers and creators—combining a freeform canvas, notes, code snippets, image references, and node workflows in a focused, dark-oriented desktop interface.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/UI-PySide6%20%2F%20Qt-41CD52?logo=qt&logoColor=white)
![Architecture](https://img.shields.io/badge/Canvas-Qt%20Graphics%20View-009688)
![Status](https://img.shields.io/badge/Status-Active%20Development-blue)

---

## Overview

**Nexus Workspace** is a desktop visual workspace built around an infinite-style 2D canvas where information is organized as spatial nodes and linked visually. Rather than cloning existing tools, the project focuses on a distinct visual identity, low-clutter hierarchy, smooth ergonomics, and practical workflows for software and game development.

Primary use cases include:
- Mapping out software architectures, game systems, features, and project ideas on a visual canvas.
- Pairing notes and code snippets alongside visual references (*reference boards*).
- Connecting related concepts, tasks, and assets to see relationships at a glance.

---

## Tech Stack

- **Language:** Python
- **Desktop GUI & Canvas Engine:** PySide6 (**Qt Graphics View Framework**)
- **Local Persistence:** JSON (`workspace.json`) and local media/assets inside `.workspace/`

---

## Project Structure

Current layout (subject to growth as modules and features evolve):

```text
NexusWorkspace/
├── .workspace/
│   ├── assets/
│   └── workspace.json
├── src/
│   ├── canvas/
│   │   ├── items.py
│   │   └── view.py
│   ├── ui/
│   │   ├── main_window.py
│   │   └── theme.py
│   └── main.py
├── requirements.txt
├── run.bat
└── README.md
