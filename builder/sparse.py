"""Read and write Henge HVSPARSE streams (host/hvsparse.c, GPL-2.0).

The checksum includes the size, record headers and record contents. Holes
are implicit. Each record must fit in the iPad installer's 8 MiB buffer.
"""
import errno
import os
import struct
import zlib

SIZE = 8 << 30
LIMIT = 8 << 20
MAGIC = b"HVSPARSE"
RECORD = struct.Struct("<QQ")
TRAILER = struct.Struct("<I4sQ")


def unpack(stream, disk, size=SIZE):
    header = stream.read(16)
    if header != MAGIC + struct.pack("<Q", size):
        raise ValueError("unexpected HVSPARSE header or capacity")
    disk.truncate(0)
    disk.truncate(size)
    crc = zlib.crc32(header[8:])
    end = 0
    while True:
        record = stream.read(RECORD.size)
        if len(record) != RECORD.size:
            raise ValueError("missing HVSPARSE trailer")
        offset, length = RECORD.unpack(record)
        if length == 0:
            if record != TRAILER.pack(crc, b"CRC1", 0) or stream.read(1):
                raise ValueError("invalid HVSPARSE checksum or trailing data")
            return
        if offset < end or offset + length > size or length > LIMIT:
            raise ValueError("invalid HVSPARSE extent")
        data = stream.read(length)
        if len(data) != length:
            raise ValueError("short HVSPARSE extent")
        disk.seek(offset)
        disk.write(data)
        crc = zlib.crc32(data, zlib.crc32(record, crc))
        end = offset + length


def pack(disk, stream, size=SIZE):
    fd = disk.fileno()
    if os.fstat(fd).st_size != size:
        raise ValueError("incorrect disk size")
    header = struct.pack("<Q", size)
    stream.write(MAGIC + header)
    crc = zlib.crc32(header)
    pos = 0
    while pos < size:
        try:
            pos = os.lseek(fd, pos, os.SEEK_DATA)
        except OSError as exc:
            if exc.errno == errno.ENXIO:
                break
            raise
        end = min(size, os.lseek(fd, pos, os.SEEK_HOLE))
        while pos < end:
            length = min(LIMIT, end - pos)
            block = os.pread(fd, length, pos)
            if len(block) != length:
                raise IOError("short disk read")
            record = RECORD.pack(pos, length)
            stream.write(record)
            stream.write(block)
            crc = zlib.crc32(block, zlib.crc32(record, crc))
            pos += length
    stream.write(TRAILER.pack(crc, b"CRC1", 0))
