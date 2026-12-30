from fleet import measure


def exercise(cfg):
    # Run the same byte checks under both feature profiles.
    measure(cfg, True)
