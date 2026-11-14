"""Resolved JSON inputs; normative category lookup and experimental presets."""
from fractions import Fraction as F
from pathlib import Path
import hashlib, json, os

VERSION = 'synchronized-groups-3.0.0'
OBJECTIVE_VERSION = 'exact-AD-B-Z-v1'
ROOT = Path(__file__).resolve().parent
NOT_CHECKED = ['electives','individual_choice','asynchronous_or_different_subject_groups','partial_subject_splitting','alternating_weeks',
 'travel_time','textbook_weight','within_lesson_screen_time','full_sanitary_audit',
 'medical_or_pedagogical_effectiveness']

def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',',':'))

def digest(data):
    return hashlib.sha256(canonical(data).encode('utf-8')).hexdigest()

def save(path, data):
    """Atomic replacement; flush each completed outcome before proceeding."""
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    with tmp.open('w',encoding='utf-8') as f:
        json.dump(data,f,ensure_ascii=False,indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)

def read(path):
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise ValueError('INPUT_INVALID duplicate JSON key: '+k)
            result[k]=v
        return result
    return json.loads(Path(path).read_text(encoding='utf-8'),object_pairs_hook=unique)

def slots(data):
    return [f'{d}:{p}' for d,ps in data['days'].items() for p in ps]


def lesson_groups(data, class_id, subject_id):
    """A whole class is one implicit group; explicit groups cover every subject hour.

    Group IDs are local to a class/subject pair. All groups attend the same
    subject simultaneously. Input validation checks the partition sizes.
    """
    curriculum = data['curriculum'][class_id].get(subject_id, {})
    return curriculum.get('groups', {None: data['classes'][class_id]['size']})


def with_groups(data, divisions):
    """Return a new input with explicit class/subject partitions, without solving."""
    from copy import deepcopy
    if not isinstance(divisions, dict) or not divisions:
        raise ValueError('Group map must be a nonempty class/subject mapping')
    result = deepcopy(data)
    for c, subjects in divisions.items():
        if c not in result['classes'] or not isinstance(subjects, dict) or not subjects:
            raise ValueError('Invalid group-map class or subject mapping: '+str(c))
        for s, groups in subjects.items():
            if s not in result['curriculum'][c]:
                raise ValueError('Unknown curriculum subject: '+str((c,s)))
            result['curriculum'][c][s]['groups'] = deepcopy(groups)
    result['id'] = data['id'] + '-groups-v3'
    result['parent_input_hash'] = digest(data)
    result['normative']['not_checked'] = NOT_CHECKED.copy()
    # Import here avoids a module initialization cycle.
    from validator import input_errors
    errors = input_errors(result)
    if errors:
        raise ValueError('INPUT_INVALID: '+str(errors))
    return result

def score(category, medium, teaching_language):
    if medium not in ('kk','ru') or teaching_language not in ('kk','ru','foreign'):
        raise ValueError('unsupported language mapping')
    base={'math':11,'foreign_language':10,'physics':9,'chemistry':9,'biology':9,
          'informatics':9,'history':8,'human_society_law':8,'natural_science':6,
          'geography':6,'self_knowledge':6,'initial_military':6,'physical_education':5,
          'technology':4,'drafting':3,'visual_art':2,'music':1}
    if category not in base and category not in ('kazakh_language','russian_language','kazakh_literature','russian_literature'):
        raise ValueError('unsupported regulatory category')
    if teaching_language=='foreign': return 10
    if category=='kazakh_language': return 7 if medium=='kk' else 11
    if category=='russian_language': return 11 if medium=='kk' else 7
    if category=='kazakh_literature' and medium=='kk': return 7
    if category=='russian_literature' and medium=='ru': return 7
    if category.endswith('literature'): raise ValueError('unsupported literature mapping')
    return base[category]
