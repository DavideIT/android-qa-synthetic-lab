"""Strict guest MotionEvent readback, not physical host/display latency proof."""
import re,sys,json
def assess(log,case_id=0,mode="buffered"):
    if case_id not in range(4):raise ValueError("case range")
    if mode not in ("buffered","unbuffered"):raise ValueError("receiver mode")
    lines=[line.split('SyntheticInputClock: ',1)[1] for line in log.splitlines() if 'SyntheticInputClock: ' in line]
    cases=[int(m[1]) for l in lines if (m:=re.fullmatch(r'CASE (\d+)',l))]
    starts=[int(m[1]) for l in lines if (m:=re.fullmatch(r'START (\d+)',l))]
    sends=[tuple(map(int,m.groups())) for l in lines if (m:=re.fullmatch(r'SEND (\d+) (\d+)',l))]
    events=[tuple(map(int,m.groups())) for l in lines if (m:=re.fullmatch(r'EVENT (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)',l))]
    modes=[m[1] for l in lines if (m:=re.fullmatch(r'MODE (buffered|unbuffered)',l))]
    ready=[tuple(map(int,m.groups())) for l in lines if (m:=re.fullmatch(r'READY (\d+) (\d+)',l))]
    focus_lost=lines.count('FOCUS_LOST')
    failures=[]
    if modes!=[mode]:failures.append('receiver mode identity mismatch')
    if len(ready)!=1 or not (0<=ready[0][0]<=10000 and 0<ready[0][1]<=100):failures.append('foreground readiness missing or invalid')
    if focus_lost:failures.append('foreground lost during gesture')
    if cases!=[case_id]:failures.append('case identity mismatch')
    if len(starts)!=1 or len(sends)!=14 or len(events)!=14:failures.append('missing or duplicate samples')
    start=starts[0] if len(starts)==1 else None
    prev=start-1 if start is not None else None
    rows=[]
    for i in range(14):
        expected=(0 if i==0 else 1 if i==13 else 2,200+(case_id%2)*100+i*12,650+(case_id//2)*120-i*20)
        due_relative=round(i*700/13)
        row={'i':i,'due_relative_ms':due_relative,'expected_action_xy':list(expected),'send_present':i<len(sends),'event_present':i<len(events)}
        if i<len(sends):
            idx,sent=sends[i]
            row.update({'send_index':idx,'send_relative_ms':sent-start if start is not None else None,'sender_schedule_lag_ms':sent-start-due_relative if start is not None else None})
        if i<len(events):
            action,event,arrival,x,y,down=events[i]
            row.update({'action_xy':[action,x,y],'event_relative_ms':event-start if start is not None else None,'event_schedule_lag_ms':event-start-due_relative if start is not None else None,'receiver_delivery_lag_ms':arrival-event,'down_relative_ms':down-start if start is not None else None})
        if i<len(sends) and i<len(events):
            row['event_minus_send_ms']=event-sent
            identity_ok=idx==i and (action,x,y)==expected and start is not None and down==start and event==sent and prev is not None and event>prev
            row['identity_ok']=identity_ok
            if not identity_ok and 'ordered action/coordinates/identity/clock mismatch' not in failures:failures.append('ordered action/coordinates/identity/clock mismatch')
            timing_ok=start is not None and 0<=event-start-due_relative<=50 and 0<=arrival-event<=50
            row['timing_ok']=timing_ok
            if not timing_ok and 'guest scheduling or delivery outside 50ms gate' not in failures:failures.append('guest scheduling or delivery outside 50ms gate')
            prev=event
        else:row.update({'identity_ok':False,'timing_ok':False})
        rows.append(row)
    duration=events[-1][1]-events[0][1] if len(events)==14 else None
    if duration is not None and abs(duration-700)>50:failures.append('duration mismatch')
    # For diagnosis only, emit a bounded receiver sequence separately from the positional strict gate.
    # This reveals inserted OS samples without ignoring them or realigning the pass criterion.
    receiver_sequence=[]
    for action,event,arrival,x,y,down in events[:18]:
        matches=[i for i,(idx,sent) in enumerate(sends[:14]) if idx==i and sent==event and (action,x,y)==(0 if i==0 else 1 if i==13 else 2,200+(case_id%2)*100+i*12,650+(case_id//2)*120-i*20)]
        receiver_sequence.append({'action_xy':[action,x,y],'event_relative_ms':event-start if start is not None else None,'receiver_delivery_lag_ms':arrival-event,'down_relative_ms':down-start if start is not None else None,'exact_source_indices':matches})
    schedules=[r['event_schedule_lag_ms'] for r in rows if r.get('event_schedule_lag_ms') is not None]
    deliveries=[r['receiver_delivery_lag_ms'] for r in rows if r.get('receiver_delivery_lag_ms') is not None]
    return {'case_id':case_id,'receiver_mode':mode,'receiver_modes_observed':modes[:4],'foreground_ready_observed':ready[:2],'focus_losses_during_gesture':focus_lost,'case_identity_observed':cases[:4],'start_count':len(starts),'send_count':len(sends),'event_count':len(events),'samples':len(events),'duration_ms':duration,'max_guest_schedule_lag_ms':max(schedules,default=None),'max_guest_delivery_ms':max(deliveries,default=None),'sample_diagnostics':rows,'receiver_sequence_diagnostics':receiver_sequence,'receiver_sequence_truncated':len(events)>18,'strict_pass':not failures,'failure_reasons':failures,'guest_motion_event_clock_only':True,'physical_output_clock_proven':False,'application_credit':0}
def verify(log,case_id=0,mode="buffered"):
    result=assess(log,case_id,mode)
    if not result['strict_pass']:raise ValueError('; '.join(result['failure_reasons']))
    return result
if __name__=='__main__':
    result=assess(open(sys.argv[1]).read(),int(sys.argv[2]) if len(sys.argv)>2 else 0,sys.argv[3] if len(sys.argv)>3 else 'buffered')
    # Bounded relative, synthetic-only sample diagnostics are emitted even on strict failure.
    print(json.dumps(result,sort_keys=True),flush=True)
    raise SystemExit(0 if result['strict_pass'] else 2)
