"""Kosi answers its first ask of each kind without loading programs then."""

from kosika import kosi_door


def test_programs_are_loaded_before_the_first_ask():
    kosi_door.load_programs()
    for path in (kosi_door.STUDIO_KOS, kosi_door.THINK_ART_KOS, kosi_door.FRONT / "front_door.kos",
                 kosi_door.FRONT / "front_designs.kos", kosi_door.FRONT / "front_code.kos"):
        if path.is_file():
            assert path in kosi_door._programs, path


def test_warm_starts_loading_in_the_background(monkeypatch):
    started = []

    class Thread:
        def __init__(self, target, name, daemon):
            self.target, self.name = target, name

        def start(self):
            started.append(self.name)

    monkeypatch.setattr(kosi_door.threading, "Thread", Thread)
    monkeypatch.setattr(kosi_door, "_wasm_wanted", lambda: False)
    kosi_door.warm()
    assert "kosi-programs" in started
