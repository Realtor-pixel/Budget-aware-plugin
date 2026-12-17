"""Small files that remember what was already said, per conversation."""
import fcntl
import os
import time
from contextlib import contextmanager
from typing import List


class State:
    def __init__(self, home: str, session_id: str):
        self.folder = os.path.join(home, "state", os.path.basename(session_id) or "unknown")
        os.makedirs(self.folder, exist_ok=True)
        self._queue = os.path.join(self.folder, "receipts.txt")

    def _marker(self, key):
        return os.path.join(self.folder, "said-" + os.path.basename(key))

    def once(self, key: str) -> bool:
        """True for exactly one caller per key."""
        try:
            os.close(os.open(self._marker(key), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except FileExistsError:
            return False

    def retire(self, key: str) -> None:
        """Lets a key be said again. The old marker is kept, with its time, for the recap."""
        past = os.path.join(self.folder, "past-%s-%d" % (os.path.basename(key), time.time_ns()))
        try:
            os.rename(self._marker(key), past)
        except FileNotFoundError:
            pass

    def said(self, prefix: str) -> List[str]:
        """Keys passed to once() and not retired, starting with prefix."""
        start = "said-" + prefix
        return [n[len("said-"):] for n in os.listdir(self.folder) if n.startswith(start)]

    @contextmanager
    def _locked(self):
        with open(os.path.join(self.folder, "lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def queue(self, line: str) -> None:
        with self._locked(), open(self._queue, "a", encoding="utf-8") as f:
            f.write(" ".join(line.split()) + "\n")

    def drain(self) -> List[str]:
        if not os.path.exists(self._queue):
            return []
        with self._locked():
            try:
                with open(self._queue, encoding="utf-8") as f:
                    lines = f.read().splitlines()
                os.remove(self._queue)
            except FileNotFoundError:
                return []
        return lines
