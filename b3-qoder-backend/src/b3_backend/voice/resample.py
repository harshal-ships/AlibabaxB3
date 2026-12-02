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

    def process(self, chunk: bytes) -> bytes:
        raise NotImplementedError

    def flush(self) -> bytes:
        raise NotImplementedError