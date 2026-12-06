import pytest
from pydantic import ValidationError

from mindshift.schemas import StepLabels


def test_labels_reject_unknown_task_type():
    with pytest.raises(ValidationError):
        StepLabels(task_type="poetry", output_length="short", need_level="basic", input_size="small")


def test_labels_accept_allowed_values():
    labels = StepLabels(task_type="code", output_length="long", need_level="high", input_size="large")
    assert labels.task_type == "code"
