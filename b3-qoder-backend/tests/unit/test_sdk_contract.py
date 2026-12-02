"""Insurance for locked fix #4: the beta SDK must accept install_signal_handlers.

Verified against the 1.1.0b13 README; this test fails fast if a future
version changes the signature before app.py wiring relies on it.
"""

import inspect


def test_run_forever_accepts_install_signal_handlers():
    from agentduet import SessionManager

    sig = inspect.signature(SessionManager.run_forever)
    assert "install_signal_handlers" in sig.parameters, (
        "agentduet run_forever lost install_signal_handlers; "
        "app.py shutdown design (fix #4) must be revisited"
    )