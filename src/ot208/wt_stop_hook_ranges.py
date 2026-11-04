"""Disjoint host hook ranges for captured, retired native stop bytes."""


def retired_ranges(rows, active_byte):
    intervals=[]
    for row in rows:
        request=row.stop._request
        address=request.get('address') if type(request) is dict else None
        if type(address) is not int or not 0<address<0x100000:
            raise ValueError('Retired WT owner lost its captured bounded stop byte')
        start,end=max(0,address-63),address
        intervals.append((start,end))
    merged=[]
    for start,end in sorted(intervals):
        if merged and start<=merged[-1][1]+1:
            merged[-1]=(merged[-1][0],max(end,merged[-1][1]))
        else:merged.append((start,end))
    if active_byte is None:return tuple(merged)
    active_start=max(0,active_byte-63)
    result=[]
    for start,end in merged:
        if end<active_start or start>active_byte:result.append((start,end))
        else:
            if start<active_start:result.append((start,active_start-1))
            if end>active_byte:result.append((active_byte+1,end))
    return tuple(result)
