"""Hosted entry point for the EVIDENT Reliability Lab (for example Streamlit Community Cloud).

This file always runs the lab in public mode, whatever the environment says:

* by default every page sits behind the access-code gate (``evident.lab.gate``), which fails
  closed when no valid ``EVIDENT_LAB_ACCESS_CODE_HASH`` is configured; an operator may set
  ``EVIDENT_LAB_ACCESS=open`` for an open demo, which skips only the gate;
* the ``/v1`` API runs as a child process on 127.0.0.1 with an in-memory key
  (``evident.lab.hosted``) and is never exposed by the platform;
* only the curated SQL examples can be sent, and every action has a per-session budget
  (``evident.lab.limits``);
* live runs use the deterministic fixture backend; no language model is called.

The ``evident`` package must be installed in the environment (``uv sync`` installs it from
``uv.lock``). Putting ``src/`` on a path is not enough: SQL workers start in Python's isolated
mode (``-I``), which ignores ``PYTHONPATH`` by design. Without the installed package the page
refuses to start instead of serving a lab whose SQL tools all fail.

For local use, run ``python -m evident.lab`` instead.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent

# Community Cloud forces `client.showErrorDetails = false`, which Streamlit 1.67 treats as
# "stacktrace": visitors would see tracebacks (with server paths) for an uncaught exception.
# This option may be set at runtime; "none" shows only a generic message.
st.set_option("client.showErrorDetails", "none")

os.environ["EVIDENT_LAB_MODE"] = "public"
# The recorded experiments and the synthetic scenarios are read from this checkout.
os.environ["EVIDENT_LAB_ROOT"] = str(ROOT)

if importlib.util.find_spec("evident") is None:
    st.set_page_config(page_title="EVIDENT Reliability Lab")
    st.error(
        "This deployment is not configured correctly: the `evident` package is not installed, "
        "so the lab is closed. Install the project into the environment (for example with "
        "`uv sync`)."
    )
    st.stop()

from evident.lab.app import main  # noqa: E402 - the mode must be set before the import

main()
