"""Run the offline client with ALL socket operations blocked (audit hook), for isolation tests.

    python scripts/run_disconnected.py batch-release --manifest M
"""
import runpy
import sys


def _hook(event, args):
    if event.startswith("socket.") and event != "socket.__new__":
        raise RuntimeError("NETWORK BLOCKED: " + event)


sys.addaudithook(_hook)
sys.argv = ["offline_client"] + sys.argv[1:]
runpy.run_module("offline_client", run_name="__main__")
