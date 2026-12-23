"""Offline role boundary regressions. Run with python3 -IB on Linux.

Requires Python 3.11+, procfs and a writable /tmp supporting POSIX file
permissions and links. Uses disposable mailbox files and in-memory credential
metadata. Both process launches are intercepted. Runtime namespace enforcement,
provider controls, loopback access and Docker delivery need separate evidence.
"""

import builtins
from contextlib import chdir, redirect_stderr, redirect_stdout
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO, StringIO, TextIOWrapper
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch


BIN = Path(__file__).resolve().parents[3] / "app" / "bin"
JOB = "12345678-1234-1234-1234-123456789abc"


def load_source(name):
    source = spec_from_file_location(name, BIN / (name + ".py"))
    module = module_from_spec(source)
    source.loader.exec_module(module)
    return module


if not sys.platform.startswith("linux") or not hasattr(os, "O_PATH"):
    sys.exit("Prerequisite unavailable: Linux with O_PATH.")
if not all(Path(path).exists() for path in ("/proc/self/fd", "/proc/self/mountinfo")):
    sys.exit("Prerequisite unavailable: Linux procfs.")

role = load_source("role")
exchange = load_source("exchange")
isolated = load_source("isolated")


class MailboxTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(dir="/tmp")))
        self.mailbox = self.root / "mailbox"
        self.mailbox.mkdir(mode=0o700)
        self.inbox, self.outbox = exchange.folders(self.mailbox)
        self.enterContext(chdir(self.mailbox))
        self.enterContext(patch.object(role, "MAILBOX", self.mailbox))
        self.enterContext(patch.dict(sys.modules, {"exchange": exchange}))

    def invoke_exchange(self, *args, nested_mount=False):
        def open_file(path, *args, **kwargs):
            if path == "/proc/self/mountinfo":
                entries = b"10 9 0:1 / /mailbox rw - tmpfs tmpfs rw\n"
                if nested_mount:
                    entries += b"11 10 0:2 / /mailbox/inbox rw - tmpfs tmpfs rw\n"
                return BytesIO(entries)
            return builtins.open(path, *args, **kwargs)

        stdout, stderr = StringIO(), StringIO()
        with (
            patch.object(role, "open", open_file, create=True),
            patch.object(exchange, "read", exchange.read),
            patch.object(sys, "path", sys.path.copy()),
            patch.object(sys, "argv", ["role.py", *args]),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            status = 0
            try:
                role.run_exchange()
            except SystemExit as error:
                status = error.code
        return status, stdout.getvalue(), stderr.getvalue()

    def assert_exchange_result(self, expected, *args):
        status, stdout, stderr = self.invoke_exchange(*args)
        self.assertEqual((status, stderr), (0, ""))
        self.assertEqual(json.loads(stdout), expected)

    def test_receive_reply_retry_and_conflict(self):
        receive = ("receive", "--wait", "0")
        self.assert_exchange_result({"status": "idle"}, *receive)
        request = {"job": JOB, "role": "reviewer", "mission": "Synthetic review"}
        exchange.publish(self.inbox / (JOB + ".json"), request)
        self.assert_exchange_result(request, *receive)

        response = {"job": JOB, "status": "accepted"}
        answer = self.mailbox / "answer.json"
        answer.write_bytes(exchange.encode(response))
        receipt = {"job": JOB, "status": "delivered"}
        for _ in range(2):
            self.assert_exchange_result(receipt, "reply", answer.name)

        output = self.outbox / (JOB + ".json")
        self.assertEqual(role.read_document(output), response)
        answer.write_bytes(exchange.encode({"job": JOB, "status": "declined"}))
        status, stdout, stderr = self.invoke_exchange("reply", answer.name)
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("Mailbox exchange refused (ValueError).", stderr)
        self.assertEqual(role.read_document(output), response)
        self.assert_exchange_result({"status": "idle"}, *receive)

    def test_retired_request_is_neither_received_nor_answered(self):
        exchange.publish(self.inbox / (JOB + ".json"), {"job": JOB})
        (self.inbox / (".retired-" + JOB)).touch()
        (self.mailbox / "answer.json").write_bytes(exchange.encode({"job": JOB}))
        self.assert_exchange_result({"status": "idle"}, "receive", "--wait", "0")
        status, stdout, stderr = self.invoke_exchange("reply", "answer.json")
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("Mailbox exchange refused (ValueError).", stderr)
        self.assertEqual(list(self.outbox.glob("*.json")), [])

    def test_nested_mount_refuses_before_exchange(self):
        status, stdout, stderr = self.invoke_exchange("receive", "--wait", "0", nested_mount=True)
        self.assertEqual((status, stdout), (1, ""))
        self.assertIn("must have no nested mounts", stderr)
        self.assertEqual(list(self.outbox.iterdir()), [])

    def test_paths_and_non_regular_or_shared_files_are_refused(self):
        external = self.root / "outside.json"
        external.write_text('{"fixture": true}', encoding="utf-8")
        (self.mailbox / "symbolic.json").symlink_to(external)
        (self.mailbox / "hard.json").hardlink_to(external)
        os.mkfifo(self.mailbox / "pipe.json", 0o600)
        for path in (external, Path("../outside.json"), Path("symbolic.json"),
                     Path("hard.json"), Path("pipe.json"), Path("answer.txt")):
            with self.subTest(path=path), self.assertRaises(ValueError):
                role.read_document(path)

        self.inbox.rmdir()
        self.inbox.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(OSError):
            role.read_document(Path("inbox/outside.json"))

    def test_bounded_unambiguous_json_in_private_directories(self):
        answer = self.inbox / "answer.json"
        for body in (b'{"field": 1, "field": 2}', b'{"missing":', b" " * (exchange.MAX_DOCUMENT + 1)):
            with self.subTest(size=len(body), prefix=body[:20]):
                answer.write_bytes(body)
                with self.assertRaises(ValueError):
                    role.read_document(answer)

        answer.write_bytes(b"{}")
        self.assertEqual(role.read_document(answer), {})
        self.inbox.chmod(0o750)
        with self.assertRaisesRegex(ValueError, "owner-only mailbox directory"):
            role.read_document(answer)

    def test_reader_allows_publication_link_to_be_released(self):
        document = self.inbox / "answer.json"
        pending = self.inbox / "pending"
        pending.write_bytes(b"{}")
        document.hardlink_to(pending)
        fake_time = SimpleNamespace(monotonic=Mock(side_effect=[0, 0]), sleep=lambda _: pending.unlink())
        with patch.object(role, "time", fake_time):
            self.assertEqual(role.read_document(document), {})
        self.assertEqual(document.stat().st_nlink, 1)


class MailboxLauncherTest(unittest.TestCase):
    def setUp(self):
        self.mailbox = Path(self.enterContext(TemporaryDirectory(dir="/tmp")))
        self.enterContext(chdir(self.mailbox))
        self.enterContext(patch.object(role.os, "uname", return_value=SimpleNamespace(machine="x86_64")))
        self.launch = self.enterContext(patch.object(role.subprocess, "run"))
        self.stdout = self.enterContext(TextIOWrapper(BytesIO(), encoding="utf-8", write_through=True))
        self.stderr = self.enterContext(TextIOWrapper(BytesIO(), encoding="utf-8", write_through=True))
        self.enterContext(redirect_stdout(self.stdout))
        self.enterContext(redirect_stderr(self.stderr))

    def invoke(self, *args):
        with patch.object(sys, "argv", ["role.py", *args]):
            return role.main()

    def test_pins_mailbox_and_relays_child_result(self):
        def child(command, *, env, pass_fds, stdin, capture_output, check):
            (fd,) = pass_fds
            self.assertTrue(os.path.samestat(os.fstat(fd), self.mailbox.stat()))
            self.assertEqual((env, stdin, capture_output, check), ({}, subprocess.DEVNULL, True, False))
            self.assertEqual(command[0], "/usr/bin/bwrap")
            for flag in ("--unshare-all", "--unshare-user", "--disable-userns", "--clearenv",
                         "--die-with-parent", "--new-session"):
                self.assertIn(flag, command)
            self.assertNotIn("--share-net", command)
            for option, values in (
                ("--bind-fd", [str(fd), "/mailbox"]),
                ("--cap-drop", ["ALL"]),
                ("--proc", ["/proc"]),
                ("--remount-ro", ["/"]),
                ("--chdir", ["/mailbox"]),
            ):
                index = command.index(option) + 1
                self.assertEqual(command[index:index + len(values)], values)
            mounts = [command[index + 1:index + 3] for index, option in enumerate(command)
                      if option == "--ro-bind"]
            version = f"{sys.version_info.major}.{sys.version_info.minor}"
            runtime_paths = (
                "/lib/x86_64-linux-gnu", "/lib64/ld-linux-x86-64.so.2",
                f"/usr/bin/python{version}", f"/usr/lib/python{version}",
            )
            self.assertCountEqual(mounts, [
                *([path, path] for path in runtime_paths),
                [str(BIN / "role.py"), "/client/role.py"],
                [str(BIN / "exchange.py"), "/client/exchange.py"],
            ])
            self.assertNotIn("--bind", command)
            self.assertEqual(command[-8:], [f"/usr/bin/python{version}", "-I", "-S", "-B",
                                           "-c", role.LOAD_CLIENT, "reply", "answer.json"])
            return subprocess.CompletedProcess(command, -15, b"child stdout\n", b"child stderr\n")

        self.launch.side_effect = child
        self.assertEqual(self.invoke("reply", "answer.json"), 143)
        self.launch.assert_called_once()
        self.assertEqual(self.stdout.buffer.getvalue(), b"child stdout\n")
        self.assertEqual(self.stderr.buffer.getvalue(), b"child stderr\n")

    def test_invalid_operation_arguments_and_public_mailbox_stop_before_launch(self):
        for args in (("receive", "--wait", "-1"), ("receive", "--wait", "601"),
                     ("reply", "inbox/answer.json"), ("reply", "answer.txt")):
            with self.subTest(args=args):
                with self.assertRaises(SystemExit) as error:
                    self.invoke(*args)
                self.assertEqual(error.exception.code, 2)

        self.mailbox.chmod(0o750)
        self.assertEqual(self.invoke("receive", "--wait", "0"), 1)
        self.assertIn(b"owner-only mailbox directory", self.stderr.buffer.getvalue())
        self.launch.assert_not_called()

    def test_missing_bubblewrap_reports_start_error(self):
        self.launch.side_effect = FileNotFoundError("synthetic: Bubblewrap unavailable")
        self.assertEqual(self.invoke("receive", "--wait", "0"), 1)
        self.launch.assert_called_once()
        self.assertEqual(self.stdout.buffer.getvalue(), b"")
        self.assertIn(b"Cannot start isolated role exchange", self.stderr.buffer.getvalue())


class DelegatedLauncherTest(unittest.TestCase):
    def setUp(self):
        self.home = Path("/synthetic/role-boundaries")
        self.credentials = {}
        for name in ("author", "reviewer", "validator"):
            path = self.home / "keys" / (name + ".key")
            metadata = MagicMock(spec=Path)
            metadata.__str__.return_value = str(path)
            metadata.is_file.return_value = True
            metadata.is_symlink.return_value = False
            metadata.stat.return_value.st_mode = stat.S_IFREG | 0o600
            self.credentials[path.name] = metadata
        private_home = MagicMock(spec=Path)
        private_home.__truediv__.return_value.__truediv__.side_effect = self.credentials.__getitem__
        paths = {
            str(self.home): private_home,
            isolated.__file__: BIN / "isolated.py",
            "/usr/bin/php": Mock(resolve=Mock(return_value=Path("/usr/bin/php-fixture"))),
        }
        self.paths = self.enterContext(patch.object(isolated, "Path", side_effect=paths.__getitem__))
        self.enterContext(patch.object(isolated, "os", SimpleNamespace(
            environ={"OS_PRIVATE_HOME": str(self.home)},
        )))
        self.launch = self.enterContext(patch.object(isolated.subprocess, "run", return_value=Mock(returncode=7)))

    def invoke(self, *args):
        with patch.object(sys, "argv", ["isolated.py", *args]):
            return isolated.main()

    def test_each_delegation_mounts_only_its_own_identity(self):
        client = ["php", "/acquire.php", "/role.key", "synthetic argument"]
        for name in ("author", "reviewer", "validator"):
            with self.subTest(role=name):
                self.launch.reset_mock()
                self.assertEqual(self.invoke(name, *client), 7)
                self.launch.assert_called_once()
                (command,) = self.launch.call_args.args
                self.assertEqual(self.launch.call_args.kwargs, {"close_fds": True})
                self.assertEqual(command[0], "bwrap")
                self.assertEqual(command[-5:], ["--", *client])
                for flag in ("--clearenv", "--unshare-all", "--share-net", "--die-with-parent", "--new-session"):
                    self.assertIn(flag, command)
                self.assertNotIn("--bind", command)
                self.assertNotIn("/mailbox", command)
                self.assertCountEqual(
                    [command[index + 1:index + 3] for index, arg in enumerate(command) if arg == "--ro-bind"],
                    [["/usr", "/usr"], ["/etc/php", "/etc/php"],
                     [str(BIN / "acquire.php"), "/acquire.php"],
                     [str(self.home / "keys" / (name + ".key")), "/role.key"]],
                )
                self.assertCountEqual(
                    [command[index + 1:index + 3] for index, arg in enumerate(command) if arg == "--setenv"],
                    [["PATH", "/usr/bin:/bin"], ["LANG", "C.UTF-8"]],
                )

    def test_unknown_roles_and_missing_command_stop_before_path_lookup(self):
        for args in (("founder", "php"), ("worker", "php"), ("author",)):
            with self.subTest(args=args), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as error:
                    self.invoke(*args)
                self.assertEqual(error.exception.code, 2)
        self.paths.assert_not_called()
        self.launch.assert_not_called()

    def test_invalid_credential_metadata_stops_before_launch(self):
        credential = self.credentials["author.key"]
        for regular, symlink, mode in ((False, False, 0o600), (True, True, 0o600),
                                       (True, False, 0o640), (True, False, 0o604)):
            with self.subTest(regular=regular, symlink=symlink, mode=oct(mode)):
                credential.is_file.return_value = regular
                credential.is_symlink.return_value = symlink
                credential.stat.return_value.st_mode = stat.S_IFREG | mode
                with redirect_stderr(StringIO()) as stderr, self.assertRaises(SystemExit) as error:
                    self.invoke("author", "php")
                self.assertEqual(error.exception.code, 2)
                self.assertIn("Expected a private role key.", stderr.getvalue())
        self.launch.assert_not_called()

    def test_missing_bubblewrap_propagates_delegated_start_error(self):
        error = FileNotFoundError("synthetic: Bubblewrap unavailable")
        self.launch.side_effect = error
        with self.assertRaises(FileNotFoundError) as raised:
            self.invoke("reviewer", "php")
        self.assertIs(raised.exception, error)
        self.launch.assert_called_once()


if __name__ == "__main__":
    with patch.object(subprocess, "Popen", side_effect=AssertionError("Unexpected process launch")):
        unittest.main(verbosity=2)
