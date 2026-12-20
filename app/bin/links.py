"""Offer existing public records as targets for new proposals."""


def targets(records: list[dict]) -> list[dict]:
    """Project the service's list records to the fields needed to choose a target."""
    return [
        {"id": record["id"], "title": record["title"], "revision": record["revision"]}
        for record in records
    ]


def _revision(records: list[dict], relation: str) -> int | None:
    revisions = [item.get("revision") for item in records if item.get("id") == relation]
    if len(revisions) == 1:
        revision = revisions[0]
        if type(revision) is int and revision > 0:
            return revision
    return None


def check_link(record: dict, offered: list[dict], current: list[dict]) -> None:
    """Validate a new proposal against its original offer and a fresh list view."""
    if record.get("id") != "":
        raise ValueError("Only new records are automated.")
    relation = record.get("relation")
    if not isinstance(relation, str):
        raise ValueError("Invalid relation.")
    if relation == "":
        return

    offered_revision = _revision(offered, relation)
    if offered_revision is None:
        raise ValueError("Related record was not offered.")
    if _revision(current, relation) != offered_revision:
        raise ValueError("Related record is no longer available at the offered revision.")
