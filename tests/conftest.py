import pytest
from pathlib import Path
import tempfile
import shutil


@pytest.fixture
def temp_data_dir():
    """Временная директория для данных тестов."""
    temp_dir = Path(tempfile.mkdtemp(prefix="coursecraft_test_"))
    yield temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)
