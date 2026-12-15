"""Independent validation of original JSON plus exported lesson rows.

This module never imports the solver or admissible-assignment builder.
"""
from collections import Counter, defaultdict
from fractions import Fraction as F
from config import score, slots, NOT_CHECKED, lesson_groups

def input_errors(data):
    errors=[]
    def err(code,detail): errors.append({'category':code,'detail':str(detail)})
    def integer(v): return type(v) is int
    try:
        if not isinstance(data,dict):
            raise ValueError('input must be an object')
        for key in ('days','classes','subjects','teachers','rooms','bells','K','M','curriculum','policies','normative'):
            if not isinstance(data.get(key),dict):
                raise ValueError(key+' must be an object')
        if not isinstance(data.get('weights'),list) or not isinstance(data.get('fixed'),list):
            raise ValueError('weights and fixed must be lists')
        days=data['days'];ss=slots(data);valid=set(ss)
        if not days or not data['classes'] or len(valid)!=len(ss):err('schema','empty/duplicate time or classes')
        for d,ps in days.items():
            if (not isinstance(d,str) or not d or ':' in d or not isinstance(ps,list) or not ps or
                any(not isinstance(p,str) or not p or ':' in p for p in ps)):
                raise ValueError('days must map names to nonempty period lists')
            if len(ps)!=len(set(ps)):err('schema','duplicate period')
            breaks=[];previous=None
            for p in ps:
                sl=f'{d}:{p}';start,end=data['bells'][sl]
                if not all(integer(x) for x in (start,end)) or not 0<end-start<=45:err('lesson_duration',sl)
                if previous is not None:
                    breaks.append(start-previous)
                    if start-previous<5:err('break_duration',sl)
                previous=end
            # Short test days with fewer than three periods have no mandated long-break position.
            if len(ps)>=3:
                long=any(i<len(breaks) and breaks[i]>=30 for i in (1,2))
                two=len(breaks)>3 and breaks[1]>=15 and breaks[3]>=15
                if not (long or two):err('long_break',d)
        if set(data['K'])!=set(days) or set(data['M'])!=valid:err('schema','K/M coverage')
        def rational(v):
            if not isinstance(v,(str,int)) or isinstance(v,bool):raise ValueError('rational must be string/integer')
            return F(v)
        kval=[rational(v) for v in data['K'].values()];weights=[rational(v) for v in data['weights']]
        if sum(kval)!=1 or any(v<0 for v in kval) or len(weights)!=3 or sum(weights)!=1 or any(v<0 for v in weights):err('schema','K/weights')
        if any(not integer(v) or v<0 for v in data['M'].values()):err('schema','M')
        for group in ('classes','subjects','teachers','rooms'):
            if not isinstance(data[group],dict):err('schema',group);continue
            for key,item in data[group].items():
                av=item['available']
                if len(av)!=len(set(av)) or not set(av)<=valid:err('schema',f'{group}/{key} availability')
        if not data['normative']['single_shift']:err('schema','single shift required')
        for c,cl in data['classes'].items():
            if not integer(cl['size']) or cl['size']<=0:err('schema',c+' size')
            if cl['grade'] not in (10,11) or cl['weekly_cap']!=36:err('normative_weekly_cap',c)
            cur=data['curriculum'].get(c,{})
            for d,ps in days.items():
                lo,hi,eta=cl['lower'][d],cl['upper'][d],cl['eta'][d]
                if not all(integer(v) and v>=0 for v in (lo,hi,eta)) or lo>hi:err('schema',c+' daily bounds')
            hours=0
            for s,v in cur.items():
                if s not in data['subjects']:err('schema','unknown curriculum subject');continue
                if not integer(v['h']) or v['h']<0:err('schema','hours');continue
                hours+=v['h'];sub=data['subjects'][s]
                try:expected=score(sub['category'],cl['language'],sub['teaching_language'])
                except ValueError:expected=None
                if not integer(v['L']) or v['L']!=expected:err('normative_score',f'{c}/{s}')
                if (v.get('category')!=sub['category'] or v.get('instruction_language')!=cl['language'] or
                    v.get('teaching_language')!=sub['teaching_language'] or not all(v.get(k) for k in ('source','lookup_date','rationale'))):err('mapping_metadata',f'{c}/{s}')
                if any(not integer(v['daily_cap'][d]) or v['daily_cap'][d]<0 for d in days):err('schema','subject cap')
                if 'groups' in v:
                    groups=v['groups']
                    if (not isinstance(groups,dict) or len(groups)<2 or
                        any(not isinstance(g,str) or not g.strip() for g in groups) or
                        any(not integer(n) or n<=0 for n in groups.values())):
                        err('group_partition',f'{c}/{s}: at least two named positive integer sizes required')
                    elif sum(groups.values())!=cl['size']:
                        err('group_partition',f'{c}/{s}: group sizes must sum to class size')
                    if v['h']==0:err('group_partition',f'{c}/{s}: no subject hours')
            if hours<=0:err('schema','class has no lessons')
            if hours>cl['weekly_cap']:err('normative_weekly_cap',c)
        if set(data['curriculum'])!=set(data['classes']):err('schema','curriculum classes')
        for t,item in data['teachers'].items():
            if len(item['qualified'])!=len(set(map(tuple,item['qualified']))):err('schema','duplicate qualification')
            for c,s in item['qualified']:
                if c not in data['classes'] or s not in data['subjects']:err('schema','qualification reference')
            caps=[item['weekly_cap'],*(item['daily_cap'][d] for d in days)]
            if any(not integer(v) or v<0 for v in caps):err('schema','teacher caps')
        for item in data['rooms'].values():
            if not integer(item['capacity']) or item['capacity']<=0:err('schema','capacity')
        for key in ('same_teacher','contiguous'):
            if type(data['policies'][key]) is not bool:err('schema','policy type')
        if type(data['policies'].get('start_at_first_period', False)) is not bool:
            err('schema','start_at_first_period policy must be boolean')
        if data['policies'].get('start_at_first_period', False):
            for d, ps in days.items():
                if ps and ps[0] != 'P1':
                    err('start_at_first_period_input',f'{d}: first active period must be P1')
        for r in data['fixed']:
            if r['class'] not in data['classes'] or r['subject'] not in data['subjects'] or f"{r['day']}:{r['period']}" not in valid:err('schema','fixed reference')
            if 'teacher' in r and r['teacher'] not in data['teachers']:err('schema','fixed teacher')
            if 'room' in r and r['room'] not in data['rooms']:err('schema','fixed room')
            if r['class'] in data['classes'] and r['subject'] in data['subjects']:
                groups=lesson_groups(data,r['class'],r['subject'])
                if not isinstance(groups,dict):continue
                if 'group' in r and (r['group'] is None or r['group'] not in groups):
                    err('fixed_group','unknown or unexpected group')
                if None not in groups and ('teacher' in r or 'room' in r) and 'group' not in r:
                    err('fixed_group','split resource assignment must name its group')
    except (KeyError,TypeError,ValueError,ZeroDivisionError,AttributeError,IndexError,OverflowError) as e:
        err('schema',repr(e))
    return errors

def validate(data, lessons):
    errors=input_errors(data)
    def err(code,detail):errors.append({'category':code,'detail':str(detail)})
    if not isinstance(lessons,list):err('record_schema','lessons must be a list')
    if errors:
        return {'valid':False,'errors':errors,'not_checked':NOT_CHECKED,
                'lesson_count':len(lessons) if isinstance(lessons,list) else 0,'class_lesson_count':0}
    coverage=Counter();cd=Counter();sd=Counter();td=Counter();tw=Counter();hd=Counter()
    occupied=defaultdict(list);teach=defaultdict(set);seen=Counter()
    sessions=defaultdict(Counter);class_slots=defaultdict(set)
    refs={'class':'classes','subject':'subjects','teacher':'teachers','room':'rooms'}
    for i,r in enumerate(lessons):
        if not isinstance(r,dict) or any(not isinstance(r.get(k),str) for k in (*refs,'day','period')):
            err('record_schema',i);continue
        if any(r[k] not in data[g] for k,g in refs.items()) or r['day'] not in data['days'] or r['period'] not in data['days'].get(r['day'],[]):
            err('record_reference',i);continue
        c,s,t,room,d,p=(r[k] for k in ('class','subject','teacher','room','day','period'));sl=f'{d}:{p}'
        groups=lesson_groups(data,c,s);g=r.get('group')
        if (g is not None and not isinstance(g,str)) or g not in groups or ('group' in r and g is None):
            err('group_reference',i);continue
        key=(c,s,g,t,room,d,p);seen[key]+=1
        if seen[key]>1:err('duplicate_row',i)
        for field,collection in refs.items():
            if sl not in data[collection][r[field]]['available']:err(field+'_availability',i)
        if [c,s] not in data['teachers'][t]['qualified']:err('qualification',i)
        if data['rooms'][room]['capacity']<groups[g]:err('room_capacity',i)
        if not set(data['subjects'][s]['equipment'])<=set(data['rooms'][room]['equipment']):err('equipment',i)
        for field in ('teacher','room'):occupied[field,r[field],sl].append(i)
        sessions[c,s,d,p][g]+=1;class_slots[c,d,p].add(s)
        coverage[c,s,g]+=1;td[t,d]+=1;tw[t]+=1;teach[c,s,g].add(t)
    # Count a synchronized class lesson once, independently of resource rows.
    for (c,s,d,p),actual in sessions.items():
        expected=Counter({g:1 for g in lesson_groups(data,c,s)})
        if actual!=expected:err('group_synchronization',(c,s,d,p,dict(actual),dict(expected)))
        cd[c,d]+=1;sd[c,s,d]+=1
        if data['curriculum'].get(c,{}).get(s,{}).get('L',0)>=9:hd[c,d]+=1
    for (c,d,p),subjects in class_slots.items():
        if len(subjects)>1:err('class_conflict',(c,d,p,sorted(subjects)))
    for (field,entity,sl),indices in occupied.items():
        if len(indices)>1:err(field+'_conflict',(entity,sl,indices))
    for c,cl in data['classes'].items():
        for s in data['subjects']:
            cur=data['curriculum'].get(c,{}).get(s,{'h':0,'daily_cap':dict.fromkeys(data['days'],0)})
            for g in lesson_groups(data,c,s):
                if coverage[c,s,g]!=cur['h']:err('weekly_coverage',(c,s,g,coverage[c,s,g],cur['h']))
                if data['policies']['same_teacher'] and len(teach[c,s,g])>1:err('same_teacher',(c,s,g))
            for d in data['days']:
                if sd[c,s,d]>cur['daily_cap'][d]:err('subject_daily_cap',(c,s,d))
        for d,ps in data['days'].items():
            if not cl['lower'][d]<=cd[c,d]<=cl['upper'][d]:err('class_daily_bound',(c,d))
            if hd[c,d]>cl['eta'][d]:err('difficult_daily_cap',(c,d))
            bits=[bool(class_slots[c,d,p]) for p in ps]
            if ps and data['policies'].get('start_at_first_period', False) and not class_slots[c,d,'P1']:
                err('start_at_first_period',f'{c}/{d}: P1 must be occupied')
            if data['policies']['contiguous'] and sum(b and (i==0 or not bits[i-1]) for i,b in enumerate(bits))>1:err('contiguous',(c,d))
    for t,item in data['teachers'].items():
        if tw[t]>item['weekly_cap']:err('teacher_weekly_cap',t)
        for d in data['days']:
            if td[t,d]>item['daily_cap'][d]:err('teacher_daily_cap',(t,d))
    for fixed in data['fixed']:
        if not any(isinstance(r,dict) and all(r.get(k)==v for k,v in fixed.items()) for r in lessons):err('fixed_assignment',fixed)
    return {'valid':not errors,'errors':errors,'not_checked':NOT_CHECKED,
            'lesson_count':len(lessons),'class_lesson_count':len(sessions)}
