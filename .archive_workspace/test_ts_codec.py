import unittest
from ts_codec import TimeSeriesCodec

class TestTimeSeriesCodec(unittest.TestCase):
    def test_encode_decode_timestamps(self):
        codec = TimeSeriesCodec()
        timestamps = [100, 105, 110, 115, 120]
        encoded = codec.encode_timestamps(timestamps)
        decoded = codec.decode_timestamps(encoded, len(timestamps))
        self.assertEqual(decoded, timestamps)

    def test_encode_decode_values(self):
        codec = TimeSeriesCodec()
        values = [1.0, 2.0, 3.0, 4.0, 5.0]
        encoded = codec.encode_values(values)
        decoded = codec.decode_values(encoded, len(values))
        self.assertEqual(decoded, values)

    def test_compression_ratio(self):
        codec = TimeSeriesCodec()
        timestamps = [i for i in range(1000)]
        values = [i * 0.1 for i in range(1000)]
        raw_8byte_array = b''.join(struct.pack('>d', x) for x in timestamps + values)
        encoded = codec.encode_timestamps(timestamps) + codec.encode_values(values)
        self.assertLess(len(encoded), len(raw_8byte_array))

    def test_latency(self):
        import time
        codec = TimeSeriesCodec()
        timestamps = [i for i in range(5000)]
        values = [i * 0.1 for i in range(5000)]
        start_time = time.time()
        encoded = codec.encode_timestamps(timestamps) + codec.encode_values(values)
        decoded = codec.decode_timestamps(encoded[:len(timestamps)], len(timestamps)) + codec.decode_values(encoded[len(timestamps):], len(values))
        end_time = time.time()
        self.assertLess(end_time - start_time, 0.25)

if __name__ == '__main__':
    unittest.main()