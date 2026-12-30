"""The main window."""
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QFile, QRect, QRectF, QSettings, QSize, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QFontDatabase, QFontMetrics, QIcon,
                           QKeySequence, QPainter, QPalette, QPen, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QMessageBox,
                               QProgressBar, QPushButton, QStyledItemDelegate, QStyle,
                               QTableView, QVBoxLayout, QWidget)

from . import APP_NAME, storage, theme
from .videos import (DELETE, FAILED, LOCATION, NAME, STATUS, THUMBNAIL, UPLOADED, UPLOADING,
                     WAITING, ScanJob, Signals, Video, VideoModel, VideoRole)
from .youtube import Uploader

ROW_HEIGHT = 64
FILTERS = [("All videos", None), ("Not uploaded", {WAITING, UPLOADING, FAILED}),
           ("Uploaded", {UPLOADED}), ("Failed", {FAILED})]


def delete_button_rect(cell, scale):
    side = round(34 * scale)
    button = QRect(0, 0, side, side)
    button.moveCenter(cell.center())
    return button


class ComboBox(QComboBox):
    """A drop-down list with the arrow drawn in the colour of the theme."""
    arrow = None

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.arrow:
            size = self.arrow.deviceIndependentSize().toSize()
            QPainter(self).drawPixmap(self.width() - size.width() - 8,
                                      (self.height() - size.height()) // 2, self.arrow)


class Cell(QStyledItemDelegate):
    """Draws the table cells: thumbnails, text, and the status labels."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    def paint(self, painter, option, index):
        c, scale = self.window.colors, self.window.scale
        video, column = index.data(VideoRole), index.column()
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor(c["select"]))
        painter.save()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        if column == THUMBNAIL:
            self.paint_thumbnail(painter, option.rect, video)
        elif column == STATUS:
            self.paint_status(painter, option.rect, video, c, scale)
        elif column == DELETE:
            if video.state == UPLOADED:
                self.paint_delete_button(painter, option.rect, video, scale)
        else:
            font = QFont(option.font)
            font.setPixelSize(round((15 if column == NAME else 13) * scale))
            painter.setFont(font)
            painter.setPen(QColor(c["text"] if column == NAME else c["muted"]))
            pad = round(12 * scale)
            area = option.rect.adjusted(pad, 0, -pad, 0)
            text = QFontMetrics(font).elidedText(index.data(), Qt.TextElideMode.ElideMiddle,
                                                 area.width())
            painter.drawText(area, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        painter.restore()

    def paint_thumbnail(self, painter, rect, video):
        self.window.model.request_thumbnail(video)
        area = rect.adjusted(5, 5, -5, -5)
        if video.image is None or video.image.isNull():
            size = round(26 * self.window.scale)
            target = QRect(0, 0, size, size)
            target.moveCenter(area.center())
            painter.drawPixmap(target, self.window.video_icon)
            return
        size = video.image.size().scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRect(0, 0, size.width(), size.height())
        target.moveCenter(area.center())
        painter.drawImage(target, video.image)

    def paint_delete_button(self, painter, rect, video, scale):
        button = delete_button_rect(rect, scale)
        hot = self.window.table.hot_key == video.key
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.DELETE_HOVER if hot else theme.DELETE))
        painter.drawRoundedRect(button, 7 * scale, 7 * scale)
        size = round(20 * scale)
        icon = QRect(0, 0, size, size)
        icon.moveCenter(button.center())
        painter.drawPixmap(icon, self.window.trash_icon)

    def paint_status(self, painter, rect, video, c, scale):
        name = {UPLOADED: "uploaded", FAILED: "failed", UPLOADING: "uploading",
                WAITING: "waiting"}[video.state]
        fill, border, ink = c[name]
        font = QFont(self.window.font())
        font.setPixelSize(round(12 * scale))
        font.setWeight(QFont.Weight.Bold)
        text, height, pad = video.status_text(), round(24 * scale), round(11 * scale)
        check = round(15 * scale) if video.state == UPLOADED else 0
        width = QFontMetrics(font).horizontalAdvance(text) + 2 * pad + (check and check + 4)
        label = QRectF(rect.x() + round(12 * scale), rect.center().y() - height / 2 + 0.5,
                       width, height)
        painter.setPen(QPen(QColor(border), 1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(label, height / 2, height / 2)
        inside = label.adjusted(pad, 0, -pad, 0)
        if check:
            painter.drawPixmap(QRectF(inside.x() - 2, label.center().y() - check / 2, check,
                                      check).toRect(), self.window.check_icon)
            inside.adjust(check + 2, 0, 4, 0)
        painter.setFont(font)
        painter.setPen(QColor(ink))
        painter.drawText(inside, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)


class Table(QTableView):
    """The video table. Shows a hint in the middle when there is nothing to list."""
    delete_clicked = Signal(object)
    hint = ""
    hot_key = None      # the video whose delete button is under the mouse
    pressed_key = None
    widths = (100, 0, 0, 95, 150, 56)

    def set_hint(self, text):
        self.hint = text
        self.viewport().update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_columns()

    def button_at(self, position):
        """Return the video whose delete button is at this position, if any."""
        index = self.indexAt(position)
        if index.isValid() and index.column() == DELETE:
            video = index.data(VideoRole)
            if video.state == UPLOADED and delete_button_rect(
                    self.visualRect(index), self.window().scale).contains(position):
                return video
        return None

    def set_hot(self, video):
        key = video.key if video else None
        if key != self.hot_key:
            self.hot_key = key
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if key
                                      else Qt.CursorShape.ArrowCursor)
            self.viewport().update()

    def mouseMoveEvent(self, event):
        self.set_hot(self.button_at(event.position().toPoint()))
        if not self.pressed_key:
            super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.set_hot(None)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        video = self.button_at(event.position().toPoint())
        self.pressed_key = None
        if video and event.button() == Qt.MouseButton.LeftButton:
            self.pressed_key = video.key
        else:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.button_at(event.position().toPoint()):
            self.mousePressEvent(event)
        else:
            super().mouseDoubleClickEvent(event)

    def mouseReleaseEvent(self, event):
        if not self.pressed_key:
            super().mouseReleaseEvent(event)
            return
        video, key = self.button_at(event.position().toPoint()), self.pressed_key
        self.pressed_key = None
        if video and video.key == key:
            self.delete_clicked.emit(video)

    def fit_columns(self):
        """Name and location share the room that the other columns leave."""
        scale = self.window().scale
        fixed = sum(round(width * scale) for width in self.widths)
        room = max(self.viewport().width() - fixed, round(220 * scale))
        for column, width in enumerate(self.widths):
            self.setColumnWidth(column, round(width * scale))
        name = round(room * 0.54)
        self.setColumnWidth(NAME, name)
        self.setColumnWidth(LOCATION, room - name)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.model().rowCount():
            painter = QPainter(self.viewport())
            painter.setPen(QColor(self.window().colors["muted"]))
            painter.drawText(self.viewport().rect().adjusted(24, 24, -24, -24),
                             Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.hint)


class Window(QWidget):
    def __init__(self):
        super().__init__(objectName="window")
        self.setWindowTitle(APP_NAME)
        self.settings = QSettings(str(storage.SETTINGS_FILE), QSettings.Format.IniFormat)
        self.mode = "dark" if self.settings.value("mode") == "dark" else "light"
        self.colors = theme.THEMES[self.mode]
        self.scale = max(0.85, min(float(self.settings.value("scale", 1.0)), 2.2))
        self.signals = Signals()
        self.uploader = None
        self.scanning = False
        self.scan_number = 0
        self.run_total = self.run_done = 0
        self.current_key = None
        self.confirm_delete = True

        self.search = QLineEdit(placeholderText="Search for videos...")
        self.search.textChanged.connect(self.apply_filter)
        self.filter = ComboBox()
        self.filter.addItems([name for name, _ in FILTERS])
        self.filter.setAccessibleName("Show")
        self.filter.currentIndexChanged.connect(self.apply_filter)
        self.folder_field = QLineEdit(readOnly=True, placeholderText="No folder selected")
        self.folder_field.setAccessibleName("Selected folder")
        self.folder_field.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.folder_button = QPushButton("Select Folder", clicked=self.select_folder)
        self.refresh_button = QPushButton("Refresh", clicked=self.refresh_folder)

        self.model = VideoModel(self.signals)
        self.table = Table(self)
        self.table.setAccessibleName("Videos")
        self.table.setModel(self.model)
        self.table.setItemDelegate(Cell(self))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setTabKeyNavigation(False)
        self.table.setWordWrap(False)
        self.table.setMouseTracking(True)
        self.table.delete_clicked.connect(lambda video: self.delete_videos([video]))
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(NAME, Qt.SortOrder.AscendingOrder)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_menu)
        self.table.doubleClicked.connect(lambda index: self.open_video(index.data(VideoRole)))
        self.table.selectionModel().selectionChanged.connect(self.update_buttons)
        self.model.modelReset.connect(self.update_buttons)

        self.all_button = QPushButton("Upload All", clicked=lambda: self.start(self.model.all))
        self.selected_button = QPushButton(
            "Upload Selected", clicked=lambda: self.start(self.selected_videos()))
        self.stop_button = QPushButton("Stop", clicked=self.stop)

        self.summary = QLabel()
        self.progress = QProgressBar(textVisible=False)
        self.progress.setAccessibleName("Total progress")
        self.smaller_button = self.square_button("Smaller text (Ctrl -)", lambda: self.zoom(-0.15))
        self.larger_button = self.square_button("Larger text (Ctrl +)", lambda: self.zoom(0.15))
        self.theme_button = self.square_button("", self.switch_theme)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(self.row(self.search, self.filter, (self.folder_field, 1),
                                  self.folder_button, self.refresh_button))
        layout.addWidget(self.table, 1)
        layout.addLayout(self.row(self.all_button, self.selected_button, None, self.stop_button))
        layout.addLayout(self.row((self.summary, 1), self.progress, self.smaller_button,
                                  self.larger_button, self.theme_button, top=0))

        self.signals.scanned.connect(self.show_videos)
        self.signals.thumbnail.connect(self.model.set_thumbnail)
        self.signals.state.connect(self.video_changed)
        self.signals.activity.connect(self.summary.setText)
        self.signals.finished.connect(self.upload_finished)
        for key, step in (("Ctrl++", 0.15), ("Ctrl+=", 0.15), ("Ctrl+-", -0.15), ("Ctrl+0", 0)):
            QShortcut(QKeySequence(key), self, lambda s=step: self.zoom(s))
        QShortcut(QKeySequence("Ctrl+F"), self, self.search.setFocus)
        QShortcut(QKeySequence("F5"), self, self.refresh_folder)
        QShortcut(QKeySequence("Delete"), self.table,
                  lambda: self.delete_videos(self.selected_videos()),
                  context=Qt.ShortcutContext.WidgetShortcut)

        self.resize(1000, 680)
        if self.settings.contains("geometry"):
            self.restoreGeometry(self.settings.value("geometry"))
        self.apply_theme()
        self.progress.hide()
        self.table.set_hint("Select a folder to see the videos in it.")
        self.show_counts()
        folder = self.settings.value("folder", "")
        if folder and Path(folder).is_dir():
            self.open_folder(folder)
        self.folder_button.setFocus()

    @staticmethod
    def square_button(tip, action):
        button = QPushButton(clicked=action, toolTip=tip, accessibleName=tip)
        button.setProperty("square", True)
        return button

    @staticmethod
    def row(*items, top=8):
        layout = QHBoxLayout()
        layout.setContentsMargins(10, top, 10, 8)
        layout.setSpacing(8)
        for item in items:
            if item is None:
                layout.addStretch(1)
            elif isinstance(item, tuple):
                layout.addWidget(*item)
            else:
                layout.addWidget(item)
        return layout

    # Appearance

    def apply_theme(self):
        c, scale = self.colors, self.scale
        app = QApplication.instance()
        app.styleHints().setColorScheme(
            Qt.ColorScheme.Dark if self.mode == "dark" else Qt.ColorScheme.Light)
        palette = app.palette()
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(c["muted"]))
        app.setPalette(palette)
        app.setStyleSheet(theme.style_sheet(c, scale))
        ratio = self.devicePixelRatioF()
        self.video_icon = theme.pixmap("video", c["muted"], round(26 * scale), ratio)
        self.check_icon = theme.pixmap("check", c["uploaded"][2], round(15 * scale), ratio)
        self.trash_icon = theme.pixmap("trash", "#ffffff", round(20 * scale), ratio)
        self.filter.arrow = theme.pixmap("chevron", c["text"], round(16 * scale), ratio)
        size = round(18 * scale)
        for button, name in ((self.all_button, "upload"), (self.selected_button, "selected"),
                             (self.stop_button, "stop"), (self.smaller_button, "smaller"),
                             (self.larger_button, "larger"),
                             (self.theme_button, "moon" if self.mode == "light" else "sun")):
            button.setIcon(theme.icon(name, c, size))
            button.setIconSize(QSize(size, size))
        tip = "Dark mode" if self.mode == "light" else "Light mode"
        self.theme_button.setToolTip(tip)
        self.theme_button.setAccessibleName(tip)
        self.search.setFixedWidth(round(170 * scale))
        self.filter.setFixedWidth(round(140 * scale))
        self.progress.setFixedWidth(round(220 * scale))
        self.table.verticalHeader().setDefaultSectionSize(round(ROW_HEIGHT * scale))
        self.table.fit_columns()
        self.color_title_bar()

    def color_title_bar(self):
        """Give the Windows 11 title bar the colour of the window."""
        if sys.platform != "win32":
            return
        import ctypes
        for attribute, name in ((35, "window"), (36, "text")):
            color = QColor(self.colors[name])
            value = ctypes.c_int(color.red() | color.green() << 8 | color.blue() << 16)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(int(self.winId())), attribute, ctypes.byref(value), 4)

    def switch_theme(self):
        self.mode = "dark" if self.mode == "light" else "light"
        self.colors = theme.THEMES[self.mode]
        self.settings.setValue("mode", self.mode)
        self.apply_theme()

    def zoom(self, step):
        self.scale = max(0.85, min(self.scale + step, 2.2)) if step else 1.0
        self.settings.setValue("scale", self.scale)
        self.apply_theme()

    # Folder

    def select_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select folder", self.folder_field.text())
        if folder:
            self.open_folder(folder)

    def refresh_folder(self):
        if self.folder_field.text() and not self.uploader and not self.scanning:
            self.open_folder(self.folder_field.text())

    def open_folder(self, folder):
        folder = str(Path(folder).resolve())
        self.settings.setValue("folder", folder)
        self.folder_field.setText(folder)
        self.folder_field.setCursorPosition(0)
        self.folder_field.setToolTip(folder)
        self.scanning = True
        self.model.set_videos([])
        self.table.set_hint("Looking for videos...")
        self.summary.setText("Looking for videos")
        self.scan_number += 1
        QThreadPool.globalInstance().start(ScanJob(self.scan_number, folder, self.signals))

    def show_videos(self, number, found):
        if number != self.scan_number:
            return  # another folder was selected in the meantime
        try:
            log = storage.load_log()
        except (OSError, ValueError):
            log = {}
            self.show_problem("The list of finished uploads can't be read, so videos you "
                              "uploaded before are shown as not uploaded.\n\n"
                              f"{storage.LOG_FILE}")
        self.scanning = False
        self.model.set_videos([Video(path, size, storage.uploaded_id(log, path, size))
                               for path, size in found])
        self.table.set_hint("No videos match your search." if found
                            else "There are no mp4 videos in this folder.")
        self.show_counts()

    def apply_filter(self):
        self.model.set_filter(self.search.text(), FILTERS[self.filter.currentIndex()][1])

    def selected_videos(self):
        rows = sorted(index.row() for index in self.table.selectionModel().selectedRows())
        return [self.model.videos[row] for row in rows]

    # Uploading

    def start(self, videos):
        if self.uploader:
            return
        paths = [video.path for video in videos if video.state != UPLOADED]
        if not paths:
            return
        if not storage.TOKEN_FILE.exists() and not storage.SECRET_FILE.exists() \
                and not self.ask_for_sign_in_file():
            return
        self.run_total, self.run_done, self.current_key = len(paths), 0, None
        self.progress.setRange(0, self.run_total * 100)
        self.progress.setValue(0)
        self.progress.show()
        self.table.setFocus()
        self.uploader = Uploader(paths, self.signals)
        self.update_buttons()
        self.uploader.thread.start()

    def stop(self):
        if self.uploader:
            self.uploader.stop.set()
            self.stop_button.setEnabled(False)
            self.summary.setText("Stopping")

    def ask_for_sign_in_file(self):
        box = QMessageBox(QMessageBox.Icon.Information, APP_NAME,
                          "To upload to your channel, the program needs the sign-in file you "
                          "downloaded from Google Cloud.", parent=self)
        box.setInformativeText("Its name starts with client_secret and ends with .json. "
                               "You only have to do this once.")
        choose = box.addButton("Select File", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        if box.clickedButton() is not choose:
            return False
        name, _ = QFileDialog.getOpenFileName(self, "Select sign-in file",
                                              str(Path.home() / "Downloads"),
                                              "Sign-in file (*.json)")
        if not name:
            return False
        if not storage.is_sign_in_file(name):
            self.show_problem("This is not the right file. In Google Cloud, create a client of "
                              "type \"Desktop app\" and download its JSON file.")
            return False
        shutil.copyfile(name, storage.SECRET_FILE)
        return True

    def video_changed(self, key, state, detail):
        video = self.model.by_key.get(key)
        if not video:
            return
        video.state = state
        if state == UPLOADING:
            video.percent = detail
            if key != self.current_key:
                self.follow(key)
        elif state == UPLOADED:
            video.video_id = detail
        elif state == FAILED:
            video.error = detail
        if state in (UPLOADED, FAILED):
            self.run_done += 1
        self.progress.setValue(self.run_done * 100
                               + (video.percent if state == UPLOADING else 0))
        self.model.changed(key)

    def follow(self, key):
        """Scroll along with the uploads, unless the user scrolled somewhere else."""
        previous, row = self.model.rows.get(self.current_key), self.model.rows.get(key)
        view = self.table.viewport().rect()
        if row is not None and (previous is None or view.intersects(
                self.table.visualRect(self.model.index(previous, NAME)))):
            self.table.scrollTo(self.model.index(row, THUMBNAIL))
        self.current_key = key

    def upload_finished(self, problem):
        self.uploader = None
        self.progress.hide()
        self.apply_filter()
        self.show_counts()
        if problem:
            self.show_problem(problem)

    def update_buttons(self):
        idle = not self.uploader and not self.scanning
        self.all_button.setEnabled(idle and any(v.state != UPLOADED for v in self.model.all))
        self.selected_button.setEnabled(
            idle and any(v.state != UPLOADED for v in self.selected_videos()))
        self.stop_button.setEnabled(self.uploader is not None
                                    and not self.uploader.stop.is_set())
        self.folder_button.setEnabled(not self.uploader)
        self.refresh_button.setEnabled(idle and bool(self.folder_field.text()))

    def show_counts(self):
        videos = self.model.all
        text = f"{len(videos)} video{'' if len(videos) == 1 else 's'}"
        if videos:
            text += f", {sum(v.state == UPLOADED for v in videos)} uploaded"
        failed = sum(v.state == FAILED for v in videos)
        if failed:
            text += f", {failed} failed"
        self.summary.setText(text if self.folder_field.text() else "")

    def show_problem(self, text):
        box = QMessageBox(QMessageBox.Icon.Warning, APP_NAME, text,
                          QMessageBox.StandardButton.Ok, self)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.open()

    # Deleting videos

    def delete_videos(self, videos):
        """Move uploaded videos to the Recycle Bin. Other videos are never touched."""
        videos = [video for video in videos if video.state == UPLOADED]
        if not videos or (self.confirm_delete and not self.ask_to_delete(videos)):
            return
        problems = []
        for video in videos:
            problem = self.delete_file(video)
            if problem:
                problems.append(f"{video.path.name}: {problem}")
            else:
                self.model.remove(video)
        self.table.set_hot(None)
        self.update_buttons()
        if not self.uploader:
            self.show_counts()
        if problems:
            more = f"\n\nand {len(problems) - 5} more" if len(problems) > 5 else ""
            self.show_problem("Not deleted:\n\n" + "\n\n".join(problems[:5]) + more)

    def ask_to_delete(self, videos):
        name = f'"{videos[0].path.name}"' if len(videos) == 1 \
            else f"{len(videos)} uploaded videos"
        box = QMessageBox(QMessageBox.Icon.Warning, APP_NAME,
                          f"Move {name} to the Recycle Bin?", parent=self)
        box.setInformativeText("This only deletes the file on this computer. "
                               "YouTube keeps its own copy, in lower quality.")
        dont_ask = QCheckBox("Don't ask again until I close the program", box)
        box.setCheckBox(dont_ask)
        delete = box.addButton("Delete", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
        box.exec()
        if box.clickedButton() is not delete:
            return False
        self.confirm_delete = not dont_ask.isChecked()
        return True

    @staticmethod
    def delete_file(video):
        """Delete one file. Returns the reason if that wasn't possible."""
        try:
            if video.path.stat().st_size != video.size:
                return "The file has changed since it was listed. Press Refresh first."
        except FileNotFoundError:
            return ""  # already gone
        except OSError:
            return "The file can't be opened."
        try:
            storage.add_to_log(video.path, video.video_id, video.size)
        except (OSError, ValueError):
            return "The list of finished uploads can't be saved."
        if not QFile(video.key).moveToTrash():
            return ("Windows can't move it to the Recycle Bin. It may be open in another "
                    "program, or on a drive without a Recycle Bin.")
        return ""

    # Opening videos

    @staticmethod
    def open_video(video):
        QDesktopServices.openUrl(QUrl.fromLocalFile(video.key))

    def show_menu(self, position):
        index = self.table.indexAt(position)
        if not index.isValid():
            return
        video = index.data(VideoRole)
        menu = QMenu(self)
        menu.addAction("Open video", lambda: self.open_video(video))
        menu.addAction("Open folder", lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(video.path.parent))))
        view = menu.addAction("View on YouTube", lambda: QDesktopServices.openUrl(
            QUrl(f"https://www.youtube.com/watch?v={video.video_id}")))
        view.setEnabled(video.state == UPLOADED)
        if video.state == FAILED:
            menu.addAction("Why did this fail?", lambda: self.show_problem(
                f"{video.path.name}\n\n{video.error}"))
        menu.exec(self.table.viewport().mapToGlobal(position))

    def closeEvent(self, event):
        if self.uploader:
            answer = QMessageBox.question(
                self, APP_NAME, "Videos are still uploading. Stop and close?\n\nThe video that "
                "is uploading now will start over next time.")
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            if self.uploader:
                self.uploader.stop.set()
                self.uploader.thread.join(5)
        self.model.pool.clear()
        self.model.pool.waitForDone(3000)
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.sync()
        event.accept()


def run():
    storage.prepare()
    if sys.platform == "win32":  # own taskbar button instead of Python's
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VideoUploader")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    for font in (storage.ASSETS / "fonts").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(font))
    app.setWindowIcon(QIcon(str(storage.ASSETS / "app.ico")))
    window = Window()
    window.show()
    return app.exec()
