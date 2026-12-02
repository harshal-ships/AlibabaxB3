"""PcmResampler: odd-byte carry, streaming rates, flush (locked audio fix)."""

import numpy as np
import soxr

from b3_backend.voice.resample import PcmResampler


def _pcm(samples: int, value: int = 1000) -> bytes:
    return np.full(samples, value, dtype=np.int16).tobytes()


def test_odd_byte_chunks_never_drop_half_a_sample():
    r = PcmResampler(8000, 16000)
    data = _pcm(400)
    out = b""
    # Split mid-sample repeatedly: 1-byte and 3-byte chunks.
    for i in range(0, len(data), 3):
        piece = r.process(data[i : i + 3])
        assert len(piece) % 2 == 0  # output is always whole samples
        out += piece
    out += r.flush()
    # 400 samples @8k -> ~800 @16k (soxr filter latency tolerance).
    assert abs(len(out) // 2 - 800) <= 8


def test_single_odd_byte_is_carried_not_lost():
    r = PcmResampler(16000, 16000)
    assert r.process(b"\x01") == b""  # half a sample: carried
    out = r.process(b"\x02" + _pcm(99)) + r.flush()
    # 100 whole samples went in (the carried byte completed the first one).
    assert abs(len(out) // 2 - 100) <= 4


def test_streaming_matches_one_shot_within_tolerance():
    data = _pcm(1600, 500)
    stream = PcmResampler(8000, 24000)
    streamed = b"".join(stream.process(data[i : i + 320]) for i in range(0, len(data), 320))
    streamed += stream.flush()
    one_shot = soxr.resample(np.frombuffer(data, dtype=np.int16), 8000, 24000).tobytes()
    assert abs(len(streamed) - len(one_shot)) <= 32  # filter tail tolerance
    a = np.frombuffer(streamed, dtype=np.int16).astype(np.int32)
    b = np.frombuffer(one_shot, dtype=np.int16).astype(np.int32)
    n = min(len(a), len(b))
    assert np.max(np.abs(a[:n] - b[:n])) < 50  # same signal, tiny filter drift


def test_flush_is_idempotent_and_empty_input_safe():
    r = PcmResampler(24000, 8000)
    assert r.process(b"") == b""
    r.process(_pcm(10))
    r.flush()
    assert r.flush() == b""


def test_downsample_24k_to_8k_length():
    r = PcmResampler(24000, 8000)
    out = b""
    data = _pcm(2400)
    for i in range(0, len(data), 480):
        out += r.process(data[i : i + 480])
    out += r.flush()
    assert abs(len(out) // 2 - 800) <= 8