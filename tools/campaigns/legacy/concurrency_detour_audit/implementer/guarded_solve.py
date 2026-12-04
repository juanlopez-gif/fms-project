"""Audit-only memory guard around unmodified solver entry point."""
from common import *
import resource,runpy
resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,2*1024**3));resource.setrlimit(resource.RLIMIT_CORE,(0,0))
try:runpy.run_path(str(Path(__file__).with_name('solve_case.py')),run_name='__main__')
finally:
 out=Path(sys.argv[3]);out.mkdir(parents=True,exist_ok=True);dump(out/'memory_guard.json',dict(address_space_limit_bytes=2*1024**3,max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
