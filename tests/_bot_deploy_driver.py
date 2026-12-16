"""Test-only driver for the bot-only deployment tests.

Shortens the launcher's and runner's timing constants, then calls
``console_deploy.main()`` (or ``bot_deploy.main()``) in this process. The
production code has no environment variable or setting for this: the tests
run the real programs through here so a trial takes seconds, not minutes.

The driver is copied into the scratch install folder beside the programs it
drives, and imports ``console_deploy`` from there (its own folder), never
from the checkout. It also points ``console_deploy.TESTS`` at the one small
passing test committed in the scratch repo's ``tests/``: ``verify_candidate``
runs ``TESTS`` in a snapshot of the candidate, and the scratch repo commits
only that one test.

Usage: ``python _bot_deploy_driver.py <root> <mode> [args...]``
``mode`` is ``launcher`` (console_deploy.py --bot) or ``runner``
(bot_deploy.py). ``root`` is the install folder the programs run in.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import console_deploy  # noqa: E402  (from the scratch folder, not the checkout)

console_deploy.TESTS = ("test_scratch_smoke.py",)
console_deploy.POLL_SECONDS = 1
console_deploy.HEALTH_SECONDS = 8
console_deploy.STABLE_SECONDS = 1


def main(argv):
    root = Path(argv[1])
    mode = argv[2]
    args = argv[3:]
    console_deploy.ROOT = root
    # Both programs read their own flags from sys.argv. Hide the driver's arguments.
    sys.argv = [argv[0], *args]
    if mode == "launcher":
        return console_deploy.main()
    if mode == "runner":
        import bot_deploy
        bot_deploy.ROOT = root
        bot_deploy.STOP_POLL_SECONDS = 0.2
        bot_deploy.READY_POLL_SECONDS = 0.2
        bot_deploy.STOP_GRACE_SECONDS = 10
        return bot_deploy.main()
    raise SystemExit(f"unknown mode {mode!r}")


if __name__ == "__main__":
    sys.exit(main(sys.argv))