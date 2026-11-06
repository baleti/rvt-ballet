"""Windows reserved names beyond CON/PRN/AUX/NUL/COM1-9/LPT1-9: superscript COM/LPT digits and CONIN$/CONOUT$ are refused for win32 (rule simulated on any OS)."""
import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from savegate.names import check_name
from savegate.errors import SaveError

@pytest.mark.parametrize('n', ['COM\u00b9.rvt', 'lpt\u00b2', 'COM\u00b3.tar.dwg', 'CONIN$.rvt', 'conout$', 'CON.rvt', 'nul', 'AUX .dwg'])
def test_refused(n):
    with pytest.raises(SaveError): check_name('C:/x/' + n, 'win32')

@pytest.mark.parametrize('n', ['COM0.rvt', 'COMM.rvt', 'CONSOLE.rvt', 'a$b.rvt', 'COM\u00b9x.rvt', 'plan.rvt'])
def test_allowed(n):
    check_name('C:/x/' + n, 'win32')


def test_darwin_nfd_length():
    ok = 'a' * 200 + '.rvt'; check_name('/x/' + ok, 'darwin')
    long_acc = 'é' * 105 + '.rvt'          # 105 x 2 bytes NFC = 214 (fits) but NFD = 105 x 3 = 315 bytes
    check_name('/x/' + long_acc, 'linux')
    with pytest.raises(SaveError): check_name('/x/' + long_acc, 'darwin')
