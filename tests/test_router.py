"""Tests for core.router Focus auto-routing."""

from core.router import route_focus


def test_auto_routes_image():
    assert route_focus("Auto", "what is this", has_image=True) == "Read image"


def test_auto_routes_code():
    assert route_focus("Auto", "def foo(x): return x + 1") == "Code"
    assert route_focus("Auto", "Here is ```python\nprint(1)\n```") == "Code"


def test_auto_routes_study():
    assert route_focus("Auto", "Solve 2x + 5 = 15") == "Study"
    assert route_focus("Auto", "Calculate the integral of x^2") == "Study"


def test_auto_routes_general_and_explicit_passthrough():
    assert route_focus("Auto", "Tell me a short story") == "General"
    assert route_focus("Tutor", "def foo(): pass", has_image=True) == "Tutor"
