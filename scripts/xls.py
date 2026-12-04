"""Read cell values from legacy Excel (.xls, BIFF8) workbooks with the standard library.

Old SFC releases are BIFF8 workbooks stored in an OLE2 compound file. This module
reads only what the archive reconstruction needs: sheet names and the values of
number, text and cached formula cells. It ignores formatting, merged cells and
formulas themselves.

References: [MS-CFB] Compound File Binary File Format, sections 2.2-2.6, and
[MS-XLS] Excel Binary File Format, sections 2.4 (records) and 2.5 (structures).
"""

import struct

SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
FREE, END_OF_CHAIN = 0xFFFFFFFF, 0xFFFFFFFE


def compound_streams(data):
    """Return {name: bytes} for every stream in an OLE2 compound file."""
    if data[:8] != SIGNATURE:
        raise ValueError("Not an OLE2 compound file")
    sector_size = 1 << struct.unpack_from("<H", data, 0x1E)[0]
    mini_size = 1 << struct.unpack_from("<H", data, 0x20)[0]
    (fat_count, first_dir, _, cutoff, first_minifat, minifat_count,
     first_difat, difat_count) = struct.unpack_from("<IIIIIIII", data, 0x2C)

    def sector(i):
        start = (i + 1) * sector_size
        return data[start:start + sector_size]

    difat = list(struct.unpack_from("<109I", data, 0x4C))
    sid = first_difat
    for _ in range(difat_count):
        block = struct.unpack(f"<{sector_size // 4}I", sector(sid))
        difat.extend(block[:-1])
        sid = block[-1]
    fat = []
    for sid in difat[:fat_count]:
        fat.extend(struct.unpack(f"<{sector_size // 4}I", sector(sid)))

    def chain(start, table):
        seen, sid = [], start
        while sid not in (END_OF_CHAIN, FREE):
            if len(seen) > len(table):
                raise ValueError("Cyclic sector chain")
            seen.append(sid)
            sid = table[sid]
        return seen

    def read(start, size):
        return b"".join(sector(s) for s in chain(start, fat))[:size]

    directory = read(first_dir, len(chain(first_dir, fat)) * sector_size)
    entries = []
    for offset in range(0, len(directory), 128):
        e = directory[offset:offset + 128]
        name_length = struct.unpack_from("<H", e, 0x40)[0]
        kind = e[0x42]
        start, size = struct.unpack_from("<IQ", e, 0x74)
        entries.append((e[:max(name_length - 2, 0)].decode("utf-16-le"), kind, start, size))
    root = next(e for e in entries if e[1] == 5)
    mini_stream = read(root[2], root[3])
    minifat = []
    if minifat_count:
        raw = read(first_minifat, minifat_count * sector_size)
        minifat = list(struct.unpack(f"<{len(raw) // 4}I", raw))
    streams = {}
    for name, kind, start, size in entries:
        if kind != 2:
            continue
        if size < cutoff:
            streams[name] = b"".join(mini_stream[s * mini_size:(s + 1) * mini_size]
                                     for s in chain(start, minifat))[:size]
        else:
            streams[name] = read(start, size)
    return streams


def records(stream, start=0):
    """Yield (offset, type, data) for consecutive BIFF records from `start`."""
    pos = start
    while pos + 4 <= len(stream):
        kind, length = struct.unpack_from("<HH", stream, pos)
        yield pos, kind, stream[pos + 4:pos + 4 + length]
        pos += 4 + length


class _Segments:
    """A byte reader over a record and its CONTINUE records, which knows where each one starts."""

    def __init__(self, parts):
        self.data = b"".join(parts)
        self.bounds, total = set(), 0
        for p in parts[:-1]:
            total += len(p)
            self.bounds.add(total)
        self.pos = 0

    def unpack(self, fmt):
        values = struct.unpack_from(fmt, self.data, self.pos)
        self.pos += struct.calcsize(fmt)
        return values

    def chars(self, count, high):
        """Read `count` characters; a CONTINUE boundary inside them restates the width flag."""
        out = []
        while count:
            next_bound = min((b for b in self.bounds if b > self.pos), default=len(self.data))
            width = 2 if high else 1
            take = min(count, (next_bound - self.pos) // width)
            raw = self.data[self.pos:self.pos + take * width]
            out.append(raw.decode("utf-16-le" if high else "latin-1"))
            self.pos += take * width
            count -= take
            if count:
                high = self.data[self.pos] & 1
                self.pos += 1
        return "".join(out)


def _unicode_string(reader, length_format="<H"):
    """XLUnicodeRichExtendedString, the form used in the shared string table."""
    count, = reader.unpack(length_format)
    flags, = reader.unpack("<B")
    runs = reader.unpack("<H")[0] if flags & 0x08 else 0
    extended = reader.unpack("<I")[0] if flags & 0x04 else 0
    text = reader.chars(count, flags & 1)
    reader.pos += 4 * runs + extended
    return text


def _rk(value):
    if value & 2:
        number = value >> 2
        if number & (1 << 29):
            number -= 1 << 30
    else:
        number = struct.unpack("<d", struct.pack("<Q", (value & 0xFFFFFFFC) << 32))[0]
    return number / 100 if value & 1 else number


def read_xls(data):
    """Return {sheet name: {(row, column): value}} with zero-based rows and columns."""
    streams = compound_streams(data)
    stream = streams.get("Workbook") or streams.get("Book")
    if stream is None:
        raise ValueError("No Workbook stream")
    sheets, strings = [], []
    items = list(records(stream))
    for i, (_, kind, body) in enumerate(items):
        if kind == 0x0085:                                     # BoundSheet8
            offset, = struct.unpack_from("<I", body)
            reader = _Segments([body[6:]])
            sheets.append((offset, _unicode_string(reader, "<B")))
        elif kind == 0x00FC:                                   # SST and its CONTINUE records
            parts, j = [body], i + 1
            while j < len(items) and items[j][1] == 0x003C:
                parts.append(items[j][2])
                j += 1
            reader = _Segments(parts)
            _, unique = reader.unpack("<II")
            strings = [_unicode_string(reader) for _ in range(unique)]
        elif kind == 0x000A:                                   # EOF of the workbook globals
            break
    out = {}
    for offset, name in sheets:
        values, pending = {}, None
        for _, kind, body in records(stream, offset):
            if kind == 0x000A:
                break
            if kind == 0x00FD:                                 # LabelSst
                row, col, _, index = struct.unpack_from("<HHHI", body)
                values[row, col] = strings[index]
            elif kind == 0x0203:                               # Number
                row, col, _, number = struct.unpack_from("<HHHd", body)
                values[row, col] = number
            elif kind == 0x027E:                               # RK
                row, col, _, rk = struct.unpack_from("<HHHI", body)
                values[row, col] = _rk(rk)
            elif kind == 0x00BD:                               # MulRk
                row, first = struct.unpack_from("<HH", body)
                for k in range((len(body) - 6) // 6):
                    values[row, first + k] = _rk(struct.unpack_from("<I", body, 6 + 6 * k)[0])
            elif kind == 0x0204:                               # Label (BIFF8)
                row, col = struct.unpack_from("<HH", body)
                values[row, col] = _unicode_string(_Segments([body[6:]]))
            elif kind == 0x0006:                               # Formula: keep the cached result
                row, col = struct.unpack_from("<HH", body)
                result = body[6:14]
                if result[6:8] != b"\xff\xff":
                    values[row, col] = struct.unpack("<d", result)[0]
                elif result[0] == 0:
                    pending = (row, col)                       # text follows in a String record
                elif result[0] == 1:
                    values[row, col] = bool(result[2])
            elif kind == 0x0207 and pending is not None:       # String after a text formula
                values[pending] = _unicode_string(_Segments([body]))
                pending = None
        out[name] = values
    return out
