"""Stable library API for the Revit text/metadata extractor (schema_version 1).

    import rvtreader
    res, code = rvtreader.extract("a.rvt")        # res: dict (schema below), code: exit code
    for res, code in rvtreader.extract_many(paths, timeout=120, mem_mb=4096): ...

Schema (one JSON object per file): file, schema_version, status ('ok'|'partial'|'unsupported'|'error'), errors [str], size, seconds,
  version (Revit release as stored, may be None), format, build, lines [str] (the rvt2text text output, header first), strings (count of
  distinct names/text recovered), entities (counts of levels/grids/rooms/views/sheets...), category_counts (full element count per category), entity_rows (levels, rooms, views, sheets, quantities, materials, families, types, phases as parsed).
Exit codes: 0 ok, 2 unsupported, 3 partial (some stage failed, text still produced), 4 corrupt/unreadable.
"""
import collections, gc, json, multiprocessing, os, re, signal, sys, time

SCHEMA_VERSION = 1


class _Timeout(Exception):
    pass


def _limit(mem_mb):
    if mem_mb:
        import resource
        b = int(mem_mb) * 1048576
        resource.setrlimit(resource.RLIMIT_AS, (b, b))


def _error(path, msg, code=4):
    return collections.OrderedDict(file=path, schema_version=SCHEMA_VERSION, status='error', errors=[msg]), code


def extract(path, max_strings=30000, timeout=None, mem_mb=None):
    """Extract one file in-process; never raises. Does not use the rvt2text output cache."""
    old = None
    t0 = time.time()
    try:
        _limit(mem_mb)
        if timeout:
            def _h(sig, frm): raise _Timeout()
            old = signal.signal(signal.SIGALRM, _h)
            signal.setitimer(signal.ITIMER_REAL, float(timeout))
        if not os.path.isfile(path):
            return _error(path, 'cannot read: no such file')
        with open(path, 'rb') as fh:
            if fh.read(8) != b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1':
                return _error(path, 'not a Revit (OLE2) file')
        import rvt2text
        lines, res = rvt2text.run(path, max_strings)
        errs = [l for l in lines if re.match(r'\[.* failed: ', l)]
        info = res.get('info') or {}
        status = 'partial' if errs else 'ok'
        out = collections.OrderedDict(file=path, schema_version=SCHEMA_VERSION, status=status, errors=errs, size=os.path.getsize(path),
                                      seconds=round(time.time() - t0, 3), version=info.get('revit'), format=info.get('format'),
                                      build=info.get('build'), lines=lines, strings=res.get('strings', 0),
                                      entities=res.get('entities'), category_counts=res.get('category_counts'), entity_rows=res.get('entity_rows'))
        return out, (3 if errs else 0)
    except _Timeout:
        return _error(path, 'timeout after %ss' % timeout)
    except MemoryError:
        return _error(path, 'memory limit (%s MB) exceeded' % mem_mb)
    except Exception as ex:
        return _error(path, 'cannot read: %r' % ex)
    finally:
        if timeout:
            signal.setitimer(signal.ITIMER_REAL, 0)
            if old is not None: signal.signal(signal.SIGALRM, old)


def _child(conn, path, max_strings, mem_mb):
    try:
        _limit(mem_mb)
        res, code = extract(path, max_strings=max_strings)
        conn.send((json.dumps(res, ensure_ascii=False), code))
    except BaseException as ex:
        conn.send((json.dumps(dict(file=path, schema_version=SCHEMA_VERSION, status='error', errors=['internal: %r' % ex])), 4))
    finally:
        conn.close()


def extract_isolated(path, max_strings=30000, timeout=None, mem_mb=None):
    """One file in a forked child: hard wall-clock kill and address-space cap."""
    ctx = multiprocessing.get_context('fork')
    a, b = ctx.Pipe(duplex=False)
    p = ctx.Process(target=_child, args=(b, path, max_strings, mem_mb))
    p.start(); b.close()
    try:
        if a.poll(timeout):
            s, code = a.recv()
            p.join()
            return json.loads(s, object_pairs_hook=collections.OrderedDict), code
        p.kill(); p.join()
        return _error(path, 'timeout after %ss' % timeout)
    except EOFError:
        p.join()
        return _error(path, 'worker died (exit %s, likely memory cap %s MB)' % (p.exitcode, mem_mb))
    finally:
        a.close()


def extract_many(paths, max_strings=30000, timeout=None, mem_mb=None):
    """Generator of (result, code). With timeout or mem_mb each file runs isolated in a child process."""
    isolated = bool(timeout or mem_mb)
    for p in paths:
        yield (extract_isolated if isolated else extract)(p, max_strings=max_strings, timeout=timeout, mem_mb=mem_mb)
