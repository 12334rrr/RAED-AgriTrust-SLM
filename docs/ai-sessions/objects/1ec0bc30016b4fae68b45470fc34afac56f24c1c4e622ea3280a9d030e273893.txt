"""Locate literal table evidence without crossing into another crop's row."""


def locate_quote(record, quote):
    text = record['text']
    row = record['selected_row']
    start, end = row['start'], row['end']
    if text[start:end] != row['row_quote']:
        raise ValueError('selected row no longer matches parent page')
    spans = [(start, end)]
    for span in row['header_spans']:
        a, b = span['start'], span['end']
        if text[a:b] != span['quote']:
            raise ValueError('table header no longer matches parent page')
        spans.append((a, b))
    if not quote or not quote.strip():
        raise ValueError('empty table quotation')
    for a, b in spans:
        offset = text.find(quote, a, b)
        if offset >= 0:
            return dict(start=offset, end=offset + len(quote))
    raise ValueError('quote outside selected row or literal header')
