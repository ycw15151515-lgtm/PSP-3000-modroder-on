#!/usr/bin/env python3
import argparse
import os
import shutil
import struct
import subprocess
import sys
import tempfile

ENC_A = b"4RaS9D7KaEbxcp2o5r6t"
ENC_B = b"3tRaUxLmEaSn"


def _crypt(data, size, encrypt=False):
    key_no = (size & 0x1FC) >> 2
    pos_b = (key_no % 9) + 1
    pos_a = (key_no % pos_b) + 1
    swap = False
    out = bytearray(len(data))

    for i, b in enumerate(data):
        ka = ENC_A[pos_a]
        kb = ENC_B[pos_b] ^ key_no
        pos_a += 1
        pos_b += 1
        if encrypt:
            b ^= ka
            if swap:
                b = ((b & 0xF) << 4) | (b >> 4)
            b ^= kb
        else:
            b ^= kb
            if swap:
                b = ((b & 0xF) << 4) | (b >> 4)
            b ^= ka
        out[i] = b & 0xFF

        if pos_a <= 19 or pos_b <= 11:
            if pos_a > 19:
                pos_a = 1
                swap = not swap
            if pos_b > 11:
                pos_b = 1
                swap = not swap
        else:
            key_no = (key_no + 1) & 0x7F
            if swap:
                swap = False
                pos_a = (key_no % 12) + 6
                pos_b = (key_no % 5) + 4
            else:
                swap = True
                pos_a = (key_no % 15) + 3
                pos_b = (key_no % 7) + 1
    return bytes(out)


class Entry:
    __slots__ = ("path", "name", "data")

    def __init__(self, path, name, data):
        self.path = path
        self.name = name
        self.data = data

    @property
    def full(self):
        return self.path + self.name

    def __repr__(self):
        return "<Entry %s (%d bytes)>" % (self.full, len(self.data))


class Archive:
    def __init__(self, entries=None, dirs=None):
        self.entries = entries or []
        self.dirs = dirs or []

    @classmethod
    def load(cls, path):
        with open(path, "rb") as f:
            raw = f.read()

        header_size, dir_count = struct.unpack_from("<IH", raw, 0)
        p = 6
        dirs = []
        for _ in range(dir_count):
            n = raw[p]
            p += 1
            name = bytes(c ^ ((0xFF - n) & 0xFF) for c in raw[p:p + n]).decode("ascii")
            p += n
            offset, = struct.unpack_from("<I", raw, p)
            p += 4
            dirs.append((name, offset))

        if p != header_size:
            raise ValueError("header ends at %d but headerSize says %d" % (p, header_size))

        entries = []
        for i, (name, offset) in enumerate(dirs):
            start = header_size + offset
            end = header_size + dirs[i + 1][1] if i + 1 < len(dirs) else len(raw)
            q = start
            while q < end:
                n = raw[q]
                q += 1
                fname = bytes(c ^ 0xFF for c in raw[q:q + n]).decode("ascii")
                q += n
                size, = struct.unpack_from("<I", raw, q)
                q += 4
                entries.append(Entry(name, fname, _crypt(raw[q:q + size], size)))
                q += size
            if q != end:
                raise ValueError("directory %s overruns its block" % name)

        return cls(entries, [d[0] for d in dirs])

    def save(self, path):
        by_dir = {d: [] for d in self.dirs}
        for e in self.entries:
            by_dir.setdefault(e.path, []).append(e)
        order = self.dirs + [d for d in by_dir if d not in self.dirs]

        header_size = 6 + sum(1 + len(d) + 4 for d in order)

        body = bytearray()
        header = bytearray(struct.pack("<IH", header_size, len(order)))
        for d in order:
            offset = len(body)
            n = len(d)
            header.append(n)
            header += bytes(ord(c) ^ ((0xFF - n) & 0xFF) for c in d)
            header += struct.pack("<I", offset)
            for e in by_dir[d]:
                body.append(len(e.name))
                body += bytes(ord(c) ^ 0xFF for c in e.name)
                body += struct.pack("<I", len(e.data))
                body += _crypt(e.data, len(e.data), encrypt=True)

        assert len(header) == header_size
        with open(path, "wb") as f:
            f.write(header)
            f.write(body)

    def find(self, full_path):
        for e in self.entries:
            if e.full.lower() == full_path.lower():
                return e
        return None


MUSIC_DIR = "data/music"


def human(n):
    return "%.1f MB" % (n / 1048576.0)


def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if not exe:
        sys.exit("ffmpeg not found on PATH. Install it and try again.")
    return exe


def is_music(entry):
    return entry.path.lower().startswith(MUSIC_DIR) and entry.name.lower().endswith(".ogg")


def reencode(ffmpeg, data, rate, channels, quality):
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "in.ogg")
        dst = os.path.join(tmp, "out.ogg")
        with open(src, "wb") as f:
            f.write(data)

        cmd = [ffmpeg, "-v", "error", "-y", "-i", src,
               "-c:a", "libvorbis", "-q:a", str(quality),
               "-ar", str(rate), "-ac", str(channels),
               "-map_metadata", "-1", dst]
        proc = subprocess.run(cmd, capture_output=True)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.decode("utf8", "replace").strip())
        with open(dst, "rb") as f:
            return f.read()


def cmd_list(args):
    arc = Archive.load(args.archive)
    music = [e for e in arc.entries if is_music(e)]
    for e in music:
        print("%-40s %10d" % (e.full, len(e.data)))
    print("\n%d files total, %d music tracks, %s of music"
          % (len(arc.entries), len(music), human(sum(len(e.data) for e in music))))


def cmd_extract(args):
    arc = Archive.load(args.archive)
    for e in arc.entries:
        if args.music_only and not is_music(e):
            continue
        out = os.path.join(args.outdir, e.path, e.name)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(e.data)
    print("Extracted to %s" % args.outdir)


def cmd_replace(args):
    arc = Archive.load(args.archive)
    for pair in args.file:
        target, _, source = pair.partition("=")
        entry = arc.find(target)
        if entry is None:
            sys.exit("No such file in archive: %s" % target)
        with open(source, "rb") as f:
            entry.data = f.read()
        print("Replaced %s with %s (%d bytes)" % (target, source, len(entry.data)))
    arc.save(args.output)
    print("Wrote %s" % args.output)


def cmd_patch(args):
    ffmpeg = find_ffmpeg()
    arc = Archive.load(args.archive)

    if args.drop_region:
        drop = "data/music/%s/" % args.drop_region.lower()
        before = len(arc.entries)
        arc.entries = [e for e in arc.entries if e.path.lower() != drop]
        arc.dirs = [d for d in arc.dirs if d.lower() != drop]
        print("Dropped %d tracks from %s" % (before - len(arc.entries), args.drop_region))

    music = [e for e in arc.entries if is_music(e)]
    if not music:
        sys.exit("No music found under Data/Music/ - is this an RSDKv3 archive?")

    channels = 1 if args.mono else 2
    old_total = new_total = 0
    failures = []

    for i, e in enumerate(music, 1):
        old = len(e.data)
        try:
            new = reencode(ffmpeg, e.data, args.rate, channels, args.quality)
        except RuntimeError as err:
            failures.append((e.full, str(err)))
            print("[%2d/%d] %-38s FAILED, keeping original" % (i, len(music), e.full))
            new_total += old
            old_total += old
            continue
        e.data = new
        old_total += old
        new_total += len(new)
        print("[%2d/%d] %-38s %8d -> %8d  (%d%%)"
              % (i, len(music), e.full, old, len(new), 100 * len(new) // old))

    arc.save(args.output)

    print("\nMusic: %s -> %s" % (human(old_total), human(new_total)))
    print("Wrote %s (%s)" % (args.output, human(os.path.getsize(args.output))))
    if failures:
        print("\n%d track(s) could not be re-encoded and were left untouched:" % len(failures))
        for name, err in failures:
            print("  %s: %s" % (name, err))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list")
    p.add_argument("archive")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("extract")
    p.add_argument("archive")
    p.add_argument("outdir")
    p.add_argument("--music-only", action="store_true")
    p.set_defaults(func=cmd_extract)

    p = sub.add_parser("replace")
    p.add_argument("archive")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--file", action="append", required=True,
                   metavar="ARCHIVEPATH=LOCALFILE")
    p.set_defaults(func=cmd_replace)

    p = sub.add_parser("patch")
    p.add_argument("archive")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--rate", type=int, default=22050)
    p.add_argument("--mono", action="store_true", default=True)
    p.add_argument("--stereo", dest="mono", action="store_false")
    p.add_argument("--quality", type=float, default=1.0)
    p.add_argument("--drop-region", choices=["JP", "US"], default=None)
    p.set_defaults(func=cmd_patch)

    args = ap.parse_args()
    if getattr(args, "output", None) and os.path.abspath(args.output) == os.path.abspath(args.archive):
        sys.exit("Refusing to write over the input archive. Pick a different -o.")
    args.func(args)


if __name__ == "__main__":
    main()
