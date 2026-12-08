Nexus Workspace

A visual workspace for developers, creators, and creative thinkers.

Nexus Workspace is an experimental desktop application designed to bring notes, code snippets, and visual references together in one flexible canvas.

Instead of organizing everything into separate documents and windows, Nexus provides a visual space where ideas can be arranged, connected, and developed.

Currently under development. Features and interfaces are subject to change.

Preview

Screenshots coming soon.

Current Features

Visual Canvas — A workspace for arranging ideas and content.

Draggable Nodes — Move notes and code snippets freely around the canvas.

Note Nodes — Write and organize ideas directly on the workspace.

Code Nodes — Keep code snippets and programming references nearby.

Image Import — Import local images as visual references.

Node Connections — Connect related nodes visually.

Multi-selection — Select multiple nodes on the canvas.

Zoom & Pan — Navigate the workspace freely.

Local Autosave — Preserve workspace data between sessions.

Planned Features

Layer management

Node grouping and alignment tools

Integrated terminal

Git and GitHub integration

Markdown support

Improved image reference management

Workspace and project management

Performance optimization

Tech Stack

Python

PySide6 / Qt

Qt Graphics View Framework

JSON-based local workspace storage

Installation

Requirements

Python 3.10 or newer

pip

1. Clone the repository

git clone https://github.com/YOUR-USERNAME/NexusWorkspace.git
cd NexusWorkspace

2. Install dependencies

pip install -r requirements.txt

3. Run Nexus

python src/main.py

On Windows, you can also use the provided run.bat file if available.

Project Structure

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

Workspace Data

Nexus stores workspace information locally inside the .workspace/ directory.

workspace.json stores node data, positions, and connections.

assets/ stores imported image references.

Important: Back up your .workspace/ directory before deleting or replacing project files.

Development Status

Nexus is currently an experimental personal project.

The main focus is building a flexible visual canvas and improving the overall experience before implementing more advanced developer tools.

Some features listed under Planned Features are not implemented yet.

Goals

The long-term goal of Nexus is to create a unified creative development environment where programming, visual research, and idea organization can coexist in one workspace.

License

No license has been specified yet. All rights reserved unless stated otherwise.
