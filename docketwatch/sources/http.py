"""Polite HTTP defaults shared by every fetcher."""

import os

USER_AGENT = os.environ.get(
    "DOCKETWATCH_USER_AGENT",
    "large-load-docket-watch/0.1 (weekly research digest; contact via GitHub repo)",
)
