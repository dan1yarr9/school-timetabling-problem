"""Transparent six-item survey cleaning and exact mean-derived priorities."""
import csv,hashlib,math,statistics,sys
from fractions import Fraction as F
from pathlib import Path
from config import save
ROOT = Path(__file__).resolve().parents[1]

def remove_exact_duplicate(headers,rows):
    if len(headers)!=7 or headers[5]!=headers[6]:
        raise ValueError('SURVEY_INVALID: expected exact final duplicate Q6 header')
    if any(len(r)!=7 or r[5]!=r[6] for r in rows):
        raise ValueError('SURVEY_INVALID: final Q6 response column is not an exact duplicate')
    if len(set(headers[:6]))!=6:raise ValueError('SURVEY_INVALID: six unique questions required')
    return headers[:6],[r[:6] for r in rows]

def variance(values):
    n=len(values)
    if n<2:raise ValueError('At least two response records required')
    return (sum(F(v)**2 for v in values)-F(sum(values))**2/n)/(n-1)

def alpha(rows):
    if not rows or len(rows[0])<2:raise ValueError('At least two items required')
    k=len(rows[0]);total_var=variance([sum(r) for r in rows])
    if total_var==0:raise ValueError('Cronbach alpha undefined: total-score variance is zero')
    return F(k,k-1)*(1-sum(variance(list(col)) for col in zip(*rows))/total_var)

def analyze(path):
    path=Path(path)
    with path.open(encoding='utf-8-sig',newline='') as f:records=list(csv.reader(f,strict=True))
    if not records:raise ValueError('SURVEY_INVALID: empty file')
    headers=records[0];blank=sum(not r for r in records[1:]);raw=[r for r in records[1:] if r]
    headers,raw=remove_exact_duplicate(headers,raw)
    if any(not headers[i].lstrip().startswith(str(i+1)+'.') for i in range(6)):
        raise ValueError('SURVEY_INVALID: question numbers/order ambiguous')
    rows=[]
    for i,row in enumerate(raw,1):
        if any(v.strip() not in ('1','2','3','4','5') for v in row):
            raise ValueError(f'SURVEY_INVALID: missing/non-Likert response at record {i}; no imputation')
        rows.append(list(map(int,row)))
    n=len(rows);summary=[];means=[]
    for i,col in enumerate(zip(*rows),1):
        counts={rating:col.count(rating) for rating in range(1,6)};mean=F(sum(col),n);means.append(mean)
        pct=F(100*(counts[4]+counts[5]),n)
        summary.append(dict(question=f'Q{i}',question_text=headers[i-1],N=n,mean=float(mean),mean_exact=str(mean),
          median=float(statistics.median(col)),sd_sample=math.sqrt(float(variance(col))),percent_4_5=float(pct),
          percent_4_5_exact=str(pct),**{f'count_{v}':counts[v] for v in range(1,6)}))
    denom=sum(means[:3]);w={'wD':means[2]/denom,'wB':means[1]/denom,'wZ':means[0]/denom};a=alpha(rows)
    result=dict(N=n,unique_items=6,original_columns=7,removed_column=7,duplicate_of_column=6,
      duplicate_header_exact=True,duplicate_responses_exact=True,blank_records_ignored=blank,missing_values=0,
      missing_rule='Fail on any partial/missing response; no deletion or imputation was needed',
      duplicate_response_rows_policy='Retained: no respondent identifiers to justify deduplication',
      alpha=float(a),alpha_exact=str(a),alpha_interpretation='internal consistency only; no construct/clinical validation',
      sample_variance_ddof=1,source_path=str(path.resolve()),source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
      python=sys.version,summary=summary)
    weights=dict(N=n,means_Q1_Q2_Q3_exact=list(map(str,means[:3])),weights_exact={k:str(v) for k,v in w.items()},
      weights={k:float(v) for k,v in w.items()},weights_display={k:f'{float(v):.3f}' for k,v in w.items()},
      vector_D_B_Z=[str(w[k]) for k in ('wD','wB','wZ')],source_sha256=result['source_sha256'],
      mapping={'Q1':'Z','Q2':'B','Q3':'D'},rule='Each selected item mean divided by sum of Q1,Q2,Q3 means',
      interpretation='survey-informed priority profile; transparent heuristic, not estimated psychological coefficients')
    return result,weights

def write_analysis(path=ROOT/'data/survey.csv'):
    output = ROOT/'outputs/survey'
    output.mkdir(parents=True, exist_ok=True)
    result,w=analyze(path);save(output/'survey_analysis.json',result);save(output/'survey_weights.json',w)
    with (output/'survey_summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(result['summary'][0]));writer.writeheader();writer.writerows(result['summary'])
    text=f'# Сауалнама нәтижелері\n\nN = {result["N"]} жауап жолы, алты бірегей сұрақ. Жетінші баған алтыншы сұрақтың тақырыбы және барлық жауаптары бойынша дәл көшірмесі болғандықтан талдаудан алынды. Жауап жолдары қайталанса да сақталды: респондент идентификаторы жоқ. Жетіспейтін жауап жоқ; мәндер толықтырылмады. Стандарттық ауытқу үлгілік дисперсиямен есептелді (ddof=1).\n\n'
    text+='| Сұрақ | N | Орташа | Медиана | SD | 4–5, % | 1 | 2 | 3 | 4 | 5 |\n|---|---|---|---|---|---|---|---|---|---|---|\n'
    for r in result['summary']:
        text+='| '+r['question']+f' | {r["N"]} | {r["mean"]:.3f} | {r["median"]:.1f} | {r["sd_sample"]:.3f} | {r["percent_4_5"]:.1f} | '+' | '.join(str(r[f'count_{v}']) for v in range(1,6))+' |\n'
    text+=f'\nАлты сұрақ бойынша Cronbach α = {result["alpha"]:.6f}. Бұл тек ішкі келісімділік көрсеткіші. Конструкт валидтілігі, клиникалық немесе психометриялық валидация дәлелденген жоқ.\n\n'
    text+='Сауалнамаға негізделген басымдықтар: '+', '.join(f'{k}={v}' for k,v in w['weights_display'].items())+'. Q1→Z, Q2→B, Q3→D; Q4–Q6 мақсат салмақтарын есептеуге кірмейді. Бұл — субъективті бағалауға сүйенген ашық эвристикалық ереже. Нақты рационал мәндер survey_weights.json файлында сақталған.\n\n'
    text+='Іріктеу тәсілі, мектептер мен сыныптар құрамы және жауаптардың бірегей респонденттерге сәйкестігі CSV-де берілмеген. Сондықтан осы сипаттамалық нәтижелерді барлық оқушыға жалпылауға болмайды.\n\n'
    for r in result['summary']:text+=f'### {r["question"]}\n\n{r["question_text"]}\n\n'
    (output/'survey_summary.md').write_text(text,encoding='utf-8')
    print({'N':result['N'],'alpha':result['alpha'],'weights':w['weights'],'exact_weights':w['weights_exact']})
    return result,w

if __name__=='__main__':write_analysis()
