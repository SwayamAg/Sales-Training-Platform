"""Login throttling (SEC-09): attempts per client IP, and failed attempts per email.

Sliding windows kept in memory, which is right for a single auth process; move them to Redis
when the service runs as several processes."""
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional


class LoginLimiter:
    """Counts login attempts in memory: all attempts per IP and failures per email, over sliding windows."""
    def __init__(self, ip_attempts: int, ip_window: int, email_failures: int, email_window: int):
        """Set the limits and their windows (in seconds)."""
        self.ip_attempts, self.ip_window = ip_attempts, ip_window
        self.email_failures, self.email_window = email_failures, email_window
        self._ips: Dict[str, Deque[float]] = defaultdict(deque)
        self._emails: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    @staticmethod
    def _trim(hits: Deque[float], window: int, now: float) -> None:
        """Drop hits older than the window."""
        while hits and hits[0] <= now - window:
            hits.popleft()

    def retry_after(self, ip: str, email: str) -> Optional[int]:
        """Seconds to wait if this attempt must be refused; records the attempt against the IP otherwise."""
        now = time.monotonic()
        with self._lock:
            ip_hits, email_hits = self._ips[ip], self._emails[email]
            self._trim(ip_hits, self.ip_window, now)
            self._trim(email_hits, self.email_window, now)
            if len(email_hits) >= self.email_failures:
                return int(email_hits[0] + self.email_window - now) + 1
            if len(ip_hits) >= self.ip_attempts:
                return int(ip_hits[0] + self.ip_window - now) + 1
            ip_hits.append(now)
            return None

    def failed(self, email: str) -> None:
        """Record a failed login for an email."""
        with self._lock:
            self._emails[email].append(time.monotonic())

    def succeeded(self, email: str) -> None:
        """Clear an email's failures after a successful login."""
        with self._lock:
            self._emails.pop(email, None)

    def reset(self) -> None:
        """Forget every attempt (used by tests)."""
        with self._lock:
            self._ips.clear()
            self._emails.clear()
