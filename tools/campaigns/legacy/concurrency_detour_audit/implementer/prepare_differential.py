from common import *
from fms.domain.schemas import Instance
raw=read(BASE/'configs/parallel_v1.json');raw['instance_id']='audit_parallel_differential_v1';raw['horizon']=160;raw['solver_config']['max_time_seconds']=90.
for v in raw['vehicles']:v['profile'].update(motion='differential',turn_seconds=1.)
i=Instance.model_validate(raw);dump(BASE/'configs/parallel_differential_v1.json',i.model_dump());print(i.content_hash())
