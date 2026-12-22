import datetime


def tel_werkdagen(start, eind, feestdagen):
    # Plausibele fout: alle feestdagen worden afgetrokken, ook die in het weekend of buiten de periode.
    if start > eind:
        raise ValueError("start ligt na eind")
    n, dag = 0, start
    while dag <= eind:
        if dag.weekday() < 5:
            n += 1
        dag += datetime.timedelta(days=1)
    return n - len(feestdagen)
