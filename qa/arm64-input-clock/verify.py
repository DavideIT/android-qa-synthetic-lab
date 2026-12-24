"""Strict guest MotionEvent readback, not physical host/display latency proof."""
import re,sys,json
def verify(log):
    lines=[line.split('SyntheticInputClock: ',1)[1] for line in log.splitlines() if 'SyntheticInputClock: ' in line]
    starts=[int(m[1]) for l in lines if (m:=re.fullmatch(r'START (\d+)',l))]
    sends=[tuple(map(int,m.groups())) for l in lines if (m:=re.fullmatch(r'SEND (\d+) (\d+)',l))]
    events=[tuple(map(int,m.groups())) for l in lines if (m:=re.fullmatch(r'EVENT (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)',l))]
    if len(starts)!=1 or len(sends)!=14 or len(events)!=14:raise ValueError('missing or duplicate samples')
    start=starts[0];prev=start-1;rows=[]
    for i,((idx,sent),(action,event,arrival,x,y,down)) in enumerate(zip(sends,events)):
        expected=(0 if i==0 else 1 if i==13 else 2,200+i*12,650-i*20)
        due=start+round(i*700/13)
        if idx!=i or (action,x,y)!=expected or down!=start or event!=sent or event<=prev:raise ValueError('ordered action/coordinates/identity/clock mismatch')
        if not (0<=event-due<=50 and 0<=arrival-event<=50):raise ValueError('guest scheduling or delivery outside 50ms gate')
        rows.append((event-due,arrival-event));prev=event
    duration=events[-1][1]-events[0][1]
    if abs(duration-700)>50:raise ValueError('duration mismatch')
    return {'samples':14,'duration_ms':duration,'max_guest_schedule_lag_ms':max(a for a,b in rows),'max_guest_delivery_ms':max(b for a,b in rows),'guest_motion_event_clock_only':True,'physical_output_clock_proven':False,'application_credit':0}
if __name__=='__main__':print(json.dumps(verify(open(sys.argv[1]).read()),sort_keys=True))
