"""Hypothesis settings for the bug-regression properties.

Each test in this folder pins one bug we fixed: it fails on the code before the fix and passes now.
Runs are derandomized so CI is repeatable; raise HYPOTHESIS_PROFILE=thorough locally to search harder.
"""
import os

from hypothesis import HealthCheck, settings

settings.register_profile("ci", derandomize=True, deadline=None, max_examples=200,
                          suppress_health_check=[HealthCheck.too_slow])
settings.register_profile("thorough", deadline=None, max_examples=5000)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))
