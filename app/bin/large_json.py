"""Read a large JSON object without holding it: the members of its arrays stay in the file and are opened one at a time."""
# A text that is itself a document, such as a package sent as a string, is first written out on the disk.
from array import array
import json
import mmap
import os
import re
import tempfile

STRING = re.compile(rb'"(?:[^"\\\x00-\x1f]++|\\.)*+"')
TOKEN = re.compile(rb'"(?:[^"\\]++|\\.)*+"|[][{}]', re.S)
PIECES = re.compile(rb'(?:[^"\\\x00-\x1f]{1,256}+|\\u[dD][89abAB][0-9a-fA-F]{2}\\u[dD][c-fC-F][0-9a-fA-F]{2}|\\u[0-9a-fA-F]{4}|\\[^u]){1,1024}+')
SPACE = re.compile(rb"[ \t\r\n]*+")
PLAIN = re.compile(rb"[-+.0-9A-Za-z]++")
STEP = 8 << 20  # Bytes read before the system may take their memory back.


def pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate JSON member")
        result[key] = value
    return result


def refused(_):
    raise ValueError("invalid JSON number")


def opened(raw):
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=refused)


class Members:
    """The members of one array of the file. Each one is read again at each use."""

    def __init__(self, source):
        self.source, self.places = source, array("Q")

    def add(self, start, end):
        self.places.extend((start, end))

    def __len__(self):
        return len(self.places) // 2

    def __iter__(self):
        for n in range(0, len(self.places), 2):
            start, end = self.places[n:n + 2]
            yield opened(os.pread(self.source.fileno(), end - start, start))

    def __getitem__(self, n):
        start, end = self.places[2 * n:2 * n + 2]
        return opened(os.pread(self.source.fileno(), end - start, start))


class Reader:
    def __init__(self, source):
        self.source, self.map, self.freed = source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ), 0

    def spaced(self, at):
        return SPACE.match(self.map, at).end()

    def sign(self, at, expected):
        """The place after one of these signs, and which one it is."""
        at = self.spaced(at)
        found = self.map[at:at + 1]
        if not found or found not in expected:
            raise ValueError("invalid JSON document")
        return self.spaced(at + 1), found

    def end(self, at):
        """Where a value ends. Its own content is proved when it is opened."""
        if self.map[at:at + 1] in (b"{", b"["):
            depth = 0
            for token in TOKEN.finditer(self.map, at):
                first = self.map[token.start()]
                if first in b"[{":
                    depth += 1
                elif first in b"]}":
                    depth -= 1
                    if not depth:
                        self.free(token.end())
                        return token.end()
            raise ValueError("unfinished JSON document")
        found = (STRING if self.map[at:at + 1] == b'"' else PLAIN).match(self.map, at)
        if not found:
            raise ValueError("invalid JSON document")
        return found.end()

    def free(self, at):
        """What was read is on the disk. The mapping never grows with the file."""
        done = at // mmap.PAGESIZE * mmap.PAGESIZE
        if done - self.freed >= STEP:
            self.map.madvise(mmap.MADV_DONTNEED, self.freed, done - self.freed)
            self.freed = done

    def members(self, at):
        """The places of the values of an array, then the place after it."""
        found = Members(self.source)
        at, _ = self.sign(at, (b"[",))
        if self.map[at:at + 1] == b"]":
            return found, at + 1
        while True:
            end = self.end(at)
            found.add(at, end)
            at, sign = self.sign(end, (b",", b"]"))
            if sign == b"]":
                return found, at

    def objects(self, at, arrays, most):
        """A short list of objects whose own arrays stay in the file."""
        found = []
        at, _ = self.sign(at, (b"[",))
        if self.map[at:at + 1] == b"]":
            return found, at + 1
        while len(found) < most:
            value, at = self.object(at, (), arrays)
            found.append(value)
            at, sign = self.sign(at, (b",", b"]"))
            if sign == b"]":
                return found, at
        raise ValueError("too many members")

    def written(self, at):
        """The text that begins at this quote, on the disk, then the place after it. It is read by pieces that cut no escape and no character."""
        file, place = tempfile.TemporaryFile(), at + 1
        while self.map[place:place + 1] != b'"':
            found = PIECES.match(self.map, place)
            if not found:
                raise ValueError("invalid JSON document")
            end = found.end()
            while 0x80 <= self.map[end] < 0xC0:
                end -= 1
            file.write(json.loads(b'"' + self.map[place:end] + b'"').encode())
            self.free(end)
            place = end
        file.flush()
        return file, place + 1

    def object(self, at, inner, arrays, texts=()):
        """The fields of an object. Those named in `inner` are objects, or a short list of them, read the same way. Those in `arrays` stay in the file."""
        result = {}
        at, _ = self.sign(at, (b"{",))
        if self.map[at:at + 1] == b"}":
            return result, at + 1
        while True:
            end = STRING.match(self.map, at)
            if not end:
                raise ValueError("invalid JSON document")
            name = json.loads(end[0])
            if name in result:
                raise ValueError("duplicate JSON member")
            at, _ = self.sign(end.end(), (b":",))
            first = self.map[at:at + 1]
            if name in inner and first == b"{":
                result[name], at = self.object(at, inner, arrays)
            elif name in inner and first == b"[":
                result[name], at = self.objects(at, arrays, 16)
            elif name in texts and first == b'"':
                file, end = self.written(at)
                if not file.tell():
                    raise ValueError("invalid JSON document")
                result[name] = Reader(file).document(inner, arrays)  # Its members keep the file open as long as they serve.
                at = end
            elif name in arrays and first == b"[":
                result[name], at = self.members(at)
            else:
                end = self.end(at)
                result[name], at = opened(self.map[at:end]), end
            at, sign = self.sign(at, (b",", b"}"))
            if sign == b"}":
                return result, at

    def document(self, inner=(), arrays=(), texts=()):
        result, at = self.object(self.spaced(0), inner, arrays, texts)
        if self.spaced(at) != len(self.map):
            raise ValueError("invalid JSON document")
        return result

    def close(self):
        self.map.close()
