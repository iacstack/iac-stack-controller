"""Offline single-host handover for the provider-free Sandbox."""
import json
import sqlite3
from governed import fingerprint, require


def snapshot(port):
    require(port.tool and port.read(port.reg) == port.reg.expected, "Target")
    port.invoke(port.tool, "plan", "-input=false", "-detailed-exitcode")
    state = json.loads((port.root/"terraform.tfstate").read_bytes())
    require(state["lineage"] and state["serial"] > 0, "State")
    return fingerprint([port.reg.binding, port.tool, state["lineage"], state["serial"],
                        state["resources"], (port.root/"main.tf").read_text()])


class Owners:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level="IMMEDIATE")
        self.db.execute("""CREATE TABLE IF NOT EXISTS ownership(
          binding TEXT PRIMARY KEY, owner TEXT, epoch INTEGER, snapshot TEXT, pending INTEGER)""")

    def enroll(self, port):
        with self.db as db:
            db.execute("INSERT INTO ownership VALUES (?,?,?,?,0)",
                       (port.reg.binding, "legacy", 1, snapshot(port)))

    def transfer(self, port, owner, epoch, drained):
        require(drained is True and owner in ("legacy","controller"), "DrainRequired")
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            target = "controller" if owner == "legacy" else "legacy"
            row = db.execute("""UPDATE ownership SET owner=?,epoch=epoch+1
                WHERE binding=? AND owner=? AND epoch=? AND pending=0 AND snapshot=?""",
                (target, port.reg.binding, owner, epoch, snapshot(port)))
            require(row.rowcount == 1, "Unresolved")
            return target,epoch+1

    def reserve(self, port, owner, epoch):
        with self.db as db:
            row=db.execute("""UPDATE ownership SET pending=1
                WHERE binding=? AND owner=? AND epoch=? AND pending=0""",
                (port.reg.binding,owner,epoch))
            require(row.rowcount == 1, "NoLease")

    def confirm_unchanged(self, port, owner, epoch, confirmed):
        require(confirmed is True, "OpenReceipt")
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("""UPDATE ownership SET pending=0
                WHERE binding=? AND owner=? AND epoch=? AND pending=1 AND snapshot=?""",
                (port.reg.binding,owner,epoch,snapshot(port)))
            require(row.rowcount == 1, "Unresolved")
