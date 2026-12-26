"""
Smart Text Typing Engine Worker for Aniket Universal Typer.
Handles asynchronous, thread-safe typing of large code and text blocks
with conservative default speed (3 CPS), configurable countdown delay,
pause, resume, immediate cancellation, monotonic CPS pacing, error reporting,
and live progress updates.
"""

import time
import threading
import logging
from typing import Callable, Dict, Any, Optional
from input_backend.base import BaseInputBackend
from .protocol import MIN_CPS, MAX_CPS, DEFAULT_CPS, MIN_START_DELAY, MAX_START_DELAY

logger = logging.getLogger("UniversalTyper.TypingWorker")


class TypingWorker:
    def __init__(self, backend: BaseInputBackend):
        self.backend = backend
        self._lock = threading.RLock()
        self._thread: Optional[threading.Thread] = None
        self._job_id = 0
        self._finalized = True

        self._pause_event = threading.Event()
        self._pause_event.set()  # Not paused initially
        self._stop_event = threading.Event()
        self._is_running = False

        self.current_text = ""
        self.total_chars = 0
        self.typed_chars = 0
        self.cps = DEFAULT_CPS  # Conservative default: 3 characters per second
        self.start_delay = 0
        self._countdown_remaining = 0
        self._phase = "idle"  # idle | countdown | typing | paused

        # Callbacks
        self.on_countdown: Optional[Callable[[int, int], None]] = None      # (remaining_sec, total_sec)
        self.on_progress: Optional[Callable[[int, int, int], None]] = None  # (typed, total, percent)
        self.on_complete: Optional[Callable[[int, float], None]] = None     # (total, elapsed_sec)
        self.on_paused: Optional[Callable[[], None]] = None
        self.on_resumed: Optional[Callable[[], None]] = None
        self.on_stopped: Optional[Callable[[], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._is_running

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._is_running and not self._pause_event.is_set()

    def get_status(self) -> Dict[str, Any]:
        """Return a thread-safe snapshot of current typing engine status."""
        with self._lock:
            percent = int((self.typed_chars / max(1, self.total_chars)) * 100) if self.total_chars else 0
            return {
                "is_running": self._is_running,
                "is_paused": self._is_running and not self._pause_event.is_set(),
                "phase": self._phase,
                "typed_chars": self.typed_chars,
                "total_chars": self.total_chars,
                "percent": percent,
                "cps": self.cps,
                "start_delay": self.start_delay,
                "countdown_remaining": self._countdown_remaining,
            }

    def start_typing(
        self,
        text: str,
        cps: int = DEFAULT_CPS,
        start_delay: int = 0,
        on_accepted: Optional[Callable[[int, int, int], None]] = None,
    ) -> bool:
        """
        Begin typing a new text stream with user-configured speed and start delay.

        If provided, `on_accepted(normalized_total_chars, clamped_cps, clamped_delay)`
        is called strictly before the worker thread begins emitting countdown or
        progress callbacks, and only when the job is actually accepted.
        """
        if not isinstance(text, str) or not text:
            logger.warning("Empty or invalid text received for typing.")
            return False

        # Normalize newlines upfront so total_chars matches actual emitted characters
        clean_text = text.replace("\r\n", "\n").replace("\r", "\n")
        clamped_cps = max(MIN_CPS, min(MAX_CPS, cps if cps > 0 else DEFAULT_CPS))
        clamped_delay = max(MIN_START_DELAY, min(MAX_START_DELAY, start_delay))

        with self._lock:
            if self._is_running:
                logger.warning("Typing session already in progress. Stop previous first.")
                return False

            self._job_id += 1
            job_id = self._job_id
            stop_event = threading.Event()
            pause_event = threading.Event()
            pause_event.set()

            self._stop_event = stop_event
            self._pause_event = pause_event
            self._finalized = False
            self._is_running = True

            self.current_text = clean_text
            self.total_chars = len(clean_text)
            self.typed_chars = 0
            self.cps = clamped_cps
            self.start_delay = clamped_delay
            self._countdown_remaining = clamped_delay
            self._phase = "countdown" if clamped_delay > 0 else "typing"

            thread = threading.Thread(
                target=self._run_typing,
                args=(job_id, clean_text, clamped_cps, clamped_delay, stop_event, pause_event),
                name=f"TypingWorker-{job_id}",
                daemon=True,
            )
            self._thread = thread

        # Notify acceptance strictly before the worker emits countdown/progress
        if on_accepted is not None:
            try:
                on_accepted(len(clean_text), clamped_cps, clamped_delay)
            except Exception:
                self._finalize_job(job_id)
                raise

        with self._lock:
            if self._job_id != job_id or stop_event.is_set():
                return True
            thread.start()

        return True

    def pause(self) -> None:
        cb = None
        with self._lock:
            if self._is_running and self._phase == "typing" and self._pause_event.is_set():
                self._pause_event.clear()
                self._phase = "paused"
                logger.info("Typing paused by user at char %d / %d", self.typed_chars, self.total_chars)
                cb = self.on_paused
        if cb:
            cb()

    def resume(self) -> None:
        cb = None
        with self._lock:
            if self._is_running and not self._pause_event.is_set():
                self._pause_event.set()
                self._phase = "typing"
                logger.info("Typing resumed by user at char %d / %d", self.typed_chars, self.total_chars)
                cb = self.on_resumed
        if cb:
            cb()

    def stop(self) -> None:
        thread: Optional[threading.Thread] = None
        job_id = -1
        with self._lock:
            if not self._is_running:
                return
            job_id = self._job_id
            thread = self._thread
            self._stop_event.set()
            self._pause_event.set()  # Unblock immediately if paused

        if thread is not None and thread.is_alive() and threading.current_thread() is not thread:
            thread.join(timeout=2.0)

        emit_stopped = False
        cb = None
        typed = 0
        total = 0
        with self._lock:
            if self._job_id == job_id and not self._finalized:
                self._finalized = True
                self._is_running = False
                self._phase = "idle"
                self._countdown_remaining = 0
                self._thread = None
                typed = self.typed_chars
                total = self.total_chars
                emit_stopped = True
                cb = self.on_stopped

        if emit_stopped:
            logger.info("Typing cancelled immediately at char %d / %d", typed, total)
            if cb:
                cb()

    def _finalize_job(self, job_id: int) -> bool:
        """
        Attempt to mark a job as finalized.
        Returns True only for the first caller (ensuring mutually exclusive
        completion / stopped / error callbacks).
        """
        with self._lock:
            if self._job_id != job_id or self._finalized:
                return False
            self._finalized = True
            self._is_running = False
            self._phase = "idle"
            self._countdown_remaining = 0
            self._thread = None
            return True

    def _run_typing(
        self,
        job_id: int,
        clean_text: str,
        cps: int,
        start_delay: int,
        stop_event: threading.Event,
        pause_event: threading.Event,
    ) -> None:
        total_chars = len(clean_text)
        logger.info(
            "[TRANSPARENT AUTOMATIC TYPING] Starting job #%d: %d characters at %d CPS (start delay: %ds)",
            job_id, total_chars, cps, start_delay,
        )

        try:
            # 1. Configurable Start Delay Countdown (monotonic clock, instant cancel)
            if start_delay > 0:
                for sec in range(start_delay, 0, -1):
                    if stop_event.is_set():
                        return
                    with self._lock:
                        if self._job_id == job_id:
                            self._countdown_remaining = sec
                            self._phase = "countdown"
                    if self.on_countdown:
                        self.on_countdown(sec, start_delay)
                    if stop_event.wait(1.0):
                        return

                if stop_event.is_set():
                    return
                with self._lock:
                    if self._job_id == job_id:
                        self._countdown_remaining = 0
                        self._phase = "typing"
                if self.on_countdown:
                    self.on_countdown(0, start_delay)
            else:
                with self._lock:
                    if self._job_id == job_id:
                        self._phase = "typing"

            # 2. Main Character Typing Loop (monotonic scheduling)
            start_time = time.monotonic()
            delay_per_char = 1.0 / cps
            last_progress_time = 0.0
            typed_chars = 0

            for idx, char in enumerate(clean_text):
                if stop_event.is_set():
                    return

                # Wait cleanly while paused
                while not pause_event.is_set():
                    if stop_event.is_set():
                        return
                    pause_event.wait(0.05)

                if stop_event.is_set():
                    return

                char_start_time = time.monotonic()

                # Dispatch character to OS-level input backend
                success = self.backend.type_char(char)
                if not success:
                    detail = getattr(self.backend, "last_error", None)
                    error_msg = f"Failed to type character {char!r} at index {idx}"
                    if detail:
                        error_msg = f"{error_msg}: {detail}"
                    logger.error(error_msg)
                    with self._lock:
                        is_current = (self._job_id == job_id)
                    if is_current:
                        try:
                            self.backend.release_all()
                        except Exception:
                            pass
                    if self._finalize_job(job_id) and self.on_error:
                        self.on_error(error_msg)
                    return

                typed_chars = idx + 1
                with self._lock:
                    if self._job_id == job_id:
                        self.typed_chars = typed_chars

                # Throttle progress updates to <=10/sec plus final character
                now = time.monotonic()
                if now - last_progress_time >= 0.1 or typed_chars == total_chars:
                    percent = int((typed_chars / max(1, total_chars)) * 100)
                    if self.on_progress:
                        self.on_progress(typed_chars, total_chars, percent)
                    last_progress_time = now

                # Calculate remaining delay using monotonic clock to honor requested CPS
                elapsed_in_char = time.monotonic() - char_start_time
                remaining_delay = delay_per_char - elapsed_in_char

                while remaining_delay > 0.0:
                    if stop_event.is_set() or not pause_event.is_set():
                        break
                    slice_time = min(remaining_delay, 0.05)
                    if stop_event.wait(slice_time):
                        return
                    remaining_delay -= slice_time

            elapsed = time.monotonic() - start_time
            if not stop_event.is_set() and self._finalize_job(job_id):
                logger.info(
                    "[AUTOMATIC TYPING COMPLETED] Transmitted %d characters in %.2f seconds (effective speed: %.1f CPS)",
                    typed_chars, elapsed, (typed_chars / max(0.001, elapsed)),
                )
                if self.on_complete:
                    self.on_complete(typed_chars, elapsed)

        except Exception as e:
            logger.error("Exception during typing execution: %s", e, exc_info=True)
            with self._lock:
                is_current = (self._job_id == job_id)
            if is_current:
                try:
                    self.backend.release_all()
                except Exception:
                    pass
            if self._finalize_job(job_id) and self.on_error:
                self.on_error(str(e))
        finally:
            # Only finalize here if stop() did not request cancellation; when stop()
            # sets stop_event, stop() owns finalization and emitting on_stopped().
            if not stop_event.is_set():
                with self._lock:
                    if self._job_id == job_id and self._is_running:
                        self._finalized = True
                        self._is_running = False
                        self._phase = "idle"
                        self._countdown_remaining = 0
                        self._thread = None
