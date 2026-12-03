import struct
import math

class TimeSeriesCodec:
    def encode_timestamps(self, timestamps: list[int]) -> bytes:
        delta_of_delta = [timestamps[0]] + [timestamps[i] - timestamps[i-1] for i in range(1, len(timestamps))]
        zigzag_encoded = [(x << 1) ^ (x >> 63) for x in delta_of_delta]
        varint_encoded = []
        for value in zigzag_encoded:
            while value > 0:
                byte = value & 0x7F
                value >>= 7
                if value != 0:
                    byte |= 0x80
                varint_encoded.append(byte)
        return bytes(varint_encoded)

    def decode_timestamps(self, data: bytes, count: int) -> list[int]:
        zigzag_decoded = []
        value = 0
        for byte in data:
            value = (value << 7) | (byte & 0x7F)
            if byte & 0x80 == 0:
                zigzag_decoded.append(value)
                value = 0
        delta_of_delta = [((x >> 1) ^ (-(x & 1))) for x in zigzag_decoded]
        timestamps = [delta_of_delta[0]] + [timestamps[-1] + delta for delta in delta_of_delta[1:]]
        return timestamps[:count]

    def encode_values(self, values: list[float]) -> bytes:
        xor_encoded = [values[0]] + [values[i] ^ values[i-1] for i in range(1, len(values))]
        packed = b''.join(struct.pack('>d', x) for x in xor_encoded)
        return packed

    def decode_values(self, data: bytes, count: int) -> list[float]:
        xor_decoded = [struct.unpack('>d', data[i*8:(i+1)*8])[0] for i in range(count)]
        values = [xor_decoded[0]] + [values[-1] ^ x for x in xor_decoded[1:]]
        return values[:count]
