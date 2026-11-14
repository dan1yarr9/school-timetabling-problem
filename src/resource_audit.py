"""Necessary resource-capacity checks only. No timetable construction or solver."""
from collections import Counter
from config import lesson_groups
from validator import input_errors


def distinct_resources(options):
    """Bipartite matching for one lesson's groups; does not place any lessons."""
    owner={}
    def place(group,visited):
        for resource in options[group]:
            if resource in visited:continue
            visited.add(resource)
            if resource not in owner or place(owner[resource],visited):
                owner[resource]=group
                return True
        return False
    return all(place(group,set()) for group in options)


def audit_resources(data):
    errors=input_errors(data)
    if errors:return dict(status='INVALID_INPUT',errors=errors,solver_called=False,feasibility='NOT_TESTED')
    failures=[];subjects=list(data['subjects']);index={s:i for i,s in enumerate(subjects)}
    demand=Counter();resource_masks={'teachers':Counter(),'rooms':Counter()};checks=[]
    used_slots=set().union(*(set(cl['available']) for cl in data['classes'].values()))
    qualified={t:set(map(tuple,v['qualified'])) for t,v in data['teachers'].items()}
    for c,cur in data['curriculum'].items():
        for s,v in cur.items():
            if not v['h']:continue
            groups=lesson_groups(data,c,s);demand[s]+=v['h']*len(groups)
            eligible_t=[t for t in data['teachers'] if (c,s) in qualified[t]]
            eligible_r={g:[r for r,item in data['rooms'].items() if item['capacity']>=size and
                set(data['subjects'][s]['equipment'])<=set(item['equipment'])] for g,size in groups.items()}
            common=set(data['classes'][c]['available']) & set(data['subjects'][s]['available'])
            possible=Counter()
            for sl in sorted(common):
                ts=[t for t in eligible_t if sl in data['teachers'][t]['available']]
                rs={g:[r for r in eligible_r[g] if sl in data['rooms'][r]['available']] for g in groups}
                if distinct_resources({g:ts for g in groups}) and distinct_resources(rs):
                    possible[sl.split(':')[0]]+=1
            possible_hours=sum(min(possible[d],v['daily_cap'][d]) for d in data['days'])
            row=dict(class_id=c,subject=s,groups=len(groups),weekly_lessons=v['h'],
                     simultaneous_slots=sum(possible.values()),possible_hours_upper_bound=possible_hours)
            checks.append(row)
            if possible_hours<v['h']:failures.append(dict(check='simultaneous_group_resources',**row))
            # Union capacities are an upper bound when class qualifications differ.
            # A failure proves shortage; a pass is not a timetable feasibility proof.
            for t in eligible_t:resource_masks['teachers'][t]|=1<<index[s]
            for rs in eligible_r.values():
                for r in rs:resource_masks['rooms'][r]|=1<<index[s]
    capacities={}
    for collection in ('teachers','rooms'):
        capacities[collection]={}
        for key,item in data[collection].items():
            avail=used_slots & set(item['available'])
            if collection=='teachers':
                day_upper=sum(min(item['daily_cap'][d],sum(sl.startswith(d+':') for sl in avail)) for d in data['days'])
                cap=min(item['weekly_cap'],day_upper)
            else:cap=len(avail)
            capacities[collection][key]=cap
    # Every subject subset must fit into the union of its eligible resources.
    # Exhaustive subsets are cheap for the 12-subject study (4095 subsets).
    if len(subjects)>16:raise ValueError('Resource subset audit supports at most 16 subjects')
    subsets={}
    for collection in ('teachers','rooms'):
        tightest=None
        for mask in range(1,1<<len(subjects)):
            selected=[s for s in subjects if mask & (1<<index[s])]
            needed=sum(demand[s] for s in selected)
            capacity=sum(cap for key,cap in capacities[collection].items() if resource_masks[collection][key]&mask)
            record=dict(subjects=selected,required_assignments=needed,capacity_upper_bound=capacity,slack=capacity-needed)
            if tightest is None or record['slack']<tightest['slack']:tightest=record
            if capacity<needed:failures.append(dict(check=collection+'_subset_capacity',**record))
        subsets[collection]=dict(subsets_checked=(1<<len(subjects))-1,tightest=tightest)
    return dict(status='PASS_NECESSARY_CHECKS' if not failures else 'RESOURCE_SHORTAGE',
        solver_called=False,feasibility='NOT_TESTED',class_count=len(data['classes']),
        teacher_count=len(data['teachers']),room_count=len(data['rooms']),
        pupil_lessons=sum(v['h'] for cur in data['curriculum'].values() for v in cur.values()),
        resource_assignments=sum(demand.values()),demand_by_subject=dict(demand),
        teacher_weekly_capacity=sum(capacities['teachers'].values()),
        room_weekly_capacity=sum(capacities['rooms'].values()),
        failures=failures,subject_subset_checks=subsets,simultaneous_group_checks=checks,
        limitation='Passing these necessary checks does not establish a feasible complete timetable.')
