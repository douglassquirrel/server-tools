"""server-copy's progress: a count of the files and bytes in the tar stream as it passes, said once a second.

Moved from servercopy.py unchanged (10 December 2026), to keep each module short.
"""
import sys


class TarCount:
    """Counts regular files and their bytes in a tar stream fed in chunks."""

    def __init__(self):
        self.files = 0
        self.bytes = 0
        self._partial_header = b""
        self._state = "header" # header, data, padding
        self._entry_type = None
        self._data_remaining = 0
        self._padding_remaining = 0
        self._pending_size = None
        self._pax_data = []
        self._is_pax = False

    def feed(self, chunk):
        """Feed a chunk of the tar stream."""
        data = self._partial_header + chunk
        self._partial_header = b""
        pos = 0
        n = len(data)

        while pos < n:
            if self._state == "header":
                if n - pos < 512:
                    self._partial_header = data[pos:]
                    return
                block = data[pos:pos+512]
                pos += 512
                self._process_header(block)

            elif self._state == "data":
                take = min(n - pos, self._data_remaining)
                chunk_data = data[pos:pos+take]
                pos += take
                self._consume_data(chunk_data)

            elif self._state == "padding":
                take = min(n - pos, self._padding_remaining)
                pos += take
                self._padding_remaining -= take
                if self._padding_remaining <= 0:
                    self._finish_entry()

    def _process_header(self, block):
        if block == b"\0" * 512:
            return

        size_val = self._parse_size(block[124:136])
        type_flag = block[156:157]

        self._entry_type = type_flag
        self._data_remaining = size_val
        self._padding_remaining = (512 - (size_val % 512)) % 512

        if type_flag == b'x':
            self._is_pax = True
            self._pax_data = []
            self._state = "data"
        elif type_flag == b'g':
            self._is_pax = False   # a global header: its records are not read
            self._state = "data"
        elif type_flag in (b'L', b'K'):
            self._is_pax = False
            self._state = "data"
        elif type_flag in (b'0', b'\0', b'7'):
            self._is_pax = False
            if self._pending_size is not None:
                self._data_remaining = self._pending_size
                self._padding_remaining = (512 - (self._data_remaining % 512)) % 512
                self._pending_size = None

            if self._data_remaining == 0:
                self.files += 1
                self._state = "header"
            else:
                self._state = "data"
        else:
            self._is_pax = False
            self._pending_size = None
            self._state = "data"

    def _consume_data(self, chunk_data):
        count = len(chunk_data)
        self._data_remaining -= count

        if self._entry_type in (b'0', b'\0', b'7'):
            self.bytes += count
            if self._data_remaining <= 0:
                self.files += 1
                self._state = "padding"
                return
        elif self._is_pax:
            self._pax_data.append(chunk_data)
            if self._data_remaining <= 0:
                self._parse_pax_records(b"".join(self._pax_data))
                self._state = "padding"
                return
        else:
            if self._data_remaining <= 0:
                self._state = "padding"
                return

    def _finish_entry(self):
        self._state = "header"

    def _parse_size(self, field):
        if field[0] & 0x80:
            return int.from_bytes(field[1:], byteorder='big')
        val_str = field.strip(b'\0').strip().decode('ascii', errors='ignore')
        if not val_str:
            return 0
        try:
            return int(val_str, 8)
        except ValueError:
            return 0

    def _parse_pax_records(self, data):
        """Take the size= of a pax header's records, `LENGTH key=value\\n`, LENGTH counting bytes."""
        while data:
            length_text, space, _ = data.partition(b" ")
            if not space or not length_text.isdigit() or not 0 < int(length_text) <= len(data):
                return   # not a record: stop, rather than guess
            record, data = data[:int(length_text)], data[int(length_text):]
            key, _, value = record[len(length_text) + 1:].partition(b"=")
            if key == b"size" and value.rstrip(b"\n").isdigit():
                self._pending_size = int(value.rstrip(b"\n"))


class ProgressTracker:
    """Tracks progress and prints lines based on clock."""
    def __init__(self, clock):
        self.clock = clock
        self.count = TarCount()
        self.last_time = clock()

    def feed(self, chunk):
        self.count.feed(chunk)

    def check(self):
        now = self.clock()
        if now - self.last_time >= 1.0:
            msg = f"server-copy: {self.count.files} {'file' if self.count.files == 1 else 'files'}, {self.count.bytes} bytes so far"
            print(msg, file=sys.stderr, flush=True)
            self.last_time = now
