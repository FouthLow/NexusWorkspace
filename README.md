# Nexus Workspace

> A visual node-based canvas workspace for developers and creators—combining a freeform canvas, notes, code snippets, image references, and project navigation in a focused, dark-oriented desktop interface.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/UI-PySide6%20%2F%20Qt-41CD52?logo=qt&logoColor=white)
![Architecture](https://img.shields.io/badge/Canvas-Qt%20Graphics%20View-009688)
![Format](https://img.shields.io/badge/Document-.ns%20(JSON)-262834)
![Status](https://img.shields.io/badge/Status-Active%20Development-blue)

---

## Overview

**Nexus Workspace** is a lightweight desktop visual workspace built around an infinite-style 2D canvas where notes, code snippets, and visual references live as spatial nodes connected visually. Designed for low clutter and fast ergonomics, it pairs a project-aware file explorer with customizable themes, fonts, and keyboard-first workflows.

Primary use cases:
- Mapping out software architectures, game systems, features, and ideas on a freeform canvas.
- Pairing notes and code snippets alongside visual references (*reference boards*).
- Connecting related concepts, tasks, and local assets within self-contained project folders.

---

## Key Features

### Canvas & Nodes
- **Node Types:** Create **Note**, **Code Snippet**, and **Image** nodes directly on the canvas or by dragging local files into the viewport.
- **Visual Connections:** Link nodes together with interactive connect mode (`Esc` to cancel).
- **Tools & Navigation:** Switch between **Select**, **Pan**, and **Connect** modes, with **Fit View** and zoom controls (`25%–300%`) via a floating bottom dock and zoom pill.
- **Undo / Redo:** Snapshot-based canvas history (up to 40 steps) plus local text undo/redo inside node editors.

### Project & File Explorer
- **Project-Based Persistence:** Each workspace stores metadata in `.nexus/project.json`, imported images in `.nexus/assets/`, and boards as `.ns` JSON documents.
- **Collapsible Navigator Sidebar:** Smoothly toggleable, resizable file tree with custom monochrome SVG icons.
- **Conflict-Aware Drag & Drop:** Move files and folders inside the explorer with built-in prompts for **Merge**, **Keep Both**, **Replace**, or **Skip**.
- **Atomic Autosave:** Debounced background saving using temporary files (`.tmp`) to protect canvas data, with toggleable interval and last-project restore.

### Productivity & Customization
- **Command Palette (`Ctrl+K`):** Quickly search nodes, switch `.ns` canvases, or trigger commands.
- **Theme Presets:** Switch live between **Obsidian**, **Charcoal**, **Slate**, and **Paper**, paired with 6 accent colors (**Monochrome**, **Blue**, **Purple**, **Green**, **Amber**, **Rose**).
- **Custom Fonts:** Load local `.ttf` / `.otf` fonts for both the UI and code snippet nodes.
- **Canvas Grid Options:** Choose between `dots`, `lines`, or `none` with adjustable grid spacing.
- **Export:** Render the active canvas to a high-DPI **PNG** (up to 4096px) or export a standalone **.ns / JSON** copy.

---

## Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl + K` | Open Command Palette |
| `Ctrl + B` | Toggle Navigator Sidebar |
| `Ctrl + S` | Save Active Canvas |
| `Ctrl + Z` | Undo (text or canvas snapshot) |
| `Ctrl + Y` | Redo |
| `Ctrl + ,` | Open Settings |
| `Esc` | Cancel Connect Mode / Close Palette |

---

## Tech Stack

- **Language:** Python 3.10+
- **GUI & Canvas Engine:** PySide6 (**Qt Graphics View Framework**)
- **Icons:** Custom 25-icon monochrome SVG pack (`currentColor`) with 2x DPR caching
- **Persistence:** Atomic JSON (`.ns` canvases, `.nexus/project.json`) and `QSettings` for user preferences

---

## Project Structure

```text
NexusWorkspace/
├── assets/
│   └── icons/               # 25 monochrome SVG icons (currentColor)
├── src/
│   ├── canvas/
│   │   ├── items.py         # NodeItem & ConnectionItem
│   │   └── view.py          # CanvasView (pan, zoom, grid, file drop)
│   ├── ui/
│   │   ├── icons.py         # SVG loader, tinting & 2x DPR icon cache
│   │   ├── main_window.py   # MainWindow, Explorer, Command Palette, Undo/Redo
│   │   ├── settings_dialog.py
│   │   └── theme.py         # Theme presets, font loader & QSS generator
│   └── main.py
├── requirements.txt
├── run.bat
└── README.md
