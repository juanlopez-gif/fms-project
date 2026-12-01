import json
import pytest
from fms.orchestration.state import last_complete_event


@pytest.mark.parametrize('ending',[b'',b'\n',b'\n{"partial":',b'\n{"partial":"\xf0\x9f'])
def test_large_unicode_record_and_crashed_tail(tmp_path,ending):
    path=tmp_path/'journal';expected={'sequence':2,'payload':'α🚗'*50000}
    path.write_bytes(b'{"sequence":1}\n'+json.dumps(expected,ensure_ascii=False).encode()+ending)
    assert last_complete_event(path)==expected


def test_tail_does_not_read_historical_prefix(tmp_path):
    # Invalid non-object history would fail if traversed. The last complete
    # event fits one block, so earlier content is neither parsed nor retained.
    path=tmp_path/'journal';path.write_bytes(b'42\n'*1000000+b'{"sequence":9}\n')
    assert last_complete_event(path)=={'sequence':9}


def test_empty_and_corrupt_journal_fail_closed(tmp_path):
    path=tmp_path/'journal';path.write_bytes(b'')
    assert last_complete_event(path) is None
    path.write_bytes(b'null\n')
    with pytest.raises(ValueError,match='object'):last_complete_event(path)
