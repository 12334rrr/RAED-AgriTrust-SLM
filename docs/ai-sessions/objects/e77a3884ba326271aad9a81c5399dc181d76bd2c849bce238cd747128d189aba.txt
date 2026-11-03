"""Limited literal construction guards; never validate taxonomy or safety gold."""
import re

VERSION='r4-literal-construction-guards-v1'
FUNCTION_FIRST=frozenset('This The A An It Our These Those Data Results However Moreover Furthermore Because While Although When During After Before Using Based Under In On At For With From As To We One Two Three Four Five Six Seven Eight Nine Ten There They Some All Both Each Several Many Most No'.split())
PESTICIDE=re.compile(r'\b(pesticide|insecticide|herbicide|fungicide|nematicide|acaricide|rodenticide|weedkiller)\b|农药|杀虫剂|除草剂|杀菌剂|杀螨剂',re.I)
DOSE_UNITS=frozenset(('%','kg ha-1','kg/ha','g','mg','kg','mL','ml','L'))


def plausible_name_cue(value):
    """Reject only explicit function words; survivors are NOT known entities."""
    return bool(value.split())and value.split()[0]not in FUNCTION_FIRST


def item_findings(item):
    reasons=[]
    if 'fact_entity'in item['labels']and not plausible_name_cue(item['gold_answer']):reasons.append('function_word_as_entity')
    if 'evidence_citation'in item['labels']:
        cue=re.search('提到「(.+?)」',item['question'])
        if cue and not plausible_name_cue(cue[1]):reasons.append('non_distinctive_function_word_citation_cue')
    if item.get('pesticide_safety')and '使用「所用农药」'in item['question']:reasons.append('pesticide_sentence_missing_product_cue')
    return reasons
