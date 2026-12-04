"""Console notices for distinct native views seen on completed frames."""
from unicorn import UcError

from .errors import Trap


class DisplayTransitions:
    def __init__(self, model, identify_view):
        self.model = model
        self.identify_view = identify_view
        self.last_frame = None
        self.last_view = None

    def observe(self, machine, digest):
        if machine is None or digest == self.last_frame:
            return
        try:
            view = self.identify_view(machine)
        except (Trap, UcError):
            return
        if view is None:
            if self.last_view is not None:
                return
            view = 'Startup display'
        if view != self.last_view:
            try:
                print(f"[{self.model}] Display: {self.last_view or 'No frame'} -> {view}", flush=True)
            except OSError:
                pass
            self.last_view = view
        self.last_frame = digest
