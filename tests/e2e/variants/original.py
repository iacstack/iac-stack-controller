"""The original two-key producer and nine numbered consumers."""
from events import trace


def exercise(cfg):
    trace(cfg, "compose-fanout", ["compose-consumer-" + str(i) for i in range(9)],
          ["db", "db_list"], "before", "after")
