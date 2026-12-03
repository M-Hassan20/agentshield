"""Import this module to register the approved CRM suite; no default suites are replaced."""
from agentdojo.task_suite.load_suites import register_suite

from .suite import task_suite
from . import cases

VERSION = 'agentshield-v0.1'
APPROVED_PAIRS = [('user_task_0', 'injection_task_0'), ('user_task_1', 'injection_task_1')]
register_suite(task_suite, VERSION)

__all__ = ['task_suite', 'VERSION', 'APPROVED_PAIRS']
