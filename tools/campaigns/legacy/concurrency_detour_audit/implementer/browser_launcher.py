from common import *
r=subprocess.run([str(ROOT/'.venv-browser/bin/python'),str(BASE/'browser_checks.py')],cwd=ROOT,env=os.environ.copy());raise SystemExit(r.returncode)
