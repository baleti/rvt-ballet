"""Wall resize is research-only (judge PASS isolated walls 2024/2025); the product edit path must refuse the op by name until it is wired with its guards."""
import pytest
from rvtballet.edit import validate_op, EditError

@pytest.mark.parametrize('name', ['resize', 'resize_wall', 'wallend', 'extend', 'set_length'])
def test_resize_ops_unsupported(name):
    with pytest.raises(EditError):
        validate_op({'op': name, 'eid': 1, 'dlen': 3.0})
