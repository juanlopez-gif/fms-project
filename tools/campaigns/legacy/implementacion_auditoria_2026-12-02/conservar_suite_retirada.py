"""Let the already requested wheel suite finish; skip future experiments of a withdrawn build."""
from pathlib import Path
import json, os, signal, sys, time
p=Path(__file__).resolve().parent
label=sys.argv[1]
for _ in range(1800):
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            argv=proc.joinpath('cmdline').read_bytes().decode().split('\0')
            if not (len(argv)>3 and argv[1]==str(p/'qualification_runs_v2.py') and argv[2]==label
                    and 'suite' in argv and 'reserve' in argv):continue
            for c in (proc/'task'/proc.name/'children').read_text().split():
                q=Path('/proc')/c
                args=q.joinpath('cmdline').read_bytes().decode().split('\0')
                if str(p/'phase.py') in args and 'wheel_suite_'+label in args:
                    fd=os.pidfd_open(int(proc.name))
                    try:
                        if proc.joinpath('cmdline').read_bytes().decode().split('\0') != argv:continue
                        signal.pidfd_send_signal(fd,signal.SIGTERM)
                    finally:os.close(fd)
                    print(json.dumps({'version':label,'stopped_future_stages':True,'suite_manager':c,
                                    'scope':'wheel suite remains owned by its original phase command. Unstarted follow-up measurements omitted for a withdrawn build.'}))
                    sys.exit(0)
        except (OSError,UnicodeError,ValueError):continue
    time.sleep(3)
raise SystemExit('did not observe an active distribution suite manager')
