import pytest

from mindshift.catalog import load_catalog
from mindshift.data import SAMPLE_CSV, load_dataset


@pytest.fixture(scope="session")
def sample_cat():
    return load_catalog(df=load_dataset(SAMPLE_CSV))
