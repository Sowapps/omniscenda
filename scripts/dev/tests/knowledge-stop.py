"""The forge stop command reports the publication of this process, even on a retry."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import knowledges as cli
from knowledge_service import Service
from v1_titles import last_sign


class Stop(unittest.TestCase):
    def test_repeat_preserves_the_failure_and_rejects_an_older_process(self):
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder)
            home = place / "instance"
            home.mkdir()
            with patch.multiple(cli, HOME=home, PLACE=place, RESTS=place / "stopped"):
                with patch.dict("os.environ", {"OS_KNOWLEDGE_HOME": str(place / "knowledge"), "OS_KNOWLEDGE_REMOTE": ""}):
                    Service(home).sign(publication="publication unconfirmed, retry pending")
                recorded = place / "service.pid"
                recorded.write_text(str(last_sign(home)["pid"]))
                self.assertEqual(cli.stop(), "OS stopped | publication unconfirmed, retry pending")
                self.assertEqual(cli.stop(), cli.stop_report(recorded.read_text()))
                recorded.write_text("0")
                self.assertEqual(cli.stop(), "OS stopped | publication status unknown")
                self.assertTrue(cli.RESTS.is_file())


if __name__ == "__main__":
    unittest.main()
