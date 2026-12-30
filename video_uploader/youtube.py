"""Signing in to Google and uploading videos to YouTube."""
import json
import random
import sys
import threading

import httplib2
from google.auth.exceptions import GoogleAuthError, RefreshError, TransportError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from . import APP_NAME
from .storage import SECRET_FILE, TOKEN_FILE, add_to_log
from .videos import FAILED, UPLOADED, UPLOADING, WAITING

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
CHUNK_SIZE = 2 * 1024 * 1024  # small enough that Stop reacts quickly
MAX_RETRIES = 8
SIGN_IN_TIMEOUT = 300
LIMIT_REASONS = {"quotaExceeded", "dailyLimitExceeded", "uploadLimitExceeded",
                 "rateLimitExceeded", "userRateLimitExceeded"}


class Stopped(Exception):
    """The Stop button was pressed."""


class CannotContinue(Exception):
    """A problem that would affect every video, so the whole run ends."""


class VideoFailed(Exception):
    """A problem with one video only."""


def make_title(path):
    # YouTube allows at most 100 characters and no angle brackets.
    title = path.stem.replace("<", "").replace(">", "").strip()
    return title[:100] or "Untitled"


def explain(error):
    """Return (reason codes, readable message) for an error from YouTube."""
    try:
        details = json.loads(error.content)["error"]
        reasons = {e.get("reason") for e in details.get("errors", [])}
        return reasons, details.get("message") or f"YouTube error {error.resp.status}"
    except (ValueError, KeyError, TypeError, AttributeError):
        return set(), f"YouTube error {error.resp.status}"


def keep_awake(on):
    """Stop Windows from going to sleep during an upload (the screen may turn off)."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x1 if on else 0))


class Uploader:
    """Uploads videos one by one on a background thread, reporting through signals."""

    def __init__(self, paths, signals):
        self.paths = paths
        self.signals = signals
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        problem = ""
        keep_awake(True)
        try:
            youtube = self.sign_in()
            for number, path in enumerate(self.paths, 1):
                self.check_stop()
                self.signals.activity.emit(f"Uploading {number} of {len(self.paths)}")
                self.signals.state.emit(str(path), UPLOADING, 0)
                try:
                    video_id, size = self.upload(youtube, path)
                except VideoFailed as error:
                    self.signals.state.emit(str(path), FAILED, str(error))
                    continue
                except Exception:
                    self.signals.state.emit(str(path), WAITING, None)
                    raise
                add_to_log(path, video_id, size)
                self.signals.state.emit(str(path), UPLOADED, video_id)
        except Stopped:
            pass
        except CannotContinue as error:
            problem = str(error)
        except Exception as error:  # never end silently
            problem = f"Uploading stopped because of an unexpected problem.\n\n{error}"
        finally:
            keep_awake(False)
            self.signals.finished.emit(problem)

    def check_stop(self):
        if self.stop.is_set():
            raise Stopped

    def sign_in(self):
        self.signals.activity.emit("Signing in")
        creds = None
        if TOKEN_FILE.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
                if not creds.valid:
                    creds.refresh(Request())
            except TransportError as error:
                raise CannotContinue("There is no connection to Google. Check your "
                                     "internet connection, then start again.") from error
            except (RefreshError, ValueError):
                creds = None  # sign-in expired, so ask again
        if creds is None:
            creds = self.sign_in_with_browser()
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
        return build("youtube", "v3", credentials=creds)

    def sign_in_with_browser(self):
        self.signals.activity.emit("Sign in to Google in your browser to continue")
        result = {}

        def ask():
            try:
                flow = InstalledAppFlow.from_client_secrets_file(str(SECRET_FILE), SCOPES)
                result["creds"] = flow.run_local_server(
                    port=0, timeout_seconds=SIGN_IN_TIMEOUT, authorization_prompt_message=None,
                    success_message="You are signed in. You can close this page and go "
                                    f"back to {APP_NAME}.")
            except Exception as error:
                result["error"] = error

        # On its own thread, so Stop also works while the browser is open.
        thread = threading.Thread(target=ask, daemon=True)
        thread.start()
        while thread.is_alive():
            thread.join(0.2)
            self.check_stop()
        if "creds" not in result:
            raise CannotContinue("Signing in to Google was not completed. Start again to "
                                 f"retry.\n\nDetails: {result.get('error')}")
        return result["creds"]

    def upload(self, youtube, path):
        """Upload one video and return its YouTube id and its size."""
        try:
            size = path.stat().st_size
            if size == 0:
                raise VideoFailed("The file is empty")
            media = MediaFileUpload(str(path), mimetype="video/mp4",
                                    chunksize=CHUNK_SIZE, resumable=True)
        except OSError as error:
            raise VideoFailed("The file can't be opened") from error
        try:
            return self.send(youtube, path, media), size
        finally:
            media.stream().close()  # an open file can't be deleted

    def send(self, youtube, path, media):
        request = youtube.videos().insert(
            part="snippet,status", media_body=media, notifySubscribers=False,
            body={"snippet": {"title": make_title(path)},
                  "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}})
        retries = 0
        response = None
        while response is None:
            self.check_stop()
            try:
                progress, response = request.next_chunk()
                retries = 0
                if progress:
                    self.signals.state.emit(str(path), UPLOADING,
                                            int(progress.progress() * 100))
            except HttpError as error:
                self.handle_http_error(error)
                retries = self.wait_before_retry(retries)
            except RefreshError as error:
                raise CannotContinue("Your Google sign-in has expired. Start again to "
                                     "sign in.") from error
            except (OSError, httplib2.HttpLib2Error, GoogleAuthError) as error:
                if not path.exists():
                    raise VideoFailed("The file is no longer there") from error
                retries = self.wait_before_retry(retries)
        return response["id"]

    @staticmethod
    def handle_http_error(error):
        """Raise the fitting problem, or return if trying again makes sense."""
        reasons, message = explain(error)
        status = error.resp.status
        if reasons & LIMIT_REASONS or status == 429:
            raise CannotContinue("YouTube's daily upload limit is reached. Start again "
                                 "tomorrow to continue with the remaining videos.") from error
        if "youtubeSignupRequired" in reasons:
            raise CannotContinue("This Google account has no YouTube channel yet. Create one "
                                 "on youtube.com, then start again.") from error
        if status in (401, 403):
            raise CannotContinue(f"YouTube refused the upload.\n\n{message}") from error
        if status < 500:
            raise VideoFailed(message) from error

    def wait_before_retry(self, retries):
        if retries >= MAX_RETRIES:
            raise CannotContinue("The connection to YouTube was lost. Check your internet "
                                 "connection, then start again.")
        self.signals.activity.emit("Connection problem, trying again")
        if self.stop.wait(min(2 ** retries, 60) + random.random()):
            raise Stopped
        return retries + 1
