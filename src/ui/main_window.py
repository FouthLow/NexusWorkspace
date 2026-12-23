import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QDir, QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFileDialog,
    QFileSystemModel,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from canvas.items import ConnectionItem, NodeItem
from canvas.view import CanvasView
from ui.theme import apply_theme

APP_DIR = Path(__file__).resolve().parents[2]
LEGACY_SAVE_FILE = APP_DIR / ".workspace" / "workspace.json"

PROJECT_METADATA_DIR = ".nexus"
PROJECT_METADATA_FILE = "project.json"
PROJECT_ASSET_DIR = "assets"

DOCUMENT_EXTENSION = ".ns"
DEFAULT_CANVAS_NAME = f"Untitled Canvas{DOCUMENT_EXTENSION}"
DEFAULT_FOLDER_NAME = "New Folder"
DEFAULT_FILE_NAME = "New File.txt"

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css",
    ".php", ".rs", ".cpp", ".c", ".h", ".cs", ".gd", ".json",
    ".xml", ".yaml", ".yml", ".sql", ".sh", ".bat", ".toml",
}
NOTE_EXTENSIONS = {".txt", ".md"}



class ExplorerTreeView(QTreeView):
    """Tree view with filesystem-aware, conflict-checked drag and drop."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.drop_handler = None

    def dropEvent(self, event):
        if self.drop_handler is None:
            event.ignore()
            return

        mime = event.mimeData()
        urls = mime.urls() if mime.hasUrls() else []
        source_paths = [
            Path(url.toLocalFile()) for url in urls if url.isLocalFile()
        ]

        if not source_paths:
            event.ignore()
            return

        target_index = self.indexAt(event.position().toPoint())
        target_path = (
            Path(self.model().filePath(target_index))
            if target_index.isValid()
            else None
        )

        if self.drop_handler(source_paths, target_path):
            event.setDropAction(Qt.MoveAction)
            event.accept()
        else:
            event.ignore()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        apply_theme(QApplication.instance())

        self.setWindowTitle("Nexus Workspace")
        self.resize(1440, 900)

        self.settings = QSettings("NexusWorkspace", "NexusWorkspace")

        self.project_root = None
        self.document_path = None

        self.nodes = {}
        self.connections = []
        self.pending_connection = None

        self.loading_document = False

        self._setup_explorer()
        self._build_ui()

        self.autosave = QTimer(self)
        self.autosave.setSingleShot(True)
        self.autosave.setInterval(1800)
        self.autosave.timeout.connect(self.save_workspace)

        self.view.scene().selectionChanged.connect(self._selection_changed)
        self.view.connect_click.connect(self._connect_click)
        self.view.files_dropped.connect(self._handle_canvas_drop)


        self._restore_last_project()

    # ==================================================
    # PROJECT SYSTEM
    # ==================================================

    def _project_metadata_path(self, root=None):
        root = root or self.project_root
        if root is None:
            return None
        return root / PROJECT_METADATA_DIR / PROJECT_METADATA_FILE

    def _initialize_project(self, root):
        root = Path(root).resolve()
        metadata_dir = root / PROJECT_METADATA_DIR
        metadata_file = metadata_dir / PROJECT_METADATA_FILE

        try:
            metadata_dir.mkdir(parents=True, exist_ok=True)

            if not metadata_file.exists():
                metadata = {
                    "name": root.name,
                    "version": 1,
                    "created": datetime.now(timezone.utc).isoformat(),
                    "application": "Nexus Workspace",
                }
                metadata_file.write_text(
                    json.dumps(metadata, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
            else:
                metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
                if not isinstance(metadata, dict):
                    raise ValueError("Invalid project metadata.")

        except (OSError, json.JSONDecodeError, ValueError) as error:
            QMessageBox.warning(self, "Project Initialization Failed", str(error))
            return False

        return True

    def _restore_last_project(self):
        last_project = self.settings.value("last_project", "")
        if not last_project:
            self.status_label.setText("Open a project to get started")
            return

        path = Path(last_project)
        if path.is_dir():
            self.open_project(path)
        else:
            self.status_label.setText("Open a project to get started")

    def create_project(self):
        parent = QFileDialog.getExistingDirectory(
            self,
            "Choose Project Location",
            str(Path.home()),
        )
        if not parent:
            return

        name, accepted = QInputDialog.getText(
            self,
            "New Project",
            "Project name:",
            text="New Project",
        )
        if not accepted or not name.strip():
            return

        name = self._clean_name(name)
        if not name or Path(name).name != name or name in (".", ".."):
            QMessageBox.warning(
                self,
                "Invalid Project Name",
                "Please enter a valid project name.",
            )
            return

        parent_path = Path(parent).resolve()
        project_path = parent_path / name

        if self._path_exists_ci(parent_path, name):
            suggested = self._unique_name(parent_path, name)
            answer = QMessageBox.question(
                self,
                "Project Already Exists",
                f"A folder named '{name}' already exists.\n\n"
                f"Use '{suggested}' instead?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if answer != QMessageBox.Yes:
                return
            project_path = parent_path / suggested

        try:
            project_path.mkdir(parents=True)
        except OSError as error:
            QMessageBox.warning(self, "Create Project Failed", str(error))
            return

        if not self.open_project(project_path):
            return

        if self.document_path is None:
            self.create_canvas(target_folder=project_path, default_name="Welcome")

    def open_project(self, root):
        root = Path(root).resolve()
        if not root.is_dir():
            return False

        if self.project_root == root:
            return True

        if not self._initialize_project(root):
            return False

        self.save_workspace()
        self._clear_canvas()

        self.project_root = root
        self.document_path = None

        self.settings.setValue("last_project", str(root))
        self.setWindowTitle(f"{root.name} - Nexus Workspace")
        self.project_name_label.setText(root.name)

        self.explorer_model.setRootPath(str(root))
        self.explorer.setRootIndex(self.explorer_model.index(str(root)))
        self.explorer.expandToDepth(0)

        documents = sorted(
            root.glob(f"*{DOCUMENT_EXTENSION}"),
            key=lambda item: item.name.lower(),
        )

        if documents:
            self._load_document(documents[0])
        else:
            self.create_canvas(target_folder=root, default_name="Welcome")

        self.status_label.setText(f"Project opened  •  {root.name}")
        return True

    def choose_project(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            "Open Project Folder",
            str(self.project_root or Path.home()),
        )
        if folder:
            self.open_project(folder)

    # ==================================================
    # DOCUMENT SYSTEM
    # ==================================================

    def create_canvas(self, target_folder=None, default_name=DEFAULT_CANVAS_NAME):
        if self.project_root is None:
            QMessageBox.information(
                self,
                "No Project",
                "Open or create a project first.",
            )
            return None

        folder = self._resolve_target_folder(target_folder)
        if folder is None:
            return None

        base_name = (
            default_name
            if Path(default_name).suffix.lower() == DOCUMENT_EXTENSION
            else f"{default_name}{DOCUMENT_EXTENSION}"
        )

        filename = self._ask_unique_name(
            "New Canvas",
            "Canvas name:",
            folder,
            base_name,
            required_suffix=DOCUMENT_EXTENSION,
        )
        if not filename:
            return None

        canvas_path = folder / filename
        if not self._is_within_project(canvas_path):
            QMessageBox.warning(
                self,
                "Invalid Path",
                "Canvas must stay inside the project folder.",
            )
            return None

        try:
            canvas_path.parent.mkdir(parents=True, exist_ok=True)
            canvas_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "application": "Nexus Workspace",
                        "nodes": [],
                        "connections": [],
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except OSError as error:
            QMessageBox.warning(self, "Create Canvas Failed", str(error))
            return None

        self.refresh_explorer()
        if self._load_document(canvas_path):
            return canvas_path
        return None

    def _serialize_document(self):
        nodes_data = []

        for node in self.nodes.values():
            payload = node.to_dict()
            image_path = payload.get("image_path")

            if image_path and self.project_root:
                image = Path(image_path).resolve()
                try:
                    payload["image_path"] = image.relative_to(
                        self.project_root
                    ).as_posix()
                except ValueError:
                    payload["image_path"] = str(image)

            nodes_data.append(payload)

        return {
            "version": 1,
            "application": "Nexus Workspace",
            "nodes": nodes_data,
            "connections": [edge.to_dict() for edge in self.connections],
        }

    def save_workspace(self):
        if self.document_path is None or self.loading_document:
            return False

        try:
            self.document_path.parent.mkdir(parents=True, exist_ok=True)
            data = self._serialize_document()

            temporary_file = self.document_path.with_name(
                f"{self.document_path.name}.tmp"
            )
            temporary_file.write_text(
                json.dumps(data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            temporary_file.replace(self.document_path)

            self.status_label.setText(f"Saved  •  {self.document_path.name}")
            return True

        except (OSError, TypeError, ValueError) as error:
            self.status_label.setText(f"Save failed: {error}")
            return False

    def _clear_canvas(self):
        self.view.scene().clear()
        self.nodes.clear()
        self.connections.clear()
        self._exit_connect_mode()
        self._selection_changed()

    def _resolve_image_path(self, stored_path):
        if not stored_path:
            return None

        path = Path(stored_path)
        if path.is_absolute():
            return str(path) if path.exists() else None

        if self.project_root:
            candidate = self.project_root / path
            if candidate.exists():
                return str(candidate.resolve())

        legacy_candidate = LEGACY_SAVE_FILE.parent / path
        if legacy_candidate.exists():
            return str(legacy_candidate.resolve())

        return None

    def _load_document(self, path):
        path = Path(path).resolve()

        if path.suffix.lower() != DOCUMENT_EXTENSION or not path.is_file():
            return False

        if self.document_path == path:
            return True

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Invalid document format.")

            saved_nodes = data.get("nodes", [])
            saved_connections = data.get("connections", [])

            if not isinstance(saved_nodes, list):
                raise ValueError("Invalid nodes data.")
            if not isinstance(saved_connections, list):
                raise ValueError("Invalid connections data.")

        except (OSError, json.JSONDecodeError, ValueError) as error:
            QMessageBox.warning(self, "Document Load Error", str(error))
            return False

        if self.document_path is not None and not self.save_workspace():
            answer = QMessageBox.question(
                self,
                "Save Failed",
                "The current document could not be saved.\n"
                "Continue opening another document?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return False

        self.loading_document = True
        try:
            self._clear_canvas()

            for item in saved_nodes:
                if not isinstance(item, dict):
                    continue

                image_path = self._resolve_image_path(item.get("image_path"))
                self._new_node(
                    kind=item.get("kind", "note"),
                    title=item.get("title"),
                    body=item.get("body", ""),
                    image_path=image_path,
                    pos=(item.get("x", 0), item.get("y", 0)),
                    node_id=item.get("id"),
                )

            for item in saved_connections:
                if not isinstance(item, dict):
                    continue

                source = self.nodes.get(item.get("source"))
                target = self.nodes.get(item.get("target"))

                if source and target and source is not target:
                    edge = ConnectionItem(source, target)
                    self.view.scene().addItem(edge)
                    self.connections.append(edge)

            self.document_path = path

        except Exception as error:
            self._clear_canvas()
            QMessageBox.warning(self, "Document Error", str(error))
            return False
        finally:
            self.loading_document = False

        self._update_document_title()
        self.status_label.setText(f"Opened  •  {path.name}")
        return True

    # ==================================================
    # EXPLORER & FILESYSTEM HELPERS
    # ==================================================

    def _setup_explorer(self):
        self.explorer_model = QFileSystemModel(self)
        self.explorer_model.setFilter(QDir.AllEntries | QDir.NoDotAndDotDot)
        self.explorer_model.setReadOnly(True)
        self.explorer_model.setRootPath("")

    def refresh_explorer(self):
        if self.project_root is None or not hasattr(self, "explorer"):
            return

        self.explorer_model.setRootPath(str(self.project_root))
        self.explorer.setRootIndex(self.explorer_model.index(str(self.project_root)))

    def _resolve_target_folder(self, target_folder=None):
        if self.project_root is None:
            return None

        folder = Path(target_folder).resolve() if target_folder else self.project_root.resolve()
        if folder.exists() and folder.is_file():
            folder = folder.parent.resolve()

        if not folder.is_dir() or not self._is_within_project(folder):
            return None

        return folder

    def _is_within_project(self, candidate):
        if self.project_root is None:
            return False
        return self._path_contains(self.project_root, candidate)

    @staticmethod
    def _path_exists_ci(folder, name):
        folder = Path(folder)
        if not folder.is_dir():
            return False
        target_lower = name.lower()
        try:
            return any(entry.name.lower() == target_lower for entry in folder.iterdir())
        except OSError:
            return False

    @staticmethod
    def _find_matching_entry_ci(folder, name):
        folder = Path(folder)
        if not folder.is_dir():
            return None
        target_lower = name.lower()
        try:
            for entry in folder.iterdir():
                if entry.name.lower() == target_lower:
                    return entry
        except OSError:
            return None
        return None

    @classmethod
    def _name_taken_ci(cls, folder, filename, ignore_path=None):
        folder = Path(folder)
        match = cls._find_matching_entry_ci(folder, filename)
        if match is None:
            return False

        if ignore_path is not None:
            try:
                if match.resolve() == Path(ignore_path).resolve():
                    return False
            except OSError:
                pass

        return True

    @staticmethod
    def _clean_name(name):
        if not isinstance(name, str):
            return ""
        cleaned = name.strip()
        if not cleaned or cleaned in (".", ".."):
            return ""
        if Path(cleaned).name != cleaned:
            return ""
        for char in '<>:/\\|?*':
            cleaned = cleaned.replace(char, "_")
        cleaned = cleaned.rstrip(". ")
        if not cleaned or cleaned in (".", ".."):
            return ""
        return cleaned

    @classmethod
    def _unique_name(cls, folder, filename, ignore_path=None):
        folder = Path(folder)
        if not cls._name_taken_ci(folder, filename, ignore_path=ignore_path):
            return filename

        source = Path(filename)
        stem = source.stem or "Item"
        suffix = source.suffix
        number = 2

        while True:
            candidate_name = f"{stem} {number}{suffix}"
            if not cls._name_taken_ci(folder, candidate_name, ignore_path=ignore_path):
                return candidate_name
            number += 1

    def _ask_unique_name(
        self,
        title,
        label,
        folder,
        default_name,
        required_suffix=None,
        ignore_path=None,
    ):
        """Prompt for a name; if it exists (case-insensitive), offer alternatives."""
        folder = Path(folder)
        suggested = self._unique_name(folder, default_name, ignore_path=ignore_path)

        while True:
            name, accepted = QInputDialog.getText(
                self,
                title,
                label,
                text=suggested,
            )

            if not accepted:
                return None

            cleaned = self._clean_name(name)
            if not cleaned:
                QMessageBox.warning(
                    self,
                    "Invalid Name",
                    "Please enter a valid name without path separators or reserved characters.",
                )
                suggested = self._unique_name(
                    folder,
                    default_name,
                    ignore_path=ignore_path,
                )
                continue

            if required_suffix and not cleaned.lower().endswith(required_suffix.lower()):
                cleaned = f"{cleaned}{required_suffix}"

            candidate = folder / cleaned
            if not self._is_within_project(candidate):
                QMessageBox.warning(
                    self,
                    "Invalid Path",
                    "The resulting path is outside the project folder.",
                )
                continue

            if not self._name_taken_ci(folder, cleaned, ignore_path=ignore_path):
                return cleaned

            suggested = self._unique_name(folder, cleaned, ignore_path=ignore_path)
            answer = QMessageBox.question(
                self,
                "Name Already Exists",
                f"'{cleaned}' already exists.\n\n"
                f"Use the available name '{suggested}' instead?",
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
                QMessageBox.Yes,
            )

            if answer == QMessageBox.Yes:
                return suggested
            if answer == QMessageBox.Cancel:
                return None

    def create_folder(self, target_folder=None):
        folder = self._resolve_target_folder(target_folder)
        if folder is None:
            return

        name = self._ask_unique_name(
            "New Folder",
            "Folder name:",
            folder,
            DEFAULT_FOLDER_NAME,
        )
        if name is None:
            return

        destination = folder / name
        if not self._is_within_project(destination):
            return

        try:
            destination.mkdir()
            self.refresh_explorer()
        except OSError as error:
            QMessageBox.warning(self, "Create Folder Failed", str(error))

    def create_file(self, target_folder=None):
        folder = self._resolve_target_folder(target_folder)
        if folder is None:
            return

        name = self._ask_unique_name(
            "New File",
            "File name:",
            folder,
            DEFAULT_FILE_NAME,
        )
        if name is None:
            return

        target = folder / name
        if not self._is_within_project(target):
            return

        try:
            if target.suffix.lower() == DOCUMENT_EXTENSION:
                target.write_text(
                    json.dumps(
                        {
                            "version": 1,
                            "application": "Nexus Workspace",
                            "nodes": [],
                            "connections": [],
                        },
                        indent=2,
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )
            else:
                target.touch(exist_ok=False)
        except OSError as error:
            QMessageBox.warning(self, "Create File Failed", str(error))
            return

        self.refresh_explorer()

        if target.suffix.lower() == DOCUMENT_EXTENSION:
            self._load_document(target)

    def _explorer_path(self, index):
        if not index.isValid():
            return None
        return Path(self.explorer_model.filePath(index))

    def _open_explorer_file(self, path):
        path = Path(path).resolve()
        if path.suffix.lower() == DOCUMENT_EXTENSION:
            self._load_document(path)
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _explorer_double_clicked(self, index):
        path = self._explorer_path(index)
        if path is not None and path.is_file():
            self._open_explorer_file(path)

    def _explorer_context_menu(self, position):
        index = self.explorer.indexAt(position)
        path = self._explorer_path(index) if index.isValid() else self.project_root
        if path is None:
            return

        target_folder = path.parent if path.is_file() else path

        menu = QMenu(self)
        new_canvas_action = menu.addAction("New Canvas")
        new_file_action = menu.addAction("New File")
        new_folder_action = menu.addAction("New Folder")
        menu.addSeparator()
        open_action = menu.addAction("Open") if path.is_file() else None
        rename_action = menu.addAction("Rename")
        delete_action = menu.addAction("Delete")

        selected = menu.exec(self.explorer.viewport().mapToGlobal(position))

        if selected == new_canvas_action:
            self.create_canvas(target_folder)
        elif selected == new_file_action:
            self.create_file(target_folder)
        elif selected == new_folder_action:
            self.create_folder(target_folder)
        elif selected == open_action and path.is_file():
            self._open_explorer_file(path)
        elif selected == rename_action:
            self._rename_path(path)
        elif selected == delete_action:
            self._delete_path(path)

    def _rename_path(self, path):
        if self.project_root is None:
            return

        path = Path(path).resolve()
        if path == self.project_root or not self._is_within_project(path):
            return

        required_suffix = (
            DOCUMENT_EXTENSION
            if path.is_file() and path.suffix.lower() == DOCUMENT_EXTENSION
            else None
        )

        new_name = self._ask_unique_name(
            "Rename",
            "New name:",
            path.parent,
            path.name,
            required_suffix=required_suffix,
            ignore_path=path,
        )
        if new_name is None or new_name == path.name:
            return

        target = path.with_name(new_name)
        if not self._is_within_project(target):
            QMessageBox.warning(
                self,
                "Invalid Path",
                "Target path is outside the project folder.",
            )
            return

        if self.document_path is not None and self._path_contains(path, self.document_path):
            if not self.save_workspace():
                return

        old_document = self.document_path

        try:
            self._move_entry(path, target)
            if old_document is not None and self._path_contains(path, old_document):
                relative = old_document.relative_to(path)
                self.document_path = (target / relative).resolve()
                self._update_document_title()
            self.refresh_explorer()
            self.status_label.setText(f"Renamed to  •  {target.name}")
        except OSError as error:
            QMessageBox.warning(self, "Rename Failed", str(error))

    @staticmethod
    def _path_contains(parent, child):
        try:
            Path(child).resolve().relative_to(Path(parent).resolve())
            return True
        except (ValueError, OSError):
            return False

    def _update_document_title(self):
        if self.document_path is not None and self.project_root is not None:
            self.setWindowTitle(
                f"{self.document_path.name} - "
                f"{self.project_root.name} - Nexus Workspace"
            )
        elif self.project_root is not None:
            self.setWindowTitle(f"{self.project_root.name} - Nexus Workspace")

    def _delete_path(self, path):
        if self.project_root is None:
            return

        path = Path(path).resolve()
        if path == self.project_root or not self._is_within_project(path):
            QMessageBox.warning(
                self,
                "Cannot Delete",
                "The project root cannot be deleted from Explorer.",
            )
            return

        if self.document_path is not None and self._path_contains(path, self.document_path):
            QMessageBox.warning(
                self,
                "Cannot Delete",
                "The active document or its parent folder cannot be deleted while open.",
            )
            return

        item_type = "folder and all of its contents" if path.is_dir() else "file"
        answer = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Delete {item_type} '{path.name}' permanently?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            self.refresh_explorer()
            self.status_label.setText(f"Deleted  •  {path.name}")
        except OSError as error:
            QMessageBox.warning(self, "Delete Failed", str(error))

            # ==================================================
    # DRAG AND DROP (MOVE + CONFLICT HANDLING)
    # ==================================================

    @staticmethod
    def _move_entry(source, destination):
        """Move a file or directory across same or different drives safely."""
        source = Path(source)
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(destination))

    def _drop_paths(self, source_paths, target_path):
        """Move dropped filesystem paths into a folder with collision handling."""
        if self.project_root is None:
            return False

        destination = self._resolve_target_folder(target_path)
        if destination is None:
            return False

        moved_any = False
        active_doc_moved = False

        for raw_source in source_paths:
            source = Path(raw_source).resolve()

            if not source.exists():
                continue

            if source == self.project_root or not self._is_within_project(source):
                QMessageBox.warning(
                    self,
                    "Invalid Move",
                    f"Cannot move '{source.name}' outside the project folder.",
                )
                continue

            if source == destination or self._path_contains(source, destination):
                QMessageBox.warning(
                    self,
                    "Invalid Move",
                    f"Cannot move '{source.name}' into itself or one of its subfolders.",
                )
                continue

            if source.parent.resolve() == destination:
                continue

            if self.document_path is not None and self._path_contains(source, self.document_path):
                if not self.save_workspace():
                    continue

            existing_match = self._find_matching_entry_ci(destination, source.name)
            target = existing_match.resolve() if existing_match is not None else (destination / source.name)

            try:
                outcome = self._move_item_with_conflicts(source, target)
                if outcome == "cancel":
                    break
                if outcome in ("moved", "merged"):
                    moved_any = True
                    if self.document_path is not None and self._path_contains(destination, self.document_path):
                        active_doc_moved = True
            except OSError as error:
                QMessageBox.warning(
                    self,
                    "Move Failed",
                    f"Could not move '{source.name}'.\n\n{error}",
                )

        if moved_any:
            self.refresh_explorer()
            if active_doc_moved and self.document_path is not None:
                self.save_workspace()
            self.status_label.setText("Explorer items moved")

        return moved_any

    def _move_item_with_conflicts(self, source, target):
        source = Path(source).resolve()
        target = Path(target).resolve()

        if not target.exists():
            self._move_entry(source, target)
            self._update_active_document_after_move(source, target)
            return "moved"

        # Both items are folders: offer Merge, Keep Both, Skip, Cancel.
        if source.is_dir() and target.is_dir():
            choice = self._ask_folder_conflict(source, target)
            if choice == "cancel":
                return "cancel"
            if choice == "skip":
                return "skipped"

            if choice == "keep":
                alternate = self._unique_name(target.parent, source.name, ignore_path=source)
                new_target = (target.parent / alternate).resolve()
                self._move_entry(source, new_target)
                self._update_active_document_after_move(source, new_target)
                return "moved"

            # Merge: move children individually without silent loss on error.
            any_child_moved = False
            remaining_errors = []

            for child in list(source.iterdir()):
                child_resolved = child.resolve()
                existing_child = self._find_matching_entry_ci(target, child_resolved.name)
                child_target = (
                    existing_child.resolve()
                    if existing_child is not None
                    else (target / child_resolved.name).resolve()
                )

                try:
                    child_result = self._move_item_with_conflicts(child_resolved, child_target)
                    if child_result == "cancel":
                        return "cancel"
                    if child_result in ("moved", "merged"):
                        any_child_moved = True
                except OSError as error:
                    remaining_errors.append(f"{child_resolved.name}: {error}")

            try:
                if source.exists() and not any(source.iterdir()):
                    source.rmdir()
            except OSError:
                pass

            if remaining_errors:
                raise OSError("\n".join(remaining_errors))

            return "merged" if any_child_moved else "skipped"

        # File vs file or mismatched entry type conflict: Replace, Keep Both, Skip, Cancel.
        choice = self._ask_file_conflict(source, target)
        if choice == "cancel":
            return "cancel"
        if choice == "skip":
            return "skipped"

        if choice == "keep":
            alternate = self._unique_name(target.parent, source.name, ignore_path=source)
            new_target = (target.parent / alternate).resolve()
            self._move_entry(source, new_target)
            self._update_active_document_after_move(source, new_target)
            return "moved"

        if choice == "replace":
            if self.document_path is not None and self._path_contains(target, self.document_path):
                QMessageBox.warning(
                    self,
                    "Cannot Replace Active Document",
                    "The destination contains or matches the currently open document.\n"
                    "Choose Keep Both or Skip instead.",
                )
                return "skipped"

            confirm = QMessageBox.question(
                self,
                "Confirm Replace",
                f"Replace existing '{target.name}' at:\n{target}?\n\n"
                "This action cannot be undone.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if confirm != QMessageBox.Yes:
                return "skipped"

            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()

            self._move_entry(source, target)
            self._update_active_document_after_move(source, target)
            return "moved"

        return "skipped"

    def _ask_folder_conflict(self, source, target):
        box = QMessageBox(self)
        box.setWindowTitle("Folder Conflict")
        box.setText(f"Folder '{target.name}' already exists in the destination.")
        box.setInformativeText(
            "Merge combines contents recursively. Keep Both moves the folder with a new name."
        )

        merge_button = box.addButton("Merge", QMessageBox.AcceptRole)
        keep_button = box.addButton("Keep Both", QMessageBox.ActionRole)
        skip_button = box.addButton("Skip", QMessageBox.DestructiveRole)
        box.addButton("Cancel", QMessageBox.RejectRole)

        box.setDefaultButton(merge_button)
        box.exec()

        clicked = box.clickedButton()
        if clicked == merge_button:
            return "merge"
        if clicked == keep_button:
            return "keep"
        if clicked == skip_button:
            return "skip"
        return "cancel"

    def _ask_file_conflict(self, source, target):
        box = QMessageBox(self)
        box.setWindowTitle("File Conflict")
        box.setText(f"'{target.name}' already exists in the destination.")
        box.setInformativeText(
            "Choose Replace to overwrite after confirmation, Keep Both for a new name, or Skip."
        )

        replace_button = box.addButton("Replace", QMessageBox.DestructiveRole)
        keep_button = box.addButton("Keep Both", QMessageBox.AcceptRole)
        skip_button = box.addButton("Skip", QMessageBox.ActionRole)
        box.addButton("Cancel", QMessageBox.RejectRole)

        box.setDefaultButton(keep_button)
        box.exec()

        clicked = box.clickedButton()
        if clicked == replace_button:
            return "replace"
        if clicked == keep_button:
            return "keep"
        if clicked == skip_button:
            return "skip"
        return "cancel"

    def _update_active_document_after_move(self, old_path, new_path):
        if self.document_path is None:
            return

        old_resolved = Path(old_path).resolve()
        new_resolved = Path(new_path).resolve()
        active = self.document_path.resolve()

        if old_resolved == active:
            self.document_path = new_resolved
            self._update_document_title()
        elif self._path_contains(old_resolved, active):
            relative = active.relative_to(old_resolved)
            self.document_path = (new_resolved / relative).resolve()
            self._update_document_title()

    # ==================================================
    # UI
    # ==================================================

    def _build_ui(self):
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # TOP BAR
        top = QWidget()
        top.setObjectName("topbar")
        bar = QHBoxLayout(top)
        bar.setContentsMargins(14, 8, 14, 8)
        bar.setSpacing(6)

        brand = QLabel("NEXUS")
        brand.setObjectName("brandLabel")
        bar.addWidget(brand)

        self.project_name_label = QLabel("No Project")
        self.project_name_label.setObjectName("projectBadge")
        bar.addWidget(self.project_name_label)
        bar.addStretch()

        project_buttons = [
            ("New Project", self.create_project),
            ("Open Project", self.choose_project),
        ]
        for label, callback in project_buttons:
            button = QPushButton(label)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(callback)
            bar.addWidget(button)

        sep = QWidget()
        sep.setObjectName("topbarSeparator")
        sep.setFixedWidth(1)
        bar.addWidget(sep)

        node_buttons = [
            ("＋ Note", self.add_note),
            ("</> Code", self.add_code),
            ("▧ Image", self.add_image),
        ]
        for label, callback in node_buttons:
            button = QPushButton(label)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(callback)
            bar.addWidget(button)

        self.connect_button = QPushButton("↗ Connect")
        self.connect_button.setCheckable(True)
        self.connect_button.setCursor(Qt.PointingHandCursor)
        self.connect_button.setToolTip("Toggle connect mode (Esc to cancel)")
        self.connect_button.clicked.connect(self.toggle_connect)
        bar.addWidget(self.connect_button)

        delete_btn = QPushButton("Delete")
        delete_btn.setObjectName("dangerButton")
        delete_btn.setCursor(Qt.PointingHandCursor)
        delete_btn.clicked.connect(self.delete_selected)
        bar.addWidget(delete_btn)

        root.addWidget(top)

        # SPLITTER
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setHandleWidth(1)

        # EXPLORER
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setMinimumWidth(190)
        sidebar.setMaximumWidth(420)

        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(0)

        header = QWidget()
        header.setObjectName("sidebarHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(12, 8, 8, 8)
        header_layout.setSpacing(2)

        explorer_title = QLabel("EXPLORER")
        explorer_title.setObjectName("sidebarTitle")
        header_layout.addWidget(explorer_title)
        header_layout.addStretch()

        self.new_canvas_button = self._small_button("＋")
        self.new_canvas_button.setToolTip("New Canvas")
        self.new_canvas_button.clicked.connect(lambda: self.create_canvas())

        self.new_file_button = self._small_button("▤")
        self.new_file_button.setToolTip("New File")
        self.new_file_button.clicked.connect(lambda: self.create_file())

        self.new_folder_button = self._small_button("▰")
        self.new_folder_button.setToolTip("New Folder")
        self.new_folder_button.clicked.connect(lambda: self.create_folder())

        self.delete_explorer_button = self._small_button("⌫")
        self.delete_explorer_button.setToolTip("Delete selected file or folder")
        self.delete_explorer_button.clicked.connect(self._delete_selected_explorer_item)

        self.refresh_button = self._small_button("⟳")
        self.refresh_button.setToolTip("Refresh")
        self.refresh_button.clicked.connect(self.refresh_explorer)

        for button in (
            self.new_canvas_button,
            self.new_file_button,
            self.new_folder_button,
            self.delete_explorer_button,
            self.refresh_button,
        ):
            header_layout.addWidget(button)

        sidebar_layout.addWidget(header)

        self.explorer = ExplorerTreeView()
        self.explorer.setObjectName("explorerTree")
        self.explorer.drop_handler = self._drop_paths
        self.explorer.setModel(self.explorer_model)

        self.explorer.setHeaderHidden(True)
        self.explorer.hideColumn(1)
        self.explorer.hideColumn(2)
        self.explorer.hideColumn(3)

        self.explorer.setAnimated(True)
        self.explorer.setIndentation(16)
        self.explorer.setSortingEnabled(True)
        self.explorer.sortByColumn(0, Qt.AscendingOrder)
        self.explorer.setEditTriggers(QTreeView.NoEditTriggers)
        self.explorer.setContextMenuPolicy(Qt.CustomContextMenu)
        self.explorer.customContextMenuRequested.connect(self._explorer_context_menu)
        self.explorer.doubleClicked.connect(self._explorer_double_clicked)

        self.explorer.setDragEnabled(True)
        self.explorer.setAcceptDrops(True)
        self.explorer.setDropIndicatorShown(True)
        self.explorer.setDragDropMode(QAbstractItemView.DragDrop)
        self.explorer.setDefaultDropAction(Qt.MoveAction)

        sidebar_layout.addWidget(self.explorer, 1)
        self.splitter.addWidget(sidebar)

        # CANVAS
        self.view = CanvasView(self)
        self.splitter.addWidget(self.view)
        self.splitter.setSizes([250, 1190])

        root.addWidget(self.splitter, 1)

        # FOOTER
        footer = QWidget()
        footer.setObjectName("footer")
        foot = QHBoxLayout(footer)
        foot.setContentsMargins(14, 5, 14, 5)

        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("statusLabel")
        foot.addWidget(self.status_label)
        foot.addStretch()

        self.selection_label = QLabel("0 selected")
        self.selection_label.setObjectName("selectionLabel")
        foot.addWidget(self.selection_label)

        root.addWidget(footer)
        self.setCentralWidget(central)

        save_action = QAction(self)
        save_action.setShortcut(QKeySequence.Save)
        save_action.triggered.connect(self.save_workspace)
        self.addAction(save_action)

        cancel_connect_action = QAction(self)
        cancel_connect_action.setShortcut(Qt.Key_Escape)
        cancel_connect_action.triggered.connect(self._exit_connect_mode)
        self.addAction(cancel_connect_action)

    def _delete_selected_explorer_item(self):
        index = self.explorer.currentIndex()
        if not index.isValid():
            return
        path = self._explorer_path(index)
        if path is not None:
            self._delete_path(path)

    def _exit_connect_mode(self):
        if not hasattr(self, "view"):
            return
        was_active = self.view.connect_mode or self.pending_connection is not None
        self.view.connect_mode = False
        self.pending_connection = None
        self.view.viewport().setCursor(Qt.ArrowCursor)
        if hasattr(self, "connect_button"):
            self.connect_button.setChecked(False)
        if was_active and hasattr(self, "status_label"):
            self.status_label.setText("Ready")

    def _small_button(self, text):
        button = QPushButton(text)
        button.setObjectName("iconButton")
        button.setFixedSize(26, 26)
        button.setCursor(Qt.PointingHandCursor)
        return button

    # ==================================================
    # NODE SYSTEM
    # ==================================================

    def _new_node(
        self,
        kind,
        title=None,
        body="",
        image_path=None,
        pos=None,
        node_id=None,
    ):
        node_id = node_id or uuid.uuid4().hex[:10]
        node = NodeItem(node_id, kind, title, body, image_path)
        self.view.scene().addItem(node)

        if pos is None:
            center = self.view.mapToScene(self.view.viewport().rect().center())
            offset = len(self.nodes) * 25
            pos = (center.x() - 135 + offset, center.y() - 95 + offset)

        node.setPos(pos[0], pos[1])
        self.nodes[node_id] = node

        node.title_item.document().contentsChanged.connect(self._schedule_save)
        node.body_item.document().contentsChanged.connect(self._schedule_save)

        self._schedule_save()
        return node

    def add_note(self):
        if self.document_path is None:
            QMessageBox.information(self, "No Canvas", "Create or open a canvas first.")
            return
        self._new_node("note")

    def add_code(self):
        if self.document_path is None:
            QMessageBox.information(self, "No Canvas", "Create or open a canvas first.")
            return
        self._new_node("code")

    def add_image(self):
        if self.document_path is None or self.project_root is None:
            QMessageBox.information(
                self,
                "No Canvas",
                "Open a project and canvas first.",
            )
            return

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Image",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)",
        )
        if not path:
            return

        asset_dir = self.project_root / PROJECT_METADATA_DIR / PROJECT_ASSET_DIR

        try:
            asset_dir.mkdir(parents=True, exist_ok=True)
            source = Path(path)
            destination = asset_dir / f"{uuid.uuid4().hex[:8]}_{source.name}"
            shutil.copy2(source, destination)
        except OSError as error:
            QMessageBox.warning(self, "Import Failed", str(error))
            return

        self._new_node(
            "image",
            title=source.stem,
            image_path=str(destination.resolve()),
        )

    # ==================================================
    # CONNECTION SYSTEM
    # ==================================================

    def toggle_connect(self):
        if self.view.connect_mode:
            self._exit_connect_mode()
        else:
            self.view.connect_mode = True
            self.pending_connection = None
            self.connect_button.setChecked(True)
            self.status_label.setText("Connect mode: select two nodes (Esc to cancel)")
            self.view.viewport().setCursor(Qt.CrossCursor)

    def _connect_click(self, node):
        if node is None:
            return

        if self.pending_connection is None:
            self.pending_connection = node
            self.status_label.setText("Source selected — click target node")
            return

        source = self.pending_connection
        target = node
        self.pending_connection = None

        if source is target:
            return

        already_connected = any(
            (edge.source is source and edge.target is target)
            or (edge.source is target and edge.target is source)
            for edge in self.connections
        )
        if already_connected:
            return

        edge = ConnectionItem(source, target)
        self.view.scene().addItem(edge)
        self.connections.append(edge)

        self.status_label.setText("Nodes connected successfully")
        self._schedule_save()

    # ==================================================
    # DELETE NODE
    # ==================================================

    def delete_selected(self):
        selected = self.view.scene().selectedItems()
        selected_nodes = [item for item in selected if isinstance(item, NodeItem)]
        if not selected_nodes:
            return

        selected_ids = {node.node_id for node in selected_nodes}

        if self.pending_connection is not None and self.pending_connection.node_id in selected_ids:
            self.pending_connection = None

        for edge in list(self.connections):
            if (
                edge.source.node_id in selected_ids
                or edge.target.node_id in selected_ids
            ):
                if edge in edge.source.edges:
                    edge.source.edges.remove(edge)
                if edge in edge.target.edges:
                    edge.target.edges.remove(edge)
                self.view.scene().removeItem(edge)
                self.connections.remove(edge)

        for node in selected_nodes:
            self.view.scene().removeItem(node)
            self.nodes.pop(node.node_id, None)

        self._schedule_save()

    # ==================================================
    # SELECTION & AUTOSAVE
    # ==================================================

    def _selection_changed(self):
        count = len(
            [
                item
                for item in self.view.scene().selectedItems()
                if isinstance(item, NodeItem)
            ]
        )
        self.selection_label.setText(f"{count} selected")

    def _schedule_save(self):
        if (
            hasattr(self, "autosave")
            and not self.loading_document
            and self.document_path is not None
        ):
            self.autosave.start()

    def _handle_canvas_drop(self, file_paths, scene_pos):
        if self.document_path is None or self.project_root is None:
            QMessageBox.information(
                self,
                "No Canvas",
                "Open a project and canvas first before dropping files.",
            )
            return

        asset_dir = self.project_root / PROJECT_METADATA_DIR / PROJECT_ASSET_DIR
        created = 0

        for idx, path in enumerate(file_paths):
            source = Path(path).resolve()
            if not source.is_file():
                continue

            ext = source.suffix.lower()
            drop_x = scene_pos.x() + (idx * 28)
            drop_y = scene_pos.y() + (idx * 28)

            if ext in IMAGE_EXTENSIONS:
                try:
                    # Jika file sudah di dalam folder project, pakai langsung.
                    # Jika dari luar project, salin ke .nexus/assets supaya aman.
                    if self._is_within_project(source):
                        image_path = str(source)
                    else:
                        asset_dir.mkdir(parents=True, exist_ok=True)
                        destination = asset_dir / f"{uuid.uuid4().hex[:8]}_{source.name}"
                        shutil.copy2(source, destination)
                        image_path = str(destination.resolve())
                except OSError as error:
                    QMessageBox.warning(self, "Import Failed", str(error))
                    continue

                self._new_node(
                    "image",
                    title=source.stem,
                    image_path=image_path,
                    pos=(drop_x, drop_y),
                )
                created += 1

            elif ext in CODE_EXTENSIONS:
                try:
                    content = source.read_text(encoding="utf-8", errors="replace")
                except OSError as error:
                    QMessageBox.warning(self, "Read Failed", str(error))
                    continue

                self._new_node(
                    "code",
                    title=source.name,
                    body=content,
                    pos=(drop_x, drop_y),
                )
                created += 1

            elif ext in NOTE_EXTENSIONS:
                try:
                    content = source.read_text(encoding="utf-8", errors="replace")
                except OSError as error:
                    QMessageBox.warning(self, "Read Failed", str(error))
                    continue

                self._new_node(
                    "note",
                    title=source.stem,
                    body=content,
                    pos=(drop_x, drop_y),
                )
                created += 1

        if created:
            self.status_label.setText(f"Dropped {created} item(s) onto canvas")


    # ==================================================
    # CLOSE
    # ==================================================

    def closeEvent(self, event):
        self.save_workspace()
        event.accept()