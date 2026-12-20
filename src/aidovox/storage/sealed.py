"""Password-sealed byte streams for backups.

The key comes from the password through scrypt. The stream is split into chunks, each
sealed with AES-256-GCM (the STREAM construction): a chunk's nonce carries its index and
a final-chunk flag, and every chunk authenticates the header. A wrong password, a changed
byte, a reordered chunk or a cut-off file all fail to open.
"""

from __future__ import annotations

import os
import struct
from collections.abc import Iterator
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"AIDOVOX-SEALED\x00\x01"
CHUNK = 1 << 20
SCRYPT_LOG2_N = 15
MIN_PASSWORD = 8


class SealedError(ValueError):
    """The stream cannot be opened: wrong password, damaged or not a sealed file."""


def _key(password: str, salt: bytes, log2_n: int) -> bytes:
    if not 14 <= log2_n <= 20:
        raise SealedError("Unsupported key parameters")
    return Scrypt(salt=salt, length=32, n=1 << log2_n, r=8, p=1).derive(password.encode())


def _nonce(prefix: bytes, index: int, last: bool) -> bytes:
    return prefix + struct.pack(">I?", index, last)


def seal(source: BinaryIO, target: BinaryIO, password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise SealedError(f"Password must have at least {MIN_PASSWORD} characters")
    salt, prefix = os.urandom(16), os.urandom(7)
    header = MAGIC + bytes([SCRYPT_LOG2_N]) + salt + prefix
    cipher = AESGCM(_key(password, salt, SCRYPT_LOG2_N))
    target.write(header)
    index, chunk = 0, source.read(CHUNK)
    while True:
        following = source.read(CHUNK) if chunk else b""
        last = not following
        sealed = cipher.encrypt(_nonce(prefix, index, last), chunk, header)
        target.write(struct.pack(">I", len(sealed)) + sealed)
        if last:
            return
        index, chunk = index + 1, following


def unseal(source: BinaryIO, password: str) -> Iterator[bytes]:
    """Yield the plain chunks; raises SealedError before yielding anything unverified."""
    header = source.read(len(MAGIC) + 1 + 16 + 7)
    if len(header) != len(MAGIC) + 24 or not header.startswith(MAGIC):
        raise SealedError("Not an AidoVox backup")
    log2_n, salt, prefix = header[len(MAGIC)], header[-23:-7], header[-7:]
    cipher = AESGCM(_key(password, salt, log2_n))
    index, pending = 0, _read_chunk(source)
    if pending is None:
        raise SealedError("The backup is damaged")
    while pending is not None:
        following = _read_chunk(source)
        try:
            yield cipher.decrypt(_nonce(prefix, index, following is None), pending, header)
        except InvalidTag as error:
            raise SealedError("Wrong password or damaged backup") from error
        index, pending = index + 1, following


def _read_chunk(source: BinaryIO) -> bytes | None:
    size = source.read(4)
    if not size:
        return None
    if len(size) != 4:
        raise SealedError("The backup is damaged")
    (length,) = struct.unpack(">I", size)
    if length > CHUNK + 16:
        raise SealedError("The backup is damaged")
    data = source.read(length)
    if len(data) != length:
        raise SealedError("The backup is damaged")
    return data
