"""Continue a client suspended in this terminal and wait until it exits or is suspended again."""
import os
from pathlib import Path
import signal
import sys
import termios
import time


def state(pid):
    try:
        return Path('/proc', str(pid), 'stat').read_text().rpartition(')')[2].split()[0]
    except OSError:
        return 'X'


def main(pid):
    try:
        own, group = os.getpgrp(), os.getpgid(pid)
    except ProcessLookupError:
        sys.exit('The session has just closed. Run the same command again.')
    settings = termios.tcgetattr(0)
    # Handing the terminal over and taking it back must not stop this process.
    signal.signal(signal.SIGTTOU, signal.SIG_IGN)
    try:
        os.tcsetpgrp(0, group)
        os.killpg(group, signal.SIGCONT)
        time.sleep(.1)
        while state(pid) not in 'TZX':
            time.sleep(.1)
    finally:
        os.tcsetpgrp(0, own)
        termios.tcsetattr(0, termios.TCSADRAIN, settings)


if __name__ == '__main__':
    main(int(sys.argv[1]))
