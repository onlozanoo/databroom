"""
Optional debug log for Databroom.

Disabled by default: nothing is written unless the environment variable
``DATABROOM_DEBUG`` is set to ``1`` / ``true`` / ``yes`` / ``on``. When enabled,
messages go to a timestamped file in ``DATABROOM_LOG_DIR`` (default: ``logs``
in the current directory), created on the first message.
"""

import os
import threading
from datetime import datetime
from typing import Optional

_TRUE = {"1", "true", "yes", "on"}


def debug_enabled() -> bool:
    """True when DATABROOM_DEBUG asks for the debug log (read on every call)."""
    return os.environ.get("DATABROOM_DEBUG", "").strip().lower() in _TRUE


class DebugLogger:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(DebugLogger, cls).__new__(cls)
        return cls._instance

    def __init__(self):
        if not hasattr(self, 'initialized'):
            self.initialized = True
            self.log_dir = None
            self.log_file = None

    def _open(self) -> None:
        """Create the log directory and file (only once, on the first message)."""
        self.log_dir = os.environ.get("DATABROOM_LOG_DIR") or "logs"
        os.makedirs(self.log_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_file = os.path.join(self.log_dir, f"janitor_debug_{timestamp}.txt")
        with open(self.log_file, 'w', encoding='utf-8') as f:
            f.write("=== Databroom Debug Log ===\n")
            f.write(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"{'=' * 50}\n\n")

    def log(self, message, module="GENERAL", level="DEBUG"):
        """Write a debug message to the log file (no-op unless DATABROOM_DEBUG is set)."""
        if not debug_enabled():
            return
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        formatted_message = f"[{timestamp}] [{level}] [{module}] {message}\n"
        try:
            with self._lock:
                if self.log_file is None:
                    self._open()
                with open(self.log_file, 'a', encoding='utf-8') as f:
                    f.write(formatted_message)
        except Exception as e:
            # Fallback to console if file write fails
            print(f"LOG ERROR: {e}")
            print(formatted_message.strip())

    def get_log_path(self) -> Optional[str]:
        """Return the current log file path (None until something was logged)."""
        return self.log_file


# Global logger instance (creates nothing on import)
_logger = DebugLogger()


def debug_log(message, module="GENERAL", level="DEBUG"):
    """Convenience function for logging debug messages."""
    _logger.log(message, module, level)


def get_current_log_file():
    """Get the path to the current log file (None while the debug log is off or empty)."""
    return _logger.get_log_path()
