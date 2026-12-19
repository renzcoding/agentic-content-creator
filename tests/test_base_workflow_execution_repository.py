"""Test the workflow execution repository abstraction."""

import unittest
from abc import ABC

from app.workflows.base_workflow_execution_repository import (
    BaseWorkflowExecutionRepository,
)


class TestBaseWorkflowExecutionRepository(unittest.TestCase):
    def test_repository_is_abstract(self):
        self.assertTrue(issubclass(
            BaseWorkflowExecutionRepository,
            ABC,
        ))

    def test_repository_defines_required_operations(self):
        expected_methods = {
            "save",
            "get_by_id",
            "list_all",
            "save_attempt",
            "start_execution_attempt",
            "get_attempt_by_id",
            "get_attempts",
            "save_stage_record",
            "get_stage_records",
            "save_checkpoint",
            "get_checkpoint_by_id",
            "get_checkpoints",
            "get_latest_checkpoint",
        }

        self.assertTrue(
            expected_methods.issubset(
                set(BaseWorkflowExecutionRepository.__abstractmethods__)
            )
        )

    def test_incomplete_repository_cannot_be_instantiated(self):
        class IncompleteRepository(BaseWorkflowExecutionRepository):
            pass

        with self.assertRaises(TypeError):
            IncompleteRepository()


if __name__ == "__main__":
    unittest.main()
