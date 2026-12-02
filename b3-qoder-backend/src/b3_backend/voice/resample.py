"""PCM16 mono resampling for the call <-> Realtime audio bridge (M4).

Locked audio fix: chunks may split mid-sample (odd byte counts). A stateful
carry ensures half a sample is never dropped or misaligned. soxr's
ResampleStream keeps its own filter state across chunks; flush(last=True)
drains the tail at end of stream.
"""

import numpy as np
import soxr


class PcmResampler:
    """Stateful soxr.ResampleStream wrapper for PCM16 mono.

    Contract (locked audio fix):
    - process(chunk): prepend carried odd byte, feed ResampleStream,
      stash trailing odd byte for the next chunk. Never drop half a sample.
    - flush(): drain the stream at end of call.
    - Two instances per call: uplink call_rate->16000, downlink 24000->call_rate.
    - Unit tests MUST split chunks mid-sample (odd-length inputs).
    """

    def __init__(self, in_rate: int, out_rate: int) -> None:
        self._in_rate = in_rate
        self._out_rate = out_rate
        self._carry = b""
        self._stream = soxr.ResampleStream(in_rate, out_rate, 1, dtype="int16")
        self._flushed = False

    def process(self, chunk: bytes) -> bytes:
        data = self._carry + chunk
        usable = len(data) - (len(data) % 2)
        self._carry = data[usable:]
        if usable == 0:
            return b""
        samples = np.frombuffer(data[:usable], dtype=np.int16)
        # soxr buffers internally: output may be empty for small chunks.
        return self._stream.resample_chunk(samples).tobytes()

    def flush(self) -> bytes:
        if self._flushed:
            return b""
        self._flushed = True
        # A carried odd byte at true end-of-stream is half a sample: drop it
        # (there is no next chunk to complete it) and drain the filter tail.
        self._carry = b""
        empty = np.array([], dtype=np.int16)
        return self._stream.resample_chunk(empty, last=True).tobytes()