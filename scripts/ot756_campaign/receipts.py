"""Host-side locking for disposable receive campaign outputs."""

from contextlib import contextmanager
from errno import EACCES, EAGAIN, EDEADLK
import os


@contextmanager
def campaign_lock(directory):
    """Release the host lock on process exit, including an abandoned campaign."""
    path = directory / ".campaign-running"
    with path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"\0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno not in (EACCES, EAGAIN, EDEADLK):
                raise
            raise ValueError(f"Another process holds the campaign lock at {path}. "
                             "Finish or cancel that invocation before retrying") from error
        yield
