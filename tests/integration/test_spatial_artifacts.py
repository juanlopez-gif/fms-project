"""Visual export evidence is driven by supplied segments and trace, offline."""
import json
from math import cos, hypot, isfinite, pi, sin
from pathlib import Path
import struct
from sys import float_info
import zlib

import pytest
from fms.domain.schemas import load_instance
from fms.visualization.spatial import export_spatial, html, png_snapshot, pose_at, state_at
from fms.visualization.timeline import playback_window


@pytest.fixture
def evidence():
    instance=load_instance(Path(__file__).parents[2]/'instances/tiny/p3_single.yaml').model_dump()
    instance['vehicles'][0]['initial_position']=[2.,2.]
    initial=dict(timestamp=0,pieces={'j1':dict(location=dict(kind='source',id='source'),stage='C_source')},
                 vehicles={'v1':dict(location=dict(kind='initial',id='v1'),cargo=None,active=None)},
                 machines={'m1':None},buffers={'in1':dict(pieces=[],reservations=[]),'out1':dict(pieces=[],reservations=[])},arms={})
    terminal={**initial,'timestamp':6,'pieces':{'j1':dict(location=dict(kind='sink',id='sink'),stage='DONE')}}
    trace=dict(initial_state=initial,snapshots=[terminal],events=[])
    def seg(kind,start,end,a,b):
        return dict(vehicle_id='v1',type=kind,start=start,end=end,start_position=a,end_position=b,start_yaw=0.,end_yaw=0.,loaded=False,action_id=None,job_id=None)
    trajectories=dict(horizon=10,instance_hash='instance-digest',code_snapshot='code-digest',plan_hash='plan-digest',trace_hash='trace-digest',
                      segments=[seg('WAIT',0,2,[2.,2.],[2.,2.]),seg('EMPTY_MOVE',2,6,[2.,2.],[6.,2.]),seg('WAIT',6,10,[6.,2.],[6.,2.])])
    report=dict(status='SPATIAL_INVALID',executable=False,diagnostics=[dict(code='EXAMPLE',timestamp=4,vehicle_id='v1')])
    return instance,trajectories,trace,report


def decode_png(raw):
    assert raw[:8]==b'\x89PNG\r\n\x1a\n'
    pos=8;compressed=b'';texts={};width=height=None
    while pos<len(raw):
        size=struct.unpack('!I',raw[pos:pos+4])[0];kind=raw[pos+4:pos+8];data=raw[pos+8:pos+8+size]
        assert zlib.crc32(kind+data)&0xffffffff==struct.unpack('!I',raw[pos+8+size:pos+12+size])[0]
        if kind==b'IHDR':
            width,height,depth,color,compression,filtering,interlace=struct.unpack('!2I5B',data)
            assert (depth,color,compression,filtering,interlace)==(8,2,0,0,0)
        if kind==b'IDAT':compressed+=data
        if kind==b'tEXt':
            key,value=data.split(b'\0',1);texts[key.decode()]=value.decode()
        pos+=12+size
        if kind==b'IEND':break
    assert pos==len(raw)
    pixels=zlib.decompress(compressed)
    assert len(pixels)==height*(1+width*3)
    assert all(pixels[y*(1+width*3)]==0 for y in range(height))
    return width,height,pixels,texts


def test_pose_preserves_waits_gaps_and_exact_boundaries(evidence):
    instance,trajectories,trace,_=evidence;vehicle=instance['vehicles'][0]
    assert pose_at(trajectories,vehicle,1.75)['position']==[2.,2.]
    assert pose_at(trajectories,vehicle,4)['position']==[4.,2.]
    assert pose_at(trajectories,vehicle,6)['type']=='WAIT'
    assert pose_at(trajectories,vehicle,10)['position']==[6.,2.]
    assert state_at(trace,5.999)['pieces']['j1']['location']['kind']=='source'
    assert state_at(trace,6)['pieces']['j1']['location']['kind']=='sink'
    trajectories['segments'].pop(1)
    assert pose_at(trajectories,vehicle,4)['known'] is False
    assert pose_at(trajectories,vehicle,4)['position'] is None


@pytest.mark.parametrize('start,end', [
    (float_info.max,-float_info.max), (1.,3.669580910156595e16), (pi-.25,-pi+.25),
])
def test_render_turn_heading_follows_endpoint_vectors(evidence,start,end):
    instance,trajectories,_,_=evidence
    vehicle=instance['vehicles'][0]
    turn=dict(trajectories['segments'][0],type='TURN',start_yaw=start,end_yaw=end,end=10.)
    trajectories['segments']=[turn]
    x,y=cos(start)+cos(end),sin(start)+sin(end)
    norm=hypot(x,y)
    for tick,expected in ((0.,(cos(start),sin(start))), (5.,(x/norm,y/norm)), (10.,(cos(end),sin(end)))):
        pose=pose_at(trajectories,vehicle,tick)
        assert pose['position']==turn['start_position'] and pose['type']=='TURN'
        assert isfinite(pose['yaw'])
        assert (cos(pose['yaw']),sin(pose['yaw']))==pytest.approx(expected,abs=1e-12,rel=0)
    decode_png(png_snapshot(*evidence,timestamp=5.))
    assert turn['start_yaw']==start and turn['end_yaw']==end


@pytest.mark.parametrize('start,end,sign', [
    (-2.**-52, pi, -1),
    (pi, -2.**-52, 1),
    (-2.**-53, pi, 1),
    (pi, -2.**-53, -1),
])
def test_render_antipodal_branch_is_selected_before_rounding(evidence,start,end,sign):
    # An independent period enclosure puts the first gap above real pi by
    # 9.96e-17 rad and the second gap below by 1.14e-17 rad. Both final arc
    # magnitudes round to math.pi, leaving direction as the material check.
    instance,trajectories,_,_ = evidence
    vehicle = instance['vehicles'][0]
    turn = dict(trajectories['segments'][0], type='TURN', end=4., start_yaw=start, end_yaw=end)
    trajectories['segments'] = [turn]
    for tick in (0., 1., 2., 3., 4.):
        expected = end if tick == 4. else start + sign*pi*tick/4
        pose = pose_at(trajectories,vehicle,tick)
        assert pose['position'] == turn['start_position']
        assert pose['type'] == 'TURN'
        assert (cos(pose['yaw']),sin(pose['yaw'])) == pytest.approx(
            (cos(expected),sin(expected)),abs=1e-13,rel=0,
        )


def test_html_signed_arcs_match_original_segment_order(evidence):
    instance,trajectories,trace,report = evidence
    turn = dict(trajectories['segments'][0], type='TURN', end=4., start_yaw=-2.**-52, end_yaw=pi)
    reverse = dict(turn, vehicle_id='v2', start_yaw=pi, end_yaw=-2.**-52)
    control = dict(turn, start=6., end=10., start_yaw=-2.**-53)
    trajectories['segments'] = [control,reverse,turn]
    page = html(*evidence)
    body = page.split('<script id="fms-data" type="application/json">',1)[1].split('</script>',1)[0]
    payload = json.loads(body)
    assert payload['instance'] == instance
    assert payload['trajectories'] == trajectories
    assert payload['trace'] == trace
    assert payload['report'] == report
    arcs = payload['render']['heading_arcs']
    assert [arc[2] for arc in arcs] == [pi,pi,-pi]
    for s,(start,end,_) in zip(trajectories['segments'],arcs):
        assert start == pose_at(trajectories,dict(id=s['vehicle_id']),s['start'])['yaw']
        assert end == pose_at(trajectories,dict(id=s['vehicle_id']),s['end'])['yaw']


def test_real_png_decodes_and_tracks_position(evidence):
    instance,trajectories,trace,report=evidence
    before=png_snapshot(*evidence,timestamp=1)
    after=png_snapshot(*evidence,timestamp=5)
    w,h,pixels,texts=decode_png(before);_,_,later,_=decode_png(after)
    assert (w,h)==(1080,650)
    metadata=json.loads(texts['FMS evidence'])
    assert metadata['timestamp']==1 and metadata['instance_hash']=='instance-digest'
    assert metadata['executable'] is False
    assert pixels!=later
    # Vehicle body is blue at its wait pose, then absent after moving away.
    scale=min((w-100)/20,(h-120)/10);ox=(w-20*scale)/2;oy=(h-10*scale)/2
    x,y=round(ox+2*scale),round(h-oy-2*scale+3)
    index=y*(1+w*3)+1+x*3
    assert tuple(pixels[index:index+3])==(36,109,164)
    assert tuple(later[index:index+3])!=(36,109,164)


def test_recorded_half_turn_uses_the_controller_arc_without_changing_nominal_replay(evidence):
    instance, trajectories, trace, report = evidence
    segment = trajectories['segments'][0]
    segment.update(type='TURN', start_yaw=0., end_yaw=pi)
    vehicle = instance['vehicles'][0]
    tick = 1
    nominal = pose_at(trajectories, vehicle, tick)
    observed = pose_at(trajectories, vehicle, tick, recorded_turn_arcs={0: -pi})
    assert nominal['yaw'] == pi / 2 and observed['yaw'] == -pi / 2
    assert nominal['position'] == observed['position'] == segment['start_position']
    corrected = png_snapshot(instance, trajectories, trace, report, timestamp=tick,
                             recorded_turn_arcs={0: -pi})
    assert decode_png(corrected)[2] != decode_png(png_snapshot(*evidence, timestamp=tick))[2]


def test_html_embeds_exact_evidence_without_active_ids(evidence):
    instance,trajectories,trace,report=evidence
    hostile='</script><img src=x onerror=alert(1)>&'
    instance['jobs'][0]['id']=hostile
    trace['initial_state']['pieces'][hostile]=trace['initial_state']['pieces'].pop('j1')
    page=html(*evidence)
    body=page.split('<script id="fms-data" type="application/json">',1)[1].split('</script>',1)[0]
    payload=json.loads(body)
    assert payload['trace']==trace and payload['trajectories']==trajectories
    assert payload['instance']['jobs'][0]['id']==hostile
    assert hostile not in page and '<img' not in page
    for control in ('play','tick','event','time','clock','speed','piece','pieceState'):
        assert 'id="'+control+'"' in page
    assert 'textContent' in page and 'NOT EXECUTABLE' in page
    assert 'fetch(' not in page and '<script src=' not in page and 'https://' not in page


def test_export_paths_gantt_and_invalid_timestamp(tmp_path,evidence):
    paths=export_spatial(*evidence,tmp_path)
    assert set(paths)=={'html','png','gantt'}
    assert Path(paths['html']).read_text().startswith('<!doctype html>')
    decode_png(Path(paths['png']).read_bytes())
    assert '<svg ' in Path(paths['gantt']).read_text()
    assert 'Temporal replay' in Path(paths['gantt']).read_text()
    with pytest.raises(ValueError,match='timestamp'):
        png_snapshot(*evidence,timestamp=11)


def test_early_parking_uses_physical_finish_within_a_long_terminal_reservation(tmp_path, evidence):
    instance, trajectories, trace, report = evidence
    instance['time_unit']['seconds_per_tick'] = 0.25
    instance['jobs'][0]['release'] = 0.25
    delivery = dict(id='delivery', job_id='j1', vehicle_id='v1', type='D_sink', start=3, end=5)
    parking = dict(id='timeline/parking', vehicle_id='v1', type='EMPTY_MOVE', start=5, end=10,
                   resources=[dict(id='v1', kind='vehicle')])
    trace.update(status='COMPLETED', events=[
        dict(type='END', timestamp=action['end'], action=action) for action in (delivery, parking)
    ])
    trace['snapshots'].append(dict(trace['snapshots'][-1], timestamp=10))
    wait, move, tail = trajectories['segments']
    tail = dict(tail, start=7, action_id=parking['id'])
    trajectories['segments'] = [
        wait,
        dict(wait, start=5, end=6, action_id=parking['id']),
        dict(move, start=6, end=7, action_id=parking['id']),
        tail,
    ]
    report.update(status='SPATIOTEMPORAL_VALIDATED', executable=True)

    window = playback_window(*evidence)
    assert window == dict(horizon=10, makespan=5, operational_end=7, last_state=10, visual_end=7,
                          complete=True, full_horizon_available=True)
    paths = export_spatial(*evidence, tmp_path)
    svg = Path(paths['gantt']).read_text()
    assert 'data-end-tick="7"' in svg and '7 ticks · 1.75 s simulados' in svg
    assert 'WAIT [5,6)' in svg and 'WAIT [7,10)' not in svg
    assert 'EMPTY_MOVE [6,7)' in svg and 'Liberación · 1 ticks' in svg
    page = Path(paths['html']).read_text()
    payload = json.loads(page.split('<script id="fms-data" type="application/json">')[1].split('</script>')[0])
    assert payload['trajectories'] == trajectories and payload['trace'] == trace
    assert svg in page and 'WAIT [7,10)' in page


def test_empty_completed_window_and_failed_prefix(tmp_path, evidence):
    instance, trajectories, trace, report = evidence
    failed = playback_window(*evidence)
    assert failed['visual_end'] == 6
    assert failed['operational_end'] is None and not failed['full_horizon_available']

    instance['jobs'] = []
    for snapshot in [trace['initial_state'], *trace['snapshots']]:
        snapshot['pieces'] = {}
    trace['snapshots'] = [dict(trace['initial_state'], timestamp=10)]
    trace['status'] = 'COMPLETED'
    wait = trajectories['segments'][0]
    trajectories['segments'] = [dict(wait, end=10)]
    report.update(status='SPATIOTEMPORAL_VALIDATED', executable=True)
    assert playback_window(*evidence)['visual_end'] == 0
    paths = export_spatial(*evidence, tmp_path)
    svg = Path(paths['gantt']).read_text()
    assert 'data-end-tick="0"' in svg and 'WAIT' not in svg


def test_transfer_piece_is_drawn_at_active_arm(evidence):
    instance,trajectories,trace,report=evidence
    trace['initial_state']['pieces']['j1']['location']=dict(kind='transfer',id='loading')
    trace['initial_state']['active']={'loading':dict(resources=[dict(kind='arm',id='r1')])}
    w,h,pixels,_=decode_png(png_snapshot(*evidence,timestamp=0))
    scale=min((w-100)/20,(h-120)/10);ox=(w-20*scale)/2;oy=(h-10*scale)/2
    x,y=round(ox+10*scale),round(h-oy-6*scale)
    index=y*(1+w*3)+1+x*3
    assert tuple(pixels[index:index+3])==(232,180,59)
