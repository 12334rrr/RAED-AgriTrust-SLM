"""Literal evidence validation for provisional, rank-blind model qrels."""
from copy import deepcopy


def validate_judgment(text, judgment):
    grade=judgment.get('relevance')
    if type(grade)is not int or grade not in (0,1,2):raise ValueError('invalid relevance grade')
    quote=judgment.get('quote')
    if not isinstance(quote,str):raise ValueError('invalid evidence quote')
    result=deepcopy(judgment)
    if grade:
        if len(quote)<12 or quote not in text:raise ValueError('positive relevance lacks literal evidence')
        result['start']=text.index(quote);result['end']=result['start']+len(quote)
    else:
        if quote:raise ValueError('irrelevant judgment must not carry positive evidence')
        result['start']=None;result['end']=None
    return result


def agreed_judgment(text, first, second):
    a=validate_judgment(text,first);b=validate_judgment(text,second)
    return dict(first=a,second=b,agreement=a['relevance']==b['relevance'],
        relevance=a['relevance']if a['relevance']==b['relevance']else None,
        review_status='model_assisted_uncalibrated',formal_R2_eligible=False)
