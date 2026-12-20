"""The live provider is an optional deployment integration."""


def check():
    return {"available": False, "blockers": ["Install an approved provider adapter."]}


def capacity():
    raise RuntimeError("No live provider adapter installed.")


def invoke(*args, **kwargs):
    raise RuntimeError("No live provider adapter installed.")
