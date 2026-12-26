"""The planned subjects of the catalogue: where each one belongs and whether it is already published."""
import csv
import hashlib
import json
from pathlib import Path
import unicodedata

ROOT = Path(__file__).resolve().parents[2]


def plain(title):
    return " ".join(unicodedata.normalize("NFKC", title).replace("’", "'").casefold().split())


def split(title):
    """« Mercure (planète) » names the subject and what tells it apart."""
    name, _, rest = plain(title).partition(" (")
    return name, rest.removesuffix(")")


def table(root, name):
    with (root / "app/catalogue" / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t", strict=True))


class Programme:
    def __init__(self, root=ROOT):
        self.places = {row["group"]: row["placement"] for row in table(root, "placements.tsv")}
        self.subjects = table(root, "subjects.tsv")
        groups = json.loads((root / "knowledges/index.json").read_bytes()).get("groups", {})
        self.published = {}
        for path in (root / "knowledges").glob("**/article-*/record.json"):
            record = json.loads(path.read_bytes())
            self.published[record["id"]] = (record["title"], groups.get(record["id"], "").split("/")[0])

    def article(self, row):
        """The private identity of a first edition. Its public one comes with the publication."""
        return dict(id="planned-" + hashlib.sha256(row["key"].encode()).hexdigest()[:24], revision=0, title=row["subject_fr"], group=self.places[row["group"]])

    def find(self, title):
        return next((row for row in self.subjects if plain(row["subject_fr"]) == plain(title)), None)

    def twin(self, row):
        """The published title of the same subject, when a qualifier is all that differs inside one domain."""
        name, qualifier = split(row["subject_fr"])
        domain = self.places[row["group"]].split("/")[0]
        for title, place in self.published.values():
            other, told = split(title)
            if name == other and (qualifier == told or (not (qualifier and told) and place == domain)):
                return title
        return None

    def missing(self, group=None):
        """Subjects not published yet, one of each group in turn, so that every domain grows."""
        rows = [row for row in self.subjects if (group is None or row["group"].startswith(group)) and self.twin(row) is None]
        rank = {}
        for row in rows:
            rank[row["key"]] = sum(r["group"] == row["group"] and r["key"] < row["key"] for r in rows)
        return sorted(rows, key=lambda row: (rank[row["key"]], row["key"]))
