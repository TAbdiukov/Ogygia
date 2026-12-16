"""Host-side locking for disposable receive campaign outputs."""

from contextlib import contextmanager
import os


@contextmanager
def campaign_lock(directory):
    """Release the host lock on process exit, including an abandoned campaign."""
    with (directory / ".campaign-running").open("a+b") as stream:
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
            raise ValueError("Another process owns this campaign output") from error
        yield
