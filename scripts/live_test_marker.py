"""TEST (knowledge-test channel only): live test marker for D118 stage 4b."""


def live_a():
    return 1


def live_b():
    return live_a()


def live_c():
    return 3
