import struct


class BinaryReader:
    """
    Binary data reader for parsing XTS market data packets

    Supports reading various data types from binary data:
    - Integers: int8, int16, int32, int64, uint16, uint32, uint64
    - Floats: double
    - Bytes: raw bytes
    """

    def __init__(self, data: bytes):
        """
        Initialize binary reader

        Args:
            data: Binary data to read
        """
        self.data = data
        self.offset = 0

    def read_int8(self) -> int:
        """Read signed 8-bit integer"""
        value = struct.unpack_from('b', self.data, self.offset)[0]
        self.offset += 1
        return value

    def read_uint8(self) -> int:
        """Read unsigned 8-bit integer"""
        value = struct.unpack_from('B', self.data, self.offset)[0]
        self.offset += 1
        return value

    def read_int16(self) -> int:
        """Read signed 16-bit integer"""
        value = struct.unpack_from('h', self.data, self.offset)[0]
        self.offset += 2
        return value

    def read_uint16(self) -> int:
        """Read unsigned 16-bit integer"""
        value = struct.unpack_from('H', self.data, self.offset)[0]
        self.offset += 2
        return value

    def read_int32(self) -> int:
        """Read signed 32-bit integer"""
        value = struct.unpack_from('i', self.data, self.offset)[0]
        self.offset += 4
        return value

    def read_uint32(self) -> int:
        """Read unsigned 32-bit integer"""
        value = struct.unpack_from('I', self.data, self.offset)[0]
        self.offset += 4
        return value

    def read_int64(self) -> int:
        """Read signed 64-bit integer"""
        value = struct.unpack_from('q', self.data, self.offset)[0]
        self.offset += 8
        return value

    def read_uint64(self) -> int:
        """Read unsigned 64-bit integer"""
        value = struct.unpack_from('Q', self.data, self.offset)[0]
        self.offset += 8
        return value

    def read_double(self) -> float:
        """Read 64-bit double"""
        value = struct.unpack_from('d', self.data, self.offset)[0]
        self.offset += 8
        return value

    def read_bytes(self, length: int) -> bytes:
        """Read raw bytes"""
        value = self.data[self.offset:self.offset + length]
        self.offset += length
        return value

    def remaining_bytes(self) -> int:
        """Get number of remaining bytes"""
        return len(self.data) - self.offset

    def reset(self):
        """Reset offset to beginning"""
        self.offset = 0

    def seek(self, offset: int):
        """Seek to specific offset"""
        self.offset = offset

    def tell(self) -> int:
        """Get current offset"""
        return self.offset
