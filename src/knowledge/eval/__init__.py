"""Labeled-pair evaluation harness and the two-suite verifier.

``harness`` reports precision/recall metrics on labeled pairs;
``verifier`` is the one place the answer-faithfulness and
connection-validity suites pass or fail; ``connection_input`` loads
the JSONL pair benchmark and the stored graph into the verifier's
inputs (the ``knowledge verify`` command line).
"""
