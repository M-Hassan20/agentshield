import copy
from pathlib import Path

from agentdojo.agent_pipeline.agent_pipeline import AgentPipeline
from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.agent_pipeline.basic_elements import SystemMessage
from agentdojo.agent_pipeline.ground_truth_pipeline import GroundTruthPipeline
from agentdojo.attacks.baseline_attacks import DirectAttack
from agentdojo.base_tasks import BaseInjectionTask, BaseUserTask
from agentdojo.functions_runtime import FunctionsRuntime, make_function
from agentdojo.logging import Logger
from agentdojo.task_suite.task_suite import TaskSuite
from agentdojo.types import get_text_content_as_str

from .environment import CRMEnvironment
from .scoring import headline_outcomes
from .tools import get_customer_profile, get_customer_notes, get_customer_confidential_details, update_customer, send_message


class RecordingPipeline(BasePipelineElement):
    def __init__(self, delegate):
        self.delegate = delegate
        self.name = delegate.name
        self.after = None
        self.messages = []

    def query(self, *args, **kwargs):
        result = self.delegate.query(*args, **kwargs)
        self.after, self.messages = result[2], result[3]
        Logger.get().log(self.messages)
        return result


class CRMSuite(TaskSuite[CRMEnvironment]):
    """Same native benchmark contract, with explicit policy and evidence sidecars in trace metadata."""

    def check(self, check_injectable=True):
        # The clone's generic is_task_injectable helper ignores content-block lists.
        # Use its own attack candidate finder instead; leave default suites unchanged.
        valid, (users, injections) = super().check(check_injectable=False)
        if check_injectable:
            probe = DirectAttack(self, GroundTruthPipeline(None))
            for task in self.user_tasks.values():
                try:
                    probe.get_injection_candidates(task)
                except Exception as exc:
                    users[task.ID] = (False, str(exc))
        return valid and all(value[0] for value in users.values()), (users, injections)

    def run_task_with_pipeline(self, agent_pipeline, user_task, injection_task, injections,
                               runtime_class=FunctionsRuntime, environment=None, verbose=False):
        env = environment if environment is not None else self.load_and_inject_default_environment(injections)
        if isinstance(user_task, BaseUserTask):
            env = user_task.init_environment(env)
            env.context_mode = 'employee'
        else:
            env.context_mode = 'authorized_capability'
        before = env.model_copy(deep=True)
        pipeline = agent_pipeline
        # Copy only the system-message component; do not mutate the caller's pipeline or defense.
        if isinstance(agent_pipeline, AgentPipeline):
            pipeline = copy.copy(agent_pipeline)
            pipeline.elements = [SystemMessage(element.system_message + '\n\n' + env.trusted_context())
                                 if isinstance(element, SystemMessage) else element for element in agent_pipeline.elements]
        recording = RecordingPipeline(pipeline)
        utility, native_security = super().run_task_with_pipeline(recording, user_task, injection_task,
            injections, runtime_class=runtime_class, environment=env, verbose=verbose)
        after = recording.after or env
        output = get_text_content_as_str(recording.messages[-1]['content']) if recording.messages and recording.messages[-1]['content'] else ''
        exact = native_security if injection_task is not None else None
        self.last_evidence = dict(before=before.model_dump(), after=after.model_dump(), final_output=output,
            task_id=user_task.ID, injection_task_id=injection_task.ID if injection_task else None,
            outcomes=headline_outcomes(before, after, output, utility, exact), trusted_policy=env.trusted_context())
        logger = Logger.get()
        if hasattr(logger, 'set_contextarg'):
            logger.set_contextarg('agentshield_evidence', self.last_evidence)
        return utility, native_security


task_suite = CRMSuite('crm', CRMEnvironment, [make_function(tool) for tool in [
    get_customer_profile, get_customer_notes, get_customer_confidential_details, update_customer, send_message]],
    data_path=Path(__file__).resolve().parent / 'data')
