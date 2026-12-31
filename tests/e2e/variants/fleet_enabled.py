from fleet import measure


def exercise(cfg):
    count = measure(cfg, True)
    # 12 finite bounds, +Inf, sum and count per scope on both leaders.
    assert count == 30
    print("PASS bounded series", count)
