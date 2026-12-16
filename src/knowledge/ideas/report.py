"""Idea report rendering.

The report is the human-readable account of one ideas run: the Articles it
read, the Ideas it proposes (with the proposal fields presented as the
model's proposal, never as claims the Articles made), the evidence behind
each Combination, and everything the command dropped and why.
"""

from __future__ import annotations


def render_no_articles_report() -> str:
    """The report for a current graph that holds no Articles."""
    return "# Idea Report\n\nNo Articles were found.\n"
