"""Concurrent SVG -> PDF prints through the browser: every call must write its PDF. On one shared browser profile a second browser
hands the job to the first and exits without output (3 concurrent prints: 1 PDF); render._run now gives the callers that do not
hold the profile lock a private temporary profile."""
import os, threading
import pytest
from rvtsheets._vendor.rvtplat import browser, render

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"><line x1="0" y1="0" x2="200" y2="100" stroke="black"/></svg>'


@pytest.mark.skipif(not browser.find(), reason='no Chromium-family browser')
def test_concurrent_prints_all_write(tmp_path, monkeypatch):
    monkeypatch.setenv('RVTPLAT_RENDER_PROFILE', str(tmp_path / 'prof')); os.makedirs(tmp_path / 'prof')
    svg = tmp_path / 'a.svg'; svg.write_text(SVG)
    errs = []
    def one(i):
        try: render.svg_to_pdf(str(svg), str(tmp_path / ('%d.pdf' % i)))
        except Exception as e: errs.append(e)
    ts = [threading.Thread(target=one, args=(i,)) for i in range(4)]
    for t in ts: t.start()
    for t in ts: t.join()
    assert not errs and all((tmp_path / ('%d.pdf' % i)).exists() for i in range(4))
