"""Finding videos, reading their thumbnails, and the list model behind the table."""
import os
import re
from pathlib import Path

import av
from PySide6.QtCore import (QAbstractTableModel, QLocale, QModelIndex, QObject, QRunnable, Qt,
                            QThreadPool, Signal)
from PySide6.QtGui import QImage, QTransform

WAITING, UPLOADING, UPLOADED, FAILED = range(4)
THUMBNAIL, NAME, LOCATION, SIZE, STATUS, DELETE = range(6)
HEADERS = ["Video", "Name", "Location", "Size", "Status", ""]
THUMBNAIL_PIXELS = 320
VideoRole = Qt.ItemDataRole.UserRole


class Signals(QObject):
    state = Signal(str, int, object)     # path, state, percentage / id / error text
    activity = Signal(str)
    finished = Signal(str)               # problem text, empty when all went well
    scanned = Signal(int, object)
    thumbnail = Signal(str, QImage)


class ScanJob(QRunnable):
    def __init__(self, number, folder, signals):
        super().__init__()
        self.number, self.folder, self.signals = number, folder, signals

    def run(self):
        found = []
        for root, _, names in os.walk(self.folder):
            for name in names:
                if name.lower().endswith(".mp4") and not name.startswith("._"):
                    path = Path(root, name)
                    try:
                        found.append((path, path.stat().st_size))
                    except OSError:
                        pass
        self.signals.scanned.emit(self.number, found)


class ThumbnailJob(QRunnable):
    def __init__(self, path, signals):
        super().__init__()
        self.path, self.signals = path, signals

    def run(self):
        try:
            image = read_thumbnail(self.path)
        except Exception:  # damaged or unusual file: keep the plain file icon
            image = QImage()
        self.signals.thumbnail.emit(str(self.path), image)


def read_thumbnail(path, box=THUMBNAIL_PIXELS):
    with av.open(str(path)) as video:
        stream = video.streams.video[0]
        if video.duration:  # a little way in, since first frames are often black
            video.seek(min(video.duration // 10, 3 * av.time_base))
        frame = next(video.decode(stream), None)
        if frame is None:
            video.seek(0)
            frame = next(video.decode(stream))
        scale = min(box / frame.width, box / frame.height, 1)
        small = frame.reformat(width=max(2, round(frame.width * scale)),
                               height=max(2, round(frame.height * scale)), format="rgb24")
        plane = small.planes[0]
        image = QImage(bytes(plane), small.width, small.height, plane.line_size,
                       QImage.Format.Format_RGB888).copy()
        if frame.rotation:  # phone videos are often stored sideways
            image = image.transformed(QTransform().rotate(-frame.rotation))
        return image


def natural_key(text):
    """Sort like File Explorer: clip 2 comes before clip 10."""
    return [int(part) if part.isdecimal() else part
            for part in re.split(r"(\d+)", text.casefold())]


class Video:
    def __init__(self, path, size, video_id):
        self.path, self.key, self.size = path, str(path), size
        self.state = UPLOADED if video_id else WAITING
        self.video_id = video_id
        self.percent = 0
        self.error = ""
        self.image = None  # None: not requested yet

    def status_text(self):
        return {WAITING: "Not uploaded", UPLOADING: f"Uploading {self.percent}%",
                UPLOADED: "Uploaded", FAILED: "Failed"}[self.state]


class VideoModel(QAbstractTableModel):
    """All videos in the folder, of which the search and filter decide what is shown."""

    def __init__(self, signals):
        super().__init__()
        self.signals = signals
        self.all, self.by_key = [], {}
        self.videos, self.rows = [], {}   # the ones shown, and the row of each path
        self.search, self.state_filter = "", None
        self.sorting = (NAME, Qt.SortOrder.AscendingOrder)
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(2)
        self.requests = 0

    def set_videos(self, videos):
        self.pool.clear()
        self.all = videos
        self.by_key = {video.key: video for video in videos}
        self.refresh()

    def set_filter(self, search, states):
        self.search, self.state_filter = search.casefold(), states
        self.refresh()

    def sort(self, column, order=Qt.SortOrder.AscendingOrder):
        self.sorting = (column, order)
        self.refresh()

    def refresh(self):
        column, order = self.sorting
        keys = {LOCATION: lambda v: natural_key(str(v.path.parent)), SIZE: lambda v: v.size,
                STATUS: lambda v: v.state}
        by_name = lambda v: natural_key(v.path.name)
        self.beginResetModel()
        self.videos = [v for v in self.all if self.search in v.key.casefold()
                       and (self.state_filter is None or v.state in self.state_filter)]
        self.videos.sort(key=by_name)
        self.videos.sort(key=keys.get(column, by_name),
                         reverse=order == Qt.SortOrder.DescendingOrder)
        self.rows = {video.key: row for row, video in enumerate(self.videos)}
        self.endResetModel()

    def remove(self, video):
        """Take a deleted video out of the list, without scrolling the table."""
        self.all.remove(video)
        del self.by_key[video.key]
        row = self.rows.get(video.key)
        if row is not None:
            self.beginRemoveRows(QModelIndex(), row, row)
            del self.videos[row]
            self.rows = {v.key: i for i, v in enumerate(self.videos)}
            self.endRemoveRows()

    def changed(self, key):
        row = self.rows.get(key)
        if row is not None:
            self.dataChanged.emit(self.index(row, 0), self.index(row, DELETE))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.videos)

    def columnCount(self, parent=QModelIndex()):
        return len(HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal:
            if role == Qt.ItemDataRole.DisplayRole:
                return HEADERS[section]
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        video, column = self.videos[index.row()], index.column()
        if role == VideoRole:
            return video
        if role == Qt.ItemDataRole.DisplayRole:
            if column == SIZE:
                return QLocale().formattedDataSize(
                    video.size, 1, QLocale.DataSizeFormat.DataSizeTraditionalFormat)
            return {NAME: video.path.name, LOCATION: str(video.path.parent),
                    STATUS: video.status_text()}.get(column)
        if column == DELETE and role in (Qt.ItemDataRole.ToolTipRole,
                                         Qt.ItemDataRole.AccessibleTextRole):
            return "Delete from this computer" if video.state == UPLOADED else None
        if role == Qt.ItemDataRole.ToolTipRole:
            return video.error if column == STATUS and video.state == FAILED else video.key
        return None

    def request_thumbnail(self, video):
        """Called when a row comes into view, so only visible videos are read."""
        if video.image is None:
            video.image = QImage()
            self.requests += 1  # the newest request goes first
            self.pool.start(ThumbnailJob(video.path, self.signals), self.requests)

    def set_thumbnail(self, key, image):
        if key in self.by_key:
            self.by_key[key].image = image
            self.changed(key)
